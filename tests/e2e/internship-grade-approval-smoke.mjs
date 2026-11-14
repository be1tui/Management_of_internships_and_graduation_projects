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
  const score = faculty.getByRole('spinbutton', { name: 'Điểm TT phê duyệt', exact: true });
  assert.equal(await score.inputValue(), '');
  await score.fill('0');
  await faculty.getByRole('button', { name: 'Phê duyệt điểm TT', exact: true }).click();
  const modal = faculty.getByRole('dialog').filter({ has: faculty.getByRole('button', { name: 'Xác nhận phê duyệt điểm TT', exact: true }) });
  await modal.locator('textarea').fill('Khoa đối chiếu bộ hồ sơ và phiếu, phê duyệt điểm0 theo chính sách v1 E2E');
  const approval = faculty.waitForResponse(r => /internship-placements\/[^/]+\/grade$/.test(r.url()) && r.request().method() === 'POST');
  await modal.getByRole('button', { name: 'Xác nhận phê duyệt điểm TT', exact: true }).click();
  const response = await approval;
  assert.equal(response.status(), 201, await response.text());
  const grade = (await response.json()).data;
  assert.equal(grade.status, 'APPROVED');
  assert.equal(Number(grade.score), 0);
  assert.equal(grade.approval_source.submission_version, 2);
  assert.equal(grade.approval_source.policy_snapshot.version, 1);
  const duplicateStatus = await faculty.evaluate(async ({ path, body }) => {
    const { apiClient } = await import('/src/lib/api-client.ts');
    try { return (await apiClient.post(path, body)).status; }
    catch (error) { return error.response.status; }
  }, { path: `/internship-placements/${grade.placement_id}/grade`, body: response.request().postDataJSON() });
  assert.equal(duplicateStatus, 409);
  await modal.waitFor({ state: 'hidden' });
  await faculty.reload();
  await faculty.getByRole('button', { name: 'Đối chiếu hồ sơ', exact: true }).click();
  await faculty.getByText('Căn cứ: Khoa đối chiếu bộ hồ sơ và phiếu, phê duyệt điểm0 theo chính sách v1 E2E', { exact: true }).waitFor();
  assert.equal(await faculty.getByRole('button', { name: 'Phê duyệt điểm TT', exact: true }).isDisabled(), true);
  assert.equal(await faculty.getByRole('spinbutton', { name: 'Điểm TT phê duyệt', exact: true }).count(), 0);
  await login(student, 'e2e_bulk_student', 'student');
  const loaded = student.waitForResponse(r => r.url().includes('/api/v1/internship-placements?') && r.url().includes('scope=student'));
  await student.goto('http://127.0.0.1:3001/student/internship');
  const own = (await (await loaded).json()).data[0];
  assert.equal(own.internship_grade, null);
  assert.equal(own.company_evaluation.score, null);
  const blockedHistory = await student.evaluate(async (id) => {
    const { apiClient } = await import('/src/lib/api-client.ts');
    try { return (await apiClient.get(`/internship-placements/${id}/grades`)).status; }
    catch (error) { return error.response.status; }
  }, grade.placement_id);
  assert.equal(blockedHistory, 403);
  writeFileSync('../.runtime/internship-grade-approval-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['blank-school-score', 'verified-current-report-and-company-source', 'policy-v1-snapshot', 'zero-approved-with-reason', 'duplicate409', 'history-after-reload', 'student-not-published-no-history-leak'] }, null, 2));
} finally { await browser.close(); }
