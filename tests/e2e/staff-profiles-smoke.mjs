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
  const selectStaff = async () => {
    await page.getByRole('combobox', { name: 'Loại danh sách', exact: true }).selectOption('STAFF');
    await page.getByRole('combobox', { name: 'Khoa hồ sơ cán bộ', exact: true }).selectOption({ label: 'Khoa kiểm thử E2E' });
  };
  await page.goto('http://127.0.0.1:3001/training/import');
  await selectStaff();
  const selected = page.getByRole('combobox', { name: 'Tài khoản cán bộ đủ quyền', exact: true });
  await selected.selectOption({ label: 'e2e_training · e2e_training@example.org · ACTIVE' });
  await page.getByRole('textbox', { name: 'Mã cán bộ chính thức', exact: true }).fill('000GV');
  await page.getByRole('textbox', { name: 'Họ tên cán bộ', exact: true }).fill('Cán bộ đào tạo E2E');
  await page.getByRole('textbox', { name: 'Chức danh cán bộ', exact: true }).fill('Chuyên viên đào tạo');
  await page.getByRole('spinbutton', { name: 'Giới hạn hướng dẫn cán bộ', exact: true }).fill('5');
  await page.getByRole('button', { name: 'Tạo hồ sơ cán bộ', exact: true }).click();
  const approve = async method => {
    const dialog = page.getByRole('dialog');
    await dialog.locator('textarea').fill('Quyết định hồ sơ cán bộ đã đối chiếu trong kiểm thử');
    const response = page.waitForResponse(r => r.url().includes('/academic/staff') && r.request().method() === method);
    await dialog.getByRole('button', { name: 'Xác nhận', exact: true }).click();
    return response;
  };
  const created = await approve('POST');
  assert.equal(created.status(), 201);
  assert.equal((await created.json()).data.staff_code, '000GV');
  const row = page.getByRole('row').filter({ has: page.getByRole('cell', { name: '000GV', exact: true }) });
  await row.getByRole('button', { name: 'Sửa hồ sơ cán bộ', exact: true }).click();
  assert.equal(await page.getByRole('textbox', { name: 'Mã cán bộ chính thức', exact: true }).getAttribute('readonly'), '');
  await page.getByRole('textbox', { name: 'Chuyên môn cán bộ', exact: true }).fill('Quản lý học vụ chính thức');
  await page.getByRole('spinbutton', { name: 'Giới hạn hướng dẫn cán bộ', exact: true }).fill('0');
  await page.getByRole('button', { name: 'Lưu sửa hồ sơ cán bộ', exact: true }).click();
  const updated = await approve('PATCH');
  assert.equal(updated.status(), 200);
  assert.equal((await updated.json()).data.max_supervisions, 0);
  await page.reload();
  await selectStaff();
  await row.getByRole('cell', { name: '0', exact: true }).waitFor();
  await row.getByRole('button', { name: 'Sửa hồ sơ cán bộ', exact: true }).click();
  assert.equal(await page.getByRole('textbox', { name: 'Chuyên môn cán bộ', exact: true }).inputValue(), 'Quản lý học vụ chính thức');
  assert.deepEqual(errors, []);
  writeFileSync('../.runtime/staff-profiles-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['qualified-real-account', 'official-profile-create-reason', 'code-leading-zero', 'edit-with-reason', 'zero-capacity-kept', 'immutable-staff-code', 'reload-persisted'] }, null, 2));
} catch (error) {
  writeFileSync('../.runtime/staff-profiles-e2e-error.txt', String(error.stack ?? error));
  await page.screenshot({ path: '../.runtime/staff-profiles-e2e-error.png', fullPage: true });
  throw error;
} finally {
  await browser.close();
}
