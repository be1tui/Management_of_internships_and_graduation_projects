import { z } from 'zod';

export const loginSchema = z.object({
  identifier: z
    .string()
    .trim()
    .min(1, 'Vui lòng nhập email hoặc mã tài khoản'),
  password: z.string().min(1, 'Vui lòng nhập mật khẩu'),
});

export const forgotPasswordSchema = z.object({
  identifier: z
    .string()
    .trim()
    .min(1, 'Vui lòng nhập email hoặc mã định danh'),
});

export const resetPasswordSchema = z
  .object({
    new_password: z
      .string()
      .min(12, 'Mật khẩu phải có ít nhất 12 ký tự')
      .max(128, 'Mật khẩu tối đa 128 ký tự'),
    confirm_password: z.string().min(1, 'Vui lòng xác nhận mật khẩu mới'),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: 'Mật khẩu xác nhận không khớp',
    path: ['confirm_password'],
  });

export const activateAccountSchema = z
  .object({
    new_password: z
      .string()
      .min(12, 'Mật khẩu phải có ít nhất 12 ký tự')
      .max(128, 'Mật khẩu tối đa 128 ký tự'),
    confirm_password: z.string().min(1, 'Vui lòng xác nhận mật khẩu'),
    accept_terms: z.boolean().refine((v) => v === true, {
      message: 'Bạn cần đồng ý với quy chế sử dụng và chính sách bảo mật dữ liệu',
    }),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: 'Mật khẩu xác nhận không khớp',
    path: ['confirm_password'],
  });

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, 'Vui lòng nhập mật khẩu hiện tại'),
    new_password: z
      .string()
      .min(12, 'Mật khẩu mới phải có ít nhất 12 ký tự')
      .max(128, 'Mật khẩu tối đa 128 ký tự'),
    confirm_password: z.string().min(1, 'Vui lòng xác nhận mật khẩu mới'),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: 'Mật khẩu xác nhận không khớp',
    path: ['confirm_password'],
  })
  .refine((v) => v.current_password !== v.new_password, {
    message: 'Mật khẩu mới phải khác mật khẩu hiện tại',
    path: ['new_password'],
  });

export const profileUpdateSchema = z.object({
  phone: z
    .string()
    .trim()
    .regex(/^(0|\+84)[0-9]{8,10}$/, 'Số điện thoại Việt Nam không hợp lệ')
    .or(z.literal('')),
  alternate_email: z
    .string()
    .trim()
    .email('Email liên hệ phụ không đúng định dạng')
    .or(z.literal('')),
  contact_address: z.string().max(250, 'Địa chỉ tối đa 250 ký tự'),
  bio: z.string().max(500, 'Giới thiệu tối đa 500 ký tự'),
  skills: z.string().max(300, 'Kỹ năng tối đa 300 ký tự').optional(),
});

export const weeklyReportSchema = z.object({
  completed_tasks: z
    .string()
    .trim()
    .min(10, 'Vui lòng mô tả công việc đã hoàn thành (tối thiểu 10 ký tự)'),
  issues: z.string().trim(),
  next_plan: z
    .string()
    .trim()
    .min(5, 'Vui lòng nêu kế hoạch tuần tiếp theo'),
  progress_percent: z
    .number()
    .min(0, 'Tiến độ từ 0% đến 100%')
    .max(100, 'Tiến độ từ 0% đến 100%'),
});

export const topicProposalSchema = z.object({
  proposed_title: z
    .string()
    .trim()
    .min(10, 'Tên đề tài tiếng Việt tối thiểu 10 ký tự')
    .max(300, 'Tên đề tài tối đa 300 ký tự'),
  english_title: z.string().trim().max(300).optional(),
  problem_statement: z
    .string()
    .trim()
    .min(15, 'Vui lòng trình bày bối cảnh/vấn đề'),
  objectives: z.string().trim().min(15, 'Vui lòng nêu mục tiêu đề tài'),
  scope: z.string().trim().min(10, 'Vui lòng nêu phạm vi thực hiện'),
  features: z.string().trim().min(10, 'Vui lòng liệt kê sản phẩm/chức năng dự kiến'),
  technology_stack: z.string().trim().min(3, 'Vui lòng nhập công nghệ dự kiến'),
  preliminary_plan: z.string().trim().min(10, 'Vui lòng nhập kế hoạch sơ bộ'),
  keywords: z.string().trim().min(2, 'Vui lòng nhập từ khóa'),
  advisor_id: z.string().min(1, 'Vui lòng chọn giảng viên hướng dẫn'),
});

export const externalCompanySchema = z.object({
  company_name: z.string().trim().min(3, 'Vui lòng nhập tên đầy đủ doanh nghiệp'),
  tax_code: z.string().trim().max(30),
  website: z.string().trim().optional(),
  address: z.string().trim().min(5, 'Vui lòng nhập địa chỉ thực tập'),
  contact_name: z.string().trim().min(2, 'Vui lòng nhập họ tên người phụ trách'),
  contact_position: z.string().trim().optional(),
  contact_email: z.string().trim().email('Email người liên hệ không hợp lệ'),
  contact_phone: z
    .string()
    .trim()
    .regex(/^(0|\+84)[0-9]{8,10}$/, 'Số điện thoại liên hệ không hợp lệ'),
  position_name: z.string().trim().min(2, 'Vui lòng nhập vị trí thực tập'),
  work_mode: z.enum(['ONSITE', 'HYBRID', 'REMOTE']),
  start_date: z.string().min(1, 'Chọn ngày bắt đầu'),
  end_date: z.string().min(1, 'Chọn ngày kết thúc'),
  job_description: z.string().trim().min(10, 'Mô tả công việc tối thiểu 10 ký tự'),
  privacy_consent: z.boolean().refine((v) => v === true, {
    message: 'Cần xác nhận cam kết dữ liệu và quyền riêng tư',
  }),
});

export const profileSchema = profileUpdateSchema;

export type LoginFormValues = z.infer<typeof loginSchema>;
export type ForgotPasswordValues = z.infer<typeof forgotPasswordSchema>;
export type ResetPasswordValues = z.infer<typeof resetPasswordSchema>;
export type ActivateAccountValues = z.infer<typeof activateAccountSchema>;
export type ChangePasswordValues = z.infer<typeof changePasswordSchema>;
export type ProfileValues = z.infer<typeof profileUpdateSchema>;
export type WeeklyReportValues = z.infer<typeof weeklyReportSchema>;
export type TopicProposalValues = z.infer<typeof topicProposalSchema>;
export type ExternalCompanyValues = z.infer<typeof externalCompanySchema>;
