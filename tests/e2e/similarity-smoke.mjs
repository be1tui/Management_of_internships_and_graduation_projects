import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const env = process.env;
const consoleErrors = [];
let currentPage;

async function actor(role, path, viewport) {
  const context = await browser.newContext({ viewport, acceptDownloads: true });
  const page = await context.newPage();
  currentPage = page;
  page.setDefaultTimeout(18_000);
  page.on('pageerror', error => consoleErrors.push(error.message));
  await page.goto(env.QA_WEB + '/login');
  await page.locator('#identifier').fill(env['QA_' + role]);
  await page.locator('#password').fill(env.QA_PASSWORD);
  const response = page.waitForResponse(r => r.url().endsWith('/auth/login'));
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  const login = await response;
  assert.equal(login.status(), 200);
  await page.waitForURL(url => !url.pathname.startsWith('/login'));
  if (role === 'FACULTY') {
    await page.getByRole('button', { name: /Quản lý khoa/ }).click();
    await page.waitForURL('**/faculty/dashboard');
  }
  const refresh = page.waitForResponse(r => r.url().endsWith('/auth/refresh') && r.ok())
    .then(async result => (await result.json()).data.access_token);
  await page.goto(env.QA_WEB + path);
  return { page, token: await refresh };
}

function button(page, name) {
  return page.getByRole('button', { name, exact: typeof name === 'string' });
}

async function expectResult(page, expected) {
  const dialog = page.getByRole('dialog').last();
  await dialog.getByTestId('lexical-percent').filter({ hasText: expected }).waitFor();
  return dialog;
}

async function explain(dialog, label, value) {
  await dialog.getByLabel(label, { exact: true }).fill(value);
  await button(dialog, 'Gửi ' + label.toLowerCase()).click();
  await dialog.getByText(value, { exact: true }).waitFor();
}

async function closeDialog(page) {
  await page.keyboard.press('Escape');
  await page.getByRole('dialog').waitFor({ state: 'hidden' });
}

function auth(token) {
  return { Authorization: 'Bearer ' + token, 'X-DATN-CSRF': '1', Origin: env.QA_WEB };
}

try {
  const { page: student } = await actor('STUDENT', '/student/thesis', { width: 390, height: 844 });
  const quota = student.getByTestId('draft-quota');
  await quota.filter({ hasText: /^2\/2$/ }).waitFor();
  const draft = student.getByTestId('draft-upload');
  await draft.locator('input[type=file]').setInputFiles(env.QA_FILE);
  const request = student.waitForResponse(r => r.url().endsWith('/similarity-precheck') && r.request().method() === 'POST');
  await button(draft, 'Kiểm tra bản nháp').click();
  assert.equal((await request).status(), 202);
  await button(student, 'Xem kết quả bản nháp').click({ timeout: 35_000 });
  let dialog = await expectResult(student, '100%');
  await dialog.locator('mark').filter({ hasText: /Tài liệu tự tạo/ }).waitFor();
  assert(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  assert.equal(await button(dialog, 'Xuất CSV').count(), 0);
  await closeDialog(student);
  await quota.filter({ hasText: /^1\/2$/ }).waitFor();
  assert.equal(await button(student, 'Xem báo cáo tương đồng').count(), 0);
  console.log('PASS sinh viên tải nháp, quota 2 → 1, xem highlight Word trên 390px, đóng bằng Escape');
  await draft.locator('input[type=file]').setInputFiles(env.QA_PDF);
  await button(draft, 'Kiểm tra bản nháp').click();
  const pdfDraft = student.getByRole('region', { name: 'Kiểm tra bản nháp' }).locator('article')
    .filter({ hasText: 'Kết quả một phần' });
  await button(pdfDraft, 'Xem kết quả bản nháp').click({ timeout: 35_000 });
  dialog = await expectResult(student, 'Chưa tính được');
  assert.equal(await dialog.locator('mark').count(), 0);
  await closeDialog(student);
  await quota.filter({ hasText: /^1\/2$/ }).waitFor();
  console.log('PASS PDF trang trắng hiển thị null và hoàn lượt nháp');

  const finalUpload = student.getByText('Quyển báo cáo ĐATN (PDF/DOCX)', { exact: true }).locator('../..');
  await finalUpload.locator('input[type=file]').setInputFiles(env.QA_FILE);
  const submission = student.waitForResponse(r => r.url().endsWith('/submissions') && r.request().method() === 'POST');
  await button(student, 'Nộp hồ sơ ĐATN cuối kỳ').click();
  assert.equal((await submission).status(), 201);
  await button(student, 'Xem báo cáo tương đồng').click();
  dialog = await expectResult(student, '100%');
  await dialog.getByLabel('Lịch sử kiểm tra').waitFor();
  await explain(dialog, 'Giải trình của sinh viên', 'Giải trình tổng hợp Phase 7');
  console.log('PASS nộp chính thức kích hoạt kiểm tra, lịch sử phiên bản và giải trình');

  const { page: advisor, token: advisorToken } = await actor('ADVISOR', '/advisor/students');
  await button(advisor, 'Xem báo cáo tương đồng').click();
  dialog = await expectResult(advisor, '100%');
  await dialog.getByLabel('Phiên bản bài nộp').waitFor();
  await explain(dialog, 'Nhận xét của GVHD', 'Ý kiến GVHD tổng hợp Phase 7');
  assert.equal(await button(dialog, /kiểm tra lại|xuất/iu).count(), 0);
  console.log('PASS GVHD xem báo cáo theo phiên bản và gửi nhận xét');

  const { page: faculty, token } = await actor('FACULTY', '/faculty/similarity');
  await button(faculty, 'Xem báo cáo tương đồng').click();
  dialog = await expectResult(faculty, '100%');
  await dialog.getByText('Giải trình tổng hợp Phase 7', { exact: true }).waitFor();
  await dialog.getByText('Ý kiến GVHD tổng hợp Phase 7', { exact: true }).waitFor();
  await explain(dialog, 'Kết luận của Khoa', 'Kết luận tổng hợp Phase 7');
  for (const [format, prefix] of [['CSV', [0xef, 0xbb, 0xbf]], ['PDF', [0x25, 0x50, 0x44, 0x46]]]) {
    const downloading = faculty.waitForEvent('download');
    await button(dialog, 'Xuất ' + format).click();
    const download = await downloading;
    assert.equal(download.suggestedFilename(), 'datn-similarity.' + format.toLowerCase());
    const content = await readFile(await download.path());
    assert.deepEqual([...content.subarray(0, prefix.length)], prefix);
  }
  await button(dialog, 'Xác minh hồ sơ').click();
  const approval = faculty.getByRole('dialog', { name: 'Xác minh hồ sơ đồ án' });
  await approval.getByRole('textbox').fill('Xác minh hồ sơ tổng hợp Phase 7');
  const verified = faculty.waitForResponse(r => r.url().endsWith('/verify'));
  await button(approval, 'Lưu quyết định').click();
  assert.equal((await verified).status(), 200);
  await approval.waitFor({ state: 'hidden' });
  await closeDialog(faculty);
  // The existing academic API creates the exact GVPB assignment; the browser under test only reads it.
  const assignment = await faculty.request.post(env.QA_WEB + '/api/v1/reviewer-assignments', {
    headers: auth(token),
    data: { assignment_id: env.QA_ASSIGNMENT, reviewer_id: env.QA_REVIEWER_ID },
  });
  assert.equal(assignment.status(), 201, await assignment.text());
  console.log('PASS Khoa đọc ý kiến, lưu kết luận và tải CSV BOM/PDF thực');

  const { page: reviewer } = await actor('REVIEWER', '/reviewer/assignments');
  await button(reviewer, 'Xem báo cáo tương đồng').click();
  dialog = await expectResult(reviewer, '100%');
  assert.equal(await dialog.getByLabel('Phiên bản bài nộp').count(), 0);
  await explain(dialog, 'Nhận xét phản biện', 'Ý kiến GVPB tổng hợp Phase 7');
  console.log('PASS GVPB xem đúng phiên bản được giao và ghi nhận xét');

  const readiness = await advisor.request.patch(env.QA_WEB + '/api/v1/thesis/assignments/' + env.QA_ASSIGNMENT + '/defense-eligibility', {
    headers: auth(advisorToken), data: { defense_eligibility: 'READY', reason: 'Hồ sơ tổng hợp đủ điều kiện thử nghiệm' },
  });
  assert.equal(readiness.status(), 200, await readiness.text());
  const tomorrow = Date.now() + 86_400_000;
  const schedule = await faculty.request.post(env.QA_WEB + '/api/v1/defense/schedules', {
    headers: auth(token), data: {
      panel_id: env.QA_PANEL_ID, assignment_id: env.QA_ASSIGNMENT, room: 'QA',
      start_at: new Date(tomorrow).toISOString(), end_at: new Date(tomorrow + 3_600_000).toISOString(),
    },
  });
  assert.equal(schedule.status(), 201, await schedule.text());
  await faculty.goto(env.QA_WEB + '/faculty/defenses');
  await button(faculty, 'Gắn phiên bản tương đồng').click();
  dialog = faculty.getByRole('dialog');
  await dialog.getByLabel('Phiên bản bài nộp').selectOption({ label: 'Phiên bản 1' });
  await button(dialog, 'Gắn phiên bản').click();
  await dialog.getByText('Đã gắn phiên bản cho phiên bảo vệ.', { exact: true }).waitFor();
  const { page: panel } = await actor('PANEL', '/council/schedules');
  await button(panel, 'Xem tóm tắt tương đồng').click();
  dialog = panel.getByRole('dialog');
  await dialog.getByText('100%', { exact: true }).waitFor();
  assert.equal(await dialog.locator('mark').count(), 0);
  assert.equal(await dialog.getByRole('textbox').count(), 0);
  console.log('PASS Khoa gắn phiên bản, Hội đồng chỉ xem tóm tắt');

  const { page: training } = await actor('TRAINING', '/training/similarity');
  await training.getByLabel('Lớp học phần').selectOption(env.QA_OFFERING);
  await training.getByText('Quy mô nhóm chưa đạt ngưỡng công bố thống kê.').waitFor();
  const { page: admin } = await actor('ADMIN', '/admin/similarity');
  await admin.getByText('Worker hoạt động', { exact: true }).waitFor();
  console.log('PASS Phòng Đào tạo áp ngưỡng tổng hợp, Admin xem metadata vận hành');

  await faculty.goto(env.QA_WEB + '/faculty/similarity');
  await faculty.getByRole('checkbox', { name: /Chọn phiên bản 1/ }).check();
  await button(faculty, 'Kiểm tra lại (1)').click();
  dialog = faculty.getByRole('dialog');
  await dialog.getByRole('textbox').fill('Yêu cầu kiểm tra lại phiên bản QA');
  const queued = faculty.waitForResponse(r => r.url().endsWith('/similarity-checks/recheck'));
  await button(dialog, 'Đưa vào hàng đợi').click();
  assert.equal((await queued).status(), 202);
  await faculty.getByText('Đã đưa 1 phiên bản vào hàng đợi.', { exact: true }).waitFor();
  console.log('PASS Khoa chọn phiên bản và đưa yêu cầu kiểm tra lại vào hàng đợi');
  await button(faculty, 'Kho đối chiếu').click();
  await button(faculty.locator('article').filter({ hasText: 'Nguồn do Khoa nạp' }), 'Thu hồi nguồn').click();
  dialog = faculty.getByRole('dialog');
  await dialog.getByRole('textbox').fill('Thu hồi nguồn QA qua giao diện');
  await button(dialog, 'Thu hồi').click();
  await faculty.getByRole('dialog').waitFor({ state: 'hidden' });
  await button(faculty, 'Bài nộp').click();
  await button(faculty, 'Xem báo cáo tương đồng').click();
  dialog = await expectResult(faculty, 'Chưa tính được');
  await dialog.getByText('Bằng chứng đã được ẩn theo quyền xử lý dữ liệu.').waitFor();
  assert.equal(await dialog.locator('mark').count(), 0);
  console.log('PASS thu hồi nguồn ẩn bằng chứng, hiển thị null riêng biệt');
  await closeDialog(faculty);
  await button(faculty, 'Chọn vai trò đang làm việc').click();
  await button(faculty, /Phòng Đào tạo/).click();
  await faculty.getByRole('link', { name: 'Thống kê tương đồng', exact: true }).click();
  await faculty.getByLabel('Lớp học phần').selectOption(env.QA_OFFERING);
  await faculty.getByText('Quy mô nhóm chưa đạt ngưỡng công bố thống kê.').waitFor();
  assert.equal(await button(faculty, 'Xem báo cáo tương đồng').count(), 0);
  await button(faculty, 'Menu tài khoản').click();
  await button(faculty, 'Đăng xuất').click();
  await faculty.waitForURL('**/login');
  assert.equal(await faculty.locator('mark').count(), 0);
  const { page: enterprise } = await actor('ENTERPRISE', '/enterprise/dashboard');
  await button(enterprise, 'Menu tài khoản').waitFor();
  assert.equal(await enterprise.getByRole('link', { name: /tương đồng/iu }).count(), 0);
  console.log('PASS đổi vai trò, đăng xuất và Enterprise không có mục tương đồng');
  assert.deepEqual(consoleErrors, []);
} catch (error) {
  if (currentPage && !currentPage.isClosed()) {
    console.error(currentPage.url(), (await currentPage.locator('body').innerText()).slice(-2200));
  }
  throw error;
} finally {
  await browser.close();
}
