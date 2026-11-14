import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const student = await browser.newPage();
const faculty = await browser.newPage();
const pdf = readFileSync(process.env.DATN_E2E_CV_PATH);
async function login(page, username, role) {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill(username);
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL(`**/${role}/**`);
}
async function upload(index, name) {
  const response = student.waitForResponse(r => r.url().endsWith('/api/v1/files/upload') && r.request().method() === 'POST');
  await student.locator('input[type=file]').nth(index).setInputFiles({ name, mimeType: 'application/pdf', buffer: pdf });
  const result = await response;
  assert.equal(result.status(), 201);
  assert.equal((await result.json()).data.status, 'READY');
  await student.getByText(name, { exact: true }).waitFor();
}
async function submit(version) {
  await upload(0, `report-v${version}.pdf`);
  await upload(1, `evidence-v${version}.pdf`);
  await student.getByRole('combobox', { name: `Loại minh chứng evidence-v${version}.pdf`, exact: true }).selectOption('CERTIFICATE');
  await upload(2, `evaluation-v${version}.pdf`);
  await student.locator('input[type=number]').fill(version === 1 ? '0' : '');
  const response = student.waitForResponse(r => /internship-placements\/[^/]+\/final-submission$/.test(r.url()) && r.request().method() === 'POST');
  await student.getByRole('button', { name: 'Nộp bộ hồ sơ Thực tập cuối kỳ', exact: true }).click();
  const result = await response;
  assert.equal(result.status(), 201, await result.text());
  const data = (await result.json()).data;
  assert.equal(data.version, version);
  assert.equal(data.company_evaluation.score, null);
  assert.equal(data.company_evaluation.status, 'PENDING');
  assert.equal(data.company_evaluation.self_declared_score, version === 1 ? '0' : null);
  await student.getByRole('heading', { name: `Bộ hồ sơ đã nộp (Phiên bản v${version})`, exact: true }).waitFor();
}
async function decide(button, status) {
  await faculty.getByRole('button', { name: 'Đối chiếu hồ sơ', exact: true }).click();
  const downloadPromise = faculty.waitForEvent('download');
  await faculty.getByRole('button', { name: 'Tải', exact: true }).first().click();
  assert.deepEqual(readFileSync(await (await downloadPromise).path()), pdf);
  assert.equal(await faculty.getByRole('button', { name: 'Xác minh phiếu & Chốt điểm TT', exact: true }).isDisabled(), true);
  await faculty.getByRole('button', { name: button, exact: true }).click();
  const modal = faculty.getByRole('dialog').filter({ has: faculty.getByRole('button', { name: 'Gửi quyết định hồ sơ', exact: true }) });
  await modal.locator('textarea').fill('Đối chiếu bộ hồ sơ, minh chứng và yêu cầu theo phiên bản E2E');
  const response = faculty.waitForResponse(r => /internship-submissions\/[^/]+\/verify$/.test(r.url()));
  await modal.getByRole('button', { name: 'Gửi quyết định hồ sơ', exact: true }).click();
  const result = await response;
  assert.equal(result.status(), 200, await result.text());
  assert.equal((await result.json()).data.status, status);
  await modal.waitFor({ state: 'hidden' });
}
try {
  await login(student, 'e2e_bulk_student', 'student');
  await student.goto('http://127.0.0.1:3001/student/internship');
  await student.getByText('Công ty xác minh E2E', { exact: true }).waitFor();
  await submit(1);
  await student.reload();
  await student.getByRole('heading', { name: 'Bộ hồ sơ đã nộp (Phiên bản v1)', exact: true }).waitFor();
  await login(faculty, 'e2e_external_faculty', 'faculty');
  await faculty.goto('http://127.0.0.1:3001/faculty/internship-grades');
  await decide('Yêu cầu nộp lại', 'CHANGES_REQUESTED');
  await student.reload();
  await student.getByRole('heading', { name: 'Nộp lại bộ hồ sơ cuối kỳ theo yêu cầu chỉnh sửa', exact: true }).waitFor();
  await submit(2);
  await faculty.reload();
  await faculty.getByRole('button', { name: 'Đối chiếu hồ sơ', exact: true }).waitFor();
  await decide('Xác minh hồ sơ đạt', 'VERIFIED');
  await student.reload();
  await student.getByRole('heading', { name: 'Bộ hồ sơ đã nộp (Phiên bản v2)', exact: true }).waitFor();
  assert.equal(await student.getByRole('button', { name: 'Nộp bộ hồ sơ Thực tập cuối kỳ', exact: true }).count(), 0);
  await student.getByText('report-v1.pdf', { exact: true }).waitFor();
  await student.getByText('evaluation-v1.pdf', { exact: true }).waitFor();
  writeFileSync('../.runtime/internship-submission-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['real-placement', 'three-ready-documents', 'zero-self-declared-only', 'faculty-related-file-download', 'reason-revision-review', 'v1-preserved-v2-resubmitted', 'verified-document-not-mark', 'no-official-score-generated'] }, null, 2));
} finally { await browser.close(); }
