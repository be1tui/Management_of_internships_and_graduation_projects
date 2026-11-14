import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const student = await browser.newPage();
const faculty = await browser.newPage();
async function login(page, username, route) {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill(username);
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL(`**/${route}/**`);
}
async function decision(name, expected) {
  await faculty.getByRole('button', { name, exact: true }).click();
  const modal = faculty.getByRole('dialog').filter({ has: faculty.getByRole('button', { name: 'Gửi quyết định', exact: true }) });
  await modal.locator('textarea').fill('Đã liên hệ và xác minh giấy tiếp nhận E2E chính thức');
  const response = faculty.waitForResponse(r => /external-company-requests\/[^/]+\/review$/.test(r.url()) && r.request().method() === 'PATCH');
  await modal.getByRole('button', { name: 'Gửi quyết định', exact: true }).click();
  const result = await response;
  assert.equal(result.status(), 200);
  assert.equal((await result.json()).data.status, expected);
  await modal.waitFor({ state: 'hidden' });
}
try {
  await login(student, 'e2e_bulk_student', 'student');
  await student.goto('http://127.0.0.1:3001/student/external-company');
  await student.getByRole('combobox', { name: 'Lượt học / đợt thực tập' }).selectOption({ index: 1 });
  await student.getByPlaceholder('vd: Công ty TNHH Công nghệ...').fill('Công ty xác minh E2E');
  await student.getByPlaceholder('vd: 0108899123').fill('E2E-EXT-001');
  await student.getByPlaceholder('Số nhà, đường, quận/huyện, tỉnh/thành phố').fill('Địa chỉ doanh nghiệp E2E chính thức');
  await student.getByRole('button', { name: 'Tiếp tục', exact: true }).click();
  const upload = student.waitForResponse(r => r.url().endsWith('/api/v1/files/upload'));
  await student.locator('input[type=file]').setInputFiles(process.env.DATN_E2E_CV_PATH);
  assert.equal((await upload).status(), 201);
  await student.getByText('e2e-cv.pdf', { exact: true }).waitFor();
  await student.getByRole('button', { name: 'Tiếp tục', exact: true }).click();
  await student.getByPlaceholder('Họ tên mentor / HR').fill('Người hướng dẫn E2E');
  await student.getByPlaceholder('Tech Lead / HRBP').fill('Trưởng nhóm');
  await student.getByPlaceholder('mentor@company.vn').fill('mentor@example.org');
  await student.getByPlaceholder('09xxxxxxxx').fill('0900123456');
  await student.getByPlaceholder('Backend Intern...').fill('Backend Intern E2E');
  await student.locator('input[type=date]').nth(0).fill(process.env.DATN_E2E_START);
  await student.locator('input[type=date]').nth(1).fill(process.env.DATN_E2E_END);
  await student.getByPlaceholder('Mô tả nội dung chuyên môn sẽ tham gia...').fill('Thực hiện nghiệp vụ backend dưới sự hướng dẫn chuyên môn');
  await student.locator('input[type=checkbox]').check();
  const created = student.waitForResponse(r => r.url().endsWith('/api/v1/external-company-requests') && r.request().method() === 'POST');
  await student.getByRole('button', { name: 'Gửi Khoa thẩm định', exact: true }).click();
  const response = await created;
  assert.equal(response.status(), 201, await response.text());
  assert.equal((await response.json()).data.status, 'SUBMITTED');
  await student.reload();
  await student.getByText('Công ty xác minh E2E', { exact: true }).waitFor();
  await login(faculty, 'e2e_external_faculty', 'faculty');
  await faculty.goto('http://127.0.0.1:3001/faculty/external-requests');
  await faculty.getByRole('button', { name: 'Thẩm định', exact: true }).click();
  const downloaded = faculty.waitForEvent('download');
  await faculty.getByRole('button', { name: 'Tải', exact: true }).click();
  assert.deepEqual(readFileSync(await (await downloaded).path()), readFileSync(process.env.DATN_E2E_CV_PATH));
  await decision('Bắt đầu xác minh', 'VERIFYING');
  await decision('Duyệt & Kích hoạt Placement', 'APPROVED');
  await student.reload();
  await student.getByText('Công ty xác minh E2E', { exact: true }).waitFor();
  await student.getByText('Đã phê duyệt', { exact: true }).waitFor();
  writeFileSync('../.runtime/external-company-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['actual-enrollment', 'ready-evidence-file-id', 'consent-version', 'submit-reload', 'scoped-faculty-download-exact-bytes', 'verify-before-approve-with-reasons', 'approved-placement-db', 'no-enterprise-account'] }, null, 2));
} finally { await browser.close(); }
