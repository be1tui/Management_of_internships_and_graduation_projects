import type { UserRole } from '../types';

/**
 * LƯU Ý BẢO MẬT:
 * Phân quyền trên UI (RoleGuard / menu filtering) chỉ nhằm mục đích ẩn/hiện giao diện.
 * Mọi kiểm tra quyền RBAC và phạm vi bản ghi (object-level authorization: faculty_id,
 * enterprise_id, offering_id, assignment_id) BẮT BUỘC phải được xác thực tại backend server.
 */

export interface RoleMeta {
  code: UserRole;
  label: string;
  shortLabel: string;
  defaultPath: string;
  description: string;
}

export const ROLE_META: Record<UserRole, RoleMeta> = {
  STUDENT: {
    code: 'STUDENT',
    label: 'Sinh viên',
    shortLabel: 'Sinh viên',
    defaultPath: '/student/dashboard',
    description: 'Cổng theo dõi thực tập, ứng tuyển CV, đề tài và báo cáo tuần đồ án',
  },
  ENTERPRISE: {
    code: 'ENTERPRISE',
    label: 'Doanh nghiệp liên kết',
    shortLabel: 'Doanh nghiệp',
    defaultPath: '/enterprise/dashboard',
    description: 'Đăng tin tuyển thực tập, xét CV ứng viên và đánh giá sinh viên thực tập',
  },
  ADVISOR: {
    code: 'ADVISOR',
    label: 'Giảng viên hướng dẫn',
    shortLabel: 'GVHD',
    defaultPath: '/advisor/dashboard',
    description: 'Thẩm định đề tài, nhận xét báo cáo tuần và chấm điểm hướng dẫn',
  },
  REVIEWER: {
    code: 'REVIEWER',
    label: 'Giảng viên phản biện',
    shortLabel: 'Phản biện',
    defaultPath: '/reviewer/assignments',
    description: 'Phản biện độc lập hồ sơ khóa luận trước khi xét điều kiện bảo vệ',
  },
  FACULTY: {
    code: 'FACULTY',
    label: 'Quản lý khoa',
    shortLabel: 'Khoa',
    defaultPath: '/faculty/dashboard',
    description: 'Duyệt DN tự tìm, đối tác liên kết, phân công GVHD và xếp lịch hội đồng',
  },
  TRAINING: {
    code: 'TRAINING',
    label: 'Phòng Đào tạo / Khảo thí',
    shortLabel: 'Đào tạo',
    defaultPath: '/training/offerings',
    description: 'Mở đợt học phần, cấu hình chính sách điểm, khóa/công bố và phúc khảo',
  },
  PANEL: {
    code: 'PANEL',
    label: 'Hội đồng bảo vệ',
    shortLabel: 'Hội đồng',
    defaultPath: '/council/schedules',
    description: 'Chấm điểm rubric bảo vệ độc lập và xác nhận biên bản hội đồng',
  },
  ADMIN: {
    code: 'ADMIN',
    label: 'Quản trị hệ thống',
    shortLabel: 'Quản trị',
    defaultPath: '/admin/users',
    description: 'Quản lý tài khoản, gán vai trò theo phạm vi, nhật ký audit và sao lưu',
  },
};

export function getDefaultPathForRole(role: UserRole): string {
  return ROLE_META[role]?.defaultPath ?? '/student/dashboard';
}

export function hasAnyRole(userRoles: UserRole[], allowedRoles: UserRole[]): boolean {
  if (allowedRoles.length === 0) return true;
  return userRoles.some((r) => allowedRoles.includes(r));
}
