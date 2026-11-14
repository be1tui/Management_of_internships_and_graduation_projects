import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const page = await browser.newPage();
try {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill('e2e_bulk_student');
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL('**/student/**');
  await page.goto('http://127.0.0.1:3001/student/cvs');
  await page.getByText('Chưa có phiên bản CV đã lưu.', { exact: true }).waitFor();
  const uploaded = page.waitForResponse(r => r.url().endsWith('/api/v1/files/upload') && r.request().method() === 'POST');
  await page.locator('input[type=file]').setInputFiles(process.env.DATN_E2E_CV_PATH);
  const response = await uploaded;
  assert.equal(response.status(), 201);
  const file = (await response.json()).data;
  assert.equal(file.status, 'READY');
  assert(file.scanned_at);
  const saved = page.waitForResponse(r => r.url().endsWith('/api/v1/student-cvs') && r.request().method() === 'POST');
  await page.getByRole('button', { name: 'Lưu vào danh sách CV', exact: true }).click();
  assert.equal((await saved).status(), 201);
  await page.getByText('v1', { exact: true }).waitFor();
  await page.reload();
  await page.getByText('v1', { exact: true }).waitFor();
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Tải', exact: true }).click();
  const download = await downloadPromise;
  assert.deepEqual(readFileSync(await download.path()), readFileSync(process.env.DATN_E2E_CV_PATH));
  await page.getByRole('button', { name: 'Xem', exact: true }).click();
  await page.getByRole('dialog').waitFor();
  await page.locator('iframe').waitFor();
  assert((await page.locator('iframe').getAttribute('src')).startsWith('blob:'));
  assert.equal(await page.getByText('Đặt mặc định', { exact: true }).count(), 0);
  writeFileSync('../.runtime/student-cvs-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['actual-multipart-bytes', 'clamav-ready', 'private-cv-version', 'reload-from-db', 'download-exact-bytes', 'real-pdf-preview'] }, null, 2));
} finally { await browser.close(); }
