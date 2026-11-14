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
  await page.getByRole('button', { name: 'Danh mục học vụ', exact: true }).click();
  await page.getByText('Chưa có danh mục', { exact: true }).waitFor();
  const kind = page.getByRole('combobox', { name: 'Loại danh mục học vụ', exact: true });
  const submit = async (path, label, expected = 201) => {
    const response = page.waitForResponse(r => r.url().endsWith(`/academic/${path}`) && r.request().method() === 'POST');
    await page.getByRole('button', { name: label, exact: true }).click();
    const result = await response;
    assert.equal(result.status(), expected);
    return result;
  };
  await page.getByLabel('Mã danh mục', { exact: true }).fill('E2E');
  await page.getByLabel('Tên danh mục', { exact: true }).fill('Khoa kiểm thử E2E');
  await submit('faculties', 'Tạo khoa');
  await page.getByRole('cell', { name: 'Khoa kiểm thử E2E', exact: true }).waitFor();
  // Duplicate keys must display server errors and preserve the form; no fake success.
  await page.getByLabel('Mã danh mục', { exact: true }).fill('E2E');
  await page.getByLabel('Tên danh mục', { exact: true }).fill('Tên trùng không được tạo');
  await submit('faculties', 'Tạo khoa', 409);
  await page.getByRole('alert').getByText('Dữ liệu hoặc trạng thái vi phạm ràng buộc', { exact: true }).waitFor();
  assert.equal(await page.getByLabel('Mã danh mục', { exact: true }).inputValue(), 'E2E');
  await kind.selectOption('programs');
  await page.getByLabel('Khoa của chương trình', { exact: true }).selectOption({ label: 'Khoa kiểm thử E2E' });
  await page.getByLabel('Mã danh mục', { exact: true }).fill('E2E');
  await page.getByLabel('Tên danh mục', { exact: true }).fill('Chương trình E2E');
  await submit('programs', 'Tạo chương trình đào tạo');
  await page.getByRole('cell', { name: 'Chương trình E2E', exact: true }).waitFor();
  await kind.selectOption('classes');
  await page.getByLabel('Chương trình của lớp', { exact: true }).selectOption({ label: 'E2E · Chương trình E2E' });
  await page.getByLabel('Mã danh mục', { exact: true }).fill('E2E_CLASS');
  await page.getByLabel('Khóa học', { exact: true }).fill('E2E');
  await submit('classes', 'Tạo lớp học');
  await page.getByRole('cell', { name: 'E2E_CLASS', exact: true }).waitFor();
  await kind.selectOption('terms');
  await page.getByLabel('Năm học', { exact: true }).fill('E2E');
  await page.getByLabel('Học kỳ', { exact: true }).selectOption('1');
  await page.getByLabel('Ngày bắt đầu học kỳ', { exact: true }).fill(process.env.DATN_E2E_START);
  await page.getByLabel('Ngày kết thúc học kỳ', { exact: true }).fill(process.env.DATN_E2E_END);
  await submit('terms', 'Tạo học kỳ');
  await page.getByRole('cell', { name: 'E2E - HK1', exact: true }).waitFor();
  await page.reload();
  await page.getByRole('button', { name: 'Danh mục học vụ', exact: true }).click();
  await page.getByRole('cell', { name: 'Khoa kiểm thử E2E', exact: true }).waitFor();
  assert.deepEqual(errors, []);
  writeFileSync('../.runtime/catalog-e2e-result.json', JSON.stringify({ status: 'PASS', checks: ['empty-catalog', 'faculty-create', 'duplicate409-error-form-retained', 'program-create', 'class-create', 'term-create', 'reload-persisted'] }, null, 2));
} catch (error) {
  writeFileSync('../.runtime/catalog-e2e-error.txt', String(error.stack ?? error));
  await page.screenshot({ path: '../.runtime/catalog-e2e-error.png', fullPage: true });
  throw error;
} finally {
  await browser.close();
}
