import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const faculty = await browser.newPage();
const student = await browser.newPage();
async function login(page, username, role) {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill(username);
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL(`**/${role}/**`);
}
try {
  await login(faculty, 'e2e_external_faculty', 'faculty');
  await faculty.goto('http://127.0.0.1:3001/faculty/internship-grades');
  await faculty.getByRole('button', { name: 'Đối chiếu hồ sơ', exact: true }).click();
  assert.equal(await faculty.getByRole('spinbutton', { name: 'Điểm trên phiếu đã đối chiếu' }).inputValue(), '');
  await faculty.getByRole('spinbutton', { name: 'Điểm trên phiếu đã đối chiếu' }).fill('0');
  await faculty.getByRole('textbox', { name: 'Người đánh giá trên phiếu đã xác minh' }).fill('Mentor đã xác minh E2E');
  await faculty.getByRole('button', { name: 'Xác minh phiếu DN', exact: true }).click();
  const modal = faculty.getByRole('dialog').filter({ has: faculty.getByRole('button', { name: 'Gửi quyết định phiếu DN', exact: true }) });
  await modal.locator('textarea').fill('Đã liên hệ người đánh giá và đối chiếu điểm0, chữ ký trên phiếu E2E');
  const reviewed = faculty.waitForResponse(r => /company-evaluations\/[^/]+\/verify$/.test(r.url()) && r.request().method() === 'PATCH');
  await modal.getByRole('button', { name: 'Gửi quyết định phiếu DN', exact: true }).click();
  const response = await reviewed;
  assert.equal(response.status(), 200, await response.text());
  const data = (await response.json()).data;
  assert.equal(data.status, 'VERIFIED');
  assert.equal(Number(data.score), 0);
  assert.equal(data.evaluator_name, 'Mentor đã xác minh E2E');
  assert(data.verified_by && data.verified_at);
  const oldPayload = response.request().postDataJSON();
  const evaluationPath = new URL(response.url()).pathname.replace('/api/v1', '');
  const staleStatus = await faculty.evaluate(async ({ path, body }) => {
    const { apiClient } = await import('/src/lib/api-client.ts');
    try { return (await apiClient.patch(path, body)).status; }
    catch (error) { return error.response.status; }
  }, { path: evaluationPath, body: oldPayload });
  assert.equal(staleStatus, 409);
  await modal.waitFor({ state: 'hidden' });
  await faculty.reload();
  await faculty.getByRole('button', { name: 'Đối chiếu hồ sơ', exact: true }).click();
  await faculty.getByText(/Điểm trên phiếu đã đối chiếu:/).waitFor();
  assert.equal(await faculty.getByRole('button', { name: 'Phê duyệt điểm TT', exact: true }).isDisabled(), true);
  assert.equal(await faculty.getByRole('button', { name: 'Xác minh phiếu DN', exact: true }).count(), 0);
  await login(student, 'e2e_bulk_student', 'student');
  const loaded = student.waitForResponse(r => r.url().includes('/api/v1/internship-placements?') && r.url().includes('scope=student'));
  await student.goto('http://127.0.0.1:3001/student/internship');
  const studentData = (await (await loaded).json()).data[0];
  assert.equal(studentData.company_evaluation.status, 'VERIFIED');
  assert.equal(studentData.company_evaluation.score, null);
  assert.equal(studentData.internship_grade, null);
  writeFileSync('../.runtime/company-verification-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['blank-official-score-no-default', 'faculty-zero-verified-with-signer-reason', 'actual-api-stale-replay409', 'verified-source-read-only', 'no-tt-approval', 'student-official-score-hidden'] }, null, 2));
} finally { await browser.close(); }
