import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const context = await browser.newContext();
const page = await context.newPage();
const errors = [];
page.on('pageerror', error => errors.push(error.message));
const responses = [];
page.on('response', response => {
  if (response.url().includes('/api/v1/')) responses.push({ url: response.url(), status: response.status() });
});
try {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill('e2e_admin');
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL('**/admin/users');
  await page.getByText('e2e_admin', { exact: true }).first().waitFor();
  assert(responses.some(r => r.url.endsWith('/auth/login') && r.status === 200));
  assert(responses.some(r => r.url.endsWith('/me') && r.status === 200));
  await page.goto('http://127.0.0.1:3001/me');
  const phone = page.getByPlaceholder('vd: 0912345678');
  await phone.waitFor();
  await phone.fill('0900123456');
  const saved = page.waitForResponse(r => r.url().endsWith('/api/v1/me') && r.request().method() === 'PATCH');
  await page.getByRole('button', { name: 'Lưu thay đổi', exact: true }).click();
  assert.equal((await saved).status(), 200);
  await page.reload();
  await page.getByPlaceholder('vd: 0912345678').waitFor();
  assert.equal(await page.getByPlaceholder('vd: 0912345678').inputValue(), '0900123456');
  // Browser refresh must really rotate the HttpOnly refresh cookie and rehydrate /me.
  assert(responses.some(r => r.url.endsWith('/auth/refresh') && r.status === 200));
  const leaks = await page.evaluate(() => Object.entries(localStorage).concat(Object.entries(sessionStorage)).filter(([k,v]) => /token|jwt|sid/i.test(k+' '+v)));
  assert.deepEqual(leaks, []);
  const cookies = await context.cookies();
  const refresh = cookies.find(c => c.name === 'datn_refresh');
  assert(refresh?.httpOnly);
  assert.equal(refresh.sameSite, 'Strict');
  assert.equal(errors.length, 0, errors.join('\n'));
  assert(!responses.some(r => r.status >= 500), JSON.stringify(responses));
  await page.getByRole('button', { name: 'Menu tài khoản', exact: true }).click();
  await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
  await page.waitForURL('**/login');
  assert(responses.some(r => r.url.endsWith('/auth/logout') && r.status === 200));
  writeFileSync('../.runtime/auth-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['login', 'admin-users', 'profile-save', 'refresh-reload', 'httpOnly-cookie', 'no-token-storage', 'logout'], responses }, null, 2));
  console.log('PASS browser auth smoke: login → admin users → profile save → refresh/reload → logout; real HTTP/DB, no token storage');
} finally {
  await context.close();
  await browser.close();
}
