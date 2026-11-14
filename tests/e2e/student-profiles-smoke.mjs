import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const page = await browser.newPage();
const errors = [];
page.on('pageerror', error => errors.push(error.message));
try {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill('e2e_training');
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL('**/training/offerings');
  const openProfiles = async () => {
    await page.goto('http://127.0.0.1:3001/training/import');
    await page.getByRole('combobox', { name: 'Loại danh sách', exact: true }).selectOption('PROFILES');
  };
  await openProfiles();
  const searching = page.waitForResponse(r => r.url().includes('/academic/students?') && new URL(r.url()).searchParams.get('search') === '00077');
  await page.getByPlaceholder('Tìm mã SV, họ tên, email hoặc lớp', { exact: true }).fill('00077');
  const found = await searching;
  assert.equal(found.status(), 200);
  assert.equal((await found.json()).meta.total, 1);
  await page.getByRole('combobox', { name: 'Trạng thái tài khoản sinh viên', exact: true }).selectOption('INVITED');
  const row = page.getByRole('row').filter({ has: page.getByRole('cell', { name: '00077', exact: true }) });
  await row.getByRole('button', { name: 'Đính chính họ tên', exact: true }).click();
  await page.getByRole('textbox', { name: 'Họ tên đính chính', exact: true }).fill('Họ tên đã đính chính E2E');
  await page.getByRole('button', { name: 'Xác nhận đính chính', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.locator('textarea').fill('Đã đối chiếu hồ sơ học vụ trong kiểm thử E2E');
  const changed = page.waitForResponse(r => r.url().includes('/academic/students/') && r.request().method() === 'PATCH');
  await dialog.getByRole('button', { name: 'Xác nhận', exact: true }).click();
  assert.equal((await changed).status(), 200);
  await row.getByRole('cell', { name: 'Họ tên đã đính chính E2E', exact: true }).waitFor();
  await page.reload();
  await page.getByRole('combobox', { name: 'Loại danh sách', exact: true }).selectOption('PROFILES');
  await row.getByRole('cell', { name: 'Họ tên đã đính chính E2E', exact: true }).waitFor();
  const sent = page.waitForResponse(r => r.url().includes('/academic/student-accounts/') && r.url().endsWith('/send-invite') && r.request().method() === 'POST');
  await row.getByRole('button', { name: 'Gửi lại lời mời', exact: true }).click();
  const invitation = await sent;
  assert.equal(invitation.status(), 200);
  assert.equal((await invitation.json()).data.sent, true);
  assert.deepEqual(errors, []);
  writeFileSync('../.runtime/student-profiles-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['server-search-leading-zero-code', 'invited-filter', 'name-correction-reason', 'reload-persisted', 'resend-invitation-after-reload'] }, null, 2));
} catch (error) {
  writeFileSync('../.runtime/student-profiles-e2e-error.txt', String(error.stack ?? error));
  await page.screenshot({ path: '../.runtime/student-profiles-e2e-error.png', fullPage: true });
  throw error;
} finally {
  await browser.close();
}
