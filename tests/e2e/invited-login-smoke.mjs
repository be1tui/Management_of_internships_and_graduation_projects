import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const page = await browser.newPage();
try {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill('e2e_invited_staff');
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL('**/training/offerings');
  await page.getByText('Đợt tạo qua trình duyệt E2E', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Thông báo', exact: true }).click();
  await page.getByText('Thông báo (4 chưa đọc)', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Đọc tất cả', exact: true }).click();
  await page.getByText('Thông báo (0 chưa đọc)', { exact: true }).waitFor();
  assert.equal(await page.evaluate(() => Object.keys(localStorage).some(k => /token/i.test(k))), false);
  writeFileSync('../.runtime/invited-login-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['invitation-activated', 'real-login', 'faculty-scoped-offering-visible', 'role-notifications-real-read', 'no-token-storage'] }, null, 2));
} finally {
  await browser.close();
}
