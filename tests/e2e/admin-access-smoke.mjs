import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { chromium } from 'playwright';

const browser = await chromium.launch({ headless: true, channel: 'msedge' });
const page = await browser.newPage();
const errors = [];
page.on('pageerror', error => errors.push(error.message));
try {
  await page.goto('http://127.0.0.1:3001/login');
  await page.locator('#identifier').fill('e2e_admin');
  await page.locator('#password').fill(process.env.DATN_E2E_PASSWORD);
  await page.getByRole('button', { name: 'Đăng nhập hệ thống', exact: true }).click();
  await page.waitForURL('**/admin/users');
  await page.getByRole('button', { name: 'Mời tài khoản mới', exact: true }).click();
  await page.getByRole('textbox', { name: 'Tên đăng nhập được mời', exact: true }).fill('e2e_invited_staff');
  await page.getByRole('textbox', { name: 'Email được mời', exact: true }).fill('e2e_invited_staff@example.org');
  await page.getByRole('combobox', { name: 'Vai trò cần cấp', exact: true }).selectOption('TRAINING');
  await page.getByRole('combobox', { name: 'Khoa của quyền', exact: true }).selectOption({ label: 'Khoa kiểm thử E2E' });
  assert.equal(await page.getByRole('button', { name: 'Xác nhận mời tài khoản', exact: true }).isDisabled(), true);
  await page.getByRole('checkbox', { name: 'Đã đối chiếu danh sách nhân sự và phạm vi được phê duyệt', exact: true }).check();
  const approve = async (title, method, predicate, expectedStatus) => {
    const dialog = page.getByRole('dialog', { name: title, exact: true });
    await dialog.locator('textarea').fill('Quyết định nhân sự và phân quyền chính thức trong E2E');
    const response = page.waitForResponse(r => r.request().method() === method && predicate(r.url()));
    await dialog.getByRole('button', { name: 'Xác nhận', exact: true }).click();
    const result = await response;
    if (expectedStatus) assert.equal(result.status(), expectedStatus);
    else assert.ok(result.status() === 200 || result.status() === 201, `Unexpected HTTP ${result.status()}`);
    return (await result.json()).data;
  };
  await page.getByRole('button', { name: 'Xác nhận mời tài khoản', exact: true }).click();
  const invited = await approve('Quyết định mời tài khoản', 'POST', url => url.endsWith('/admin/users/invite'));
  assert.equal(invited.status, 'INVITED');
  await page.getByPlaceholder('Tìm họ tên, email, username, vai trò...', { exact: true }).fill('e2e_invited_staff');
  const userRow = page.getByRole('row').filter({ hasText: 'e2e_invited_staff@example.org' });
  await userRow.getByRole('button', { name: 'Quản lý quyền', exact: true }).click();
  await page.getByRole('combobox', { name: 'Vai trò cần cấp', exact: true }).selectOption('ADVISOR');
  await page.getByRole('combobox', { name: 'Phạm vi quyền', exact: true }).selectOption('OFFERING');
  await page.getByRole('combobox', { name: 'Khoa của quyền', exact: true }).selectOption({ label: 'Khoa kiểm thử E2E' });
  await page.getByRole('combobox', { name: 'Đợt của quyền', exact: true }).selectOption({ label: 'Đợt tạo qua trình duyệt E2E · ACTIVE' });
  await page.getByRole('button', { name: 'Cấp thêm vai trò', exact: true }).click();
  const assigned = await approve('Quyết định cấp quyền', 'POST', url => url.endsWith(`/admin/users/${invited.id}/roles`));
  const advisor = assigned.assignments.find(r => r.role_code === 'ADVISOR');
  assert.ok(advisor.faculty_id && advisor.offering_id);
  const advisorRow = page.getByRole('row').filter({ has: page.getByRole('cell', { name: 'ADVISOR', exact: true }) });
  await advisorRow.getByRole('button', { name: 'Đổi thời hạn', exact: true }).click();
  await page.getByLabel('Hiệu lực từ', { exact: true }).fill(new Date(Date.now() + 2 * 86400000).toISOString().slice(0, 16));
  await page.getByLabel('Hiệu lực đến', { exact: true }).fill(new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 16));
  // A real parallel API decision and refetch must not replace the snapshot being edited.
  await page.evaluate(async ({ userId, assignmentId }) => {
    const { apiClient } = await import('/src/lib/api-client.ts');
    const { queryClient } = await import('/src/lib/query-client.ts');
    const current = (await apiClient.get(`/admin/users/${userId}/roles`)).data.data;
    await apiClient.patch(`/admin/users/${userId}/roles/${assignmentId}`, { expected_revision: current.revision, reason: 'Quyết định song song giữ nguyên hiệu lực hiện tại', valid_from: null, valid_to: null });
    await queryClient.invalidateQueries({ queryKey: ['admin-role-assignments', userId] });
  }, { userId: invited.id, assignmentId: advisor.id });
  await page.getByRole('button', { name: 'Lưu thời hạn quyền', exact: true }).click();
  await approve('Quyết định đổi thời hạn', 'PATCH', url => url.endsWith(`/roles/${advisor.id}`), 409);
  await page.getByRole('alert').getByText('Quyền hoặc trạng thái tài khoản đã thay đổi; cần tải lại', { exact: true }).waitFor();
  await advisorRow.getByRole('button', { name: 'Đổi thời hạn', exact: true }).click();
  await page.getByLabel('Hiệu lực từ', { exact: true }).fill(new Date(Date.now() + 2 * 86400000).toISOString().slice(0, 16));
  await page.getByLabel('Hiệu lực đến', { exact: true }).fill(new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 16));
  await page.getByRole('button', { name: 'Lưu thời hạn quyền', exact: true }).click();
  const scheduled = await approve('Quyết định đổi thời hạn', 'PATCH', url => url.endsWith(`/roles/${advisor.id}`));
  assert.equal(scheduled.assignments.find(r => r.id === advisor.id).state, 'SCHEDULED');
  await advisorRow.getByRole('cell', { name: 'SCHEDULED', exact: true }).waitFor();
  await advisorRow.getByRole('button', { name: 'Thu hồi quyền', exact: true }).click();
  const revoked = await approve('Quyết định thu hồi quyền', 'DELETE', url => url.endsWith(`/roles/${advisor.id}`));
  assert.equal(revoked.assignments.length, 1);
  assert.equal(revoked.assignments[0].role_code, 'TRAINING');
  await advisorRow.waitFor({ state: 'detached' });
  assert.deepEqual(errors, []);
  writeFileSync('../.runtime/admin-access-e2e-result.json', JSON.stringify({ status: 'PASS', invited_user_id: invited.id, checks: ['official-source-confirmation', 'smtp-invite', 'faculty-role', 'offering-grant', 'stale-editor-after-real-refetch409', 'future-period', 'revoke-preserve-training'] }, null, 2));
} catch (error) {
  writeFileSync('../.runtime/admin-access-e2e-error.txt', String(error.stack ?? error));
  await page.screenshot({ path: '../.runtime/admin-access-e2e-error.png', fullPage: true });
  throw error;
} finally {
  await browser.close();
}
