import type { RubricCriterionItem } from '../types';

export const RUBRIC_LEVEL_GUIDE = [
  { grade: 'A', range: '8,5 – 10,0', label: 'Xuất sắc / Giỏi', desc: 'Đáp ứng vượt trội các chuẩn đầu ra, sản phẩm hoàn chỉnh, lập luận sắc bén.' },
  { grade: 'B', range: '7,0 – 8,4', label: 'Khá', desc: 'Đáp ứng tốt các yêu cầu cốt lõi, sản phẩm chạy ổn định, trình bày rõ ràng.' },
  { grade: 'C', range: '5,5 – 6,9', label: 'Trung bình', desc: 'Đáp ứng mức cơ bản các yêu cầu, còn một số hạn chế nhỏ về kỹ thuật/báo cáo.' },
  { grade: 'D', range: '4,0 – 5,4', label: 'Trung bình yếu', desc: 'Đạt mức tối thiểu, thiếu hụt đáng kể ở một số tiêu chí chuyên môn.' },
  { grade: 'F', range: '0,0 – 3,9', label: 'Không đạt', desc: 'Không đáp ứng chuẩn đầu ra học phần hoặc vi phạm nghiêm trọng yêu cầu.' },
] as const;

/**
 * Phiếu A1.1 — Cơ sở thực tập (10 chỉ báo nhị phân × 1.0đ = 10.0đ)
 * - Nhiệm vụ thực tập 1: 3 chỉ báo CLO (CLO1.1, CLO2.1, CLO3.1) = 3.0đ
 * - Nhiệm vụ thực tập 2: 3 chỉ báo CLO (CLO2.2, CLO3.2, CLO4.1) = 3.0đ
 * - Đạo đức nghề nghiệp & Nội quy: 4 chỉ báo = 4.0đ
 */
export const VINH_COMPANY_RUBRIC_A11: RubricCriterionItem[] = [
  {
    criterion_code: 'CLO1.1',
    criterion: 'NV1.1 — Vận dụng kiến thức nền tảng phân tích yêu cầu thực tế tại doanh nghiệp',
    label: 'NV1.1 — Vận dụng kiến thức nền tảng phân tích yêu cầu thực tế tại doanh nghiệp',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: true,
  },
  {
    criterion_code: 'CLO2.1',
    criterion: 'NV1.2 — Thiết kế/đề xuất giải pháp kỹ thuật phù hợp quy trình đơn vị',
    label: 'NV1.2 — Thiết kế/đề xuất giải pháp kỹ thuật phù hợp quy trình đơn vị',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: true,
  },
  {
    criterion_code: 'CLO3.1',
    criterion: 'NV1.3 — Triển khai công việc đúng công cụ, tiêu chuẩn kỹ thuật được giao',
    label: 'NV1.3 — Triển khai công việc đúng công cụ, tiêu chuẩn kỹ thuật được giao',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: true,
  },
  {
    criterion_code: 'CLO2.2',
    criterion: 'NV2.1 — Kiểm thử, đánh giá và hoàn thiện sản phẩm/nghiệp vụ thực tập',
    label: 'NV2.1 — Kiểm thử, đánh giá và hoàn thiện sản phẩm/nghiệp vụ thực tập',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: true,
  },
  {
    criterion_code: 'CLO3.2',
    criterion: 'NV2.2 — Phối hợp nhóm, giao tiếp chuyên môn và báo cáo tiến độ hiệu quả',
    label: 'NV2.2 — Phối hợp nhóm, giao tiếp chuyên môn và báo cáo tiến độ hiệu quả',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.1',
    criterion: 'NV2.3 — Tự học công nghệ mới, giải quyết vấn đề phát sinh độc lập',
    label: 'NV2.3 — Tự học công nghệ mới, giải quyết vấn đề phát sinh độc lập',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: true,
  },
  {
    criterion_code: 'ETHICS_1',
    criterion: 'Đạo đức 1 — Chấp hành nghiêm túc nội quy, giờ giấc và văn hóa doanh nghiệp',
    label: 'Đạo đức 1 — Chấp hành nghiêm túc nội quy, giờ giấc và văn hóa doanh nghiệp',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: false,
  },
  {
    criterion_code: 'ETHICS_2',
    criterion: 'Đạo đức 2 — Trung thực, bảo mật thông tin và tài sản số của đơn vị thực tập',
    label: 'Đạo đức 2 — Trung thực, bảo mật thông tin và tài sản số của đơn vị thực tập',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: false,
  },
  {
    criterion_code: 'ETHICS_3',
    criterion: 'Đạo đức 3 — Tinh thần cầu thị, tiếp thu góp ý từ cán bộ hướng dẫn tại cơ sở',
    label: 'Đạo đức 3 — Tinh thần cầu thị, tiếp thu góp ý từ cán bộ hướng dẫn tại cơ sở',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: false,
  },
  {
    criterion_code: 'ETHICS_4',
    criterion: 'Đạo đức 4 — Hoàn thành đầy đủ thời lượng, nhật ký và bàn giao kết quả đúng hạn',
    label: 'Đạo đức 4 — Hoàn thành đầy đủ thời lượng, nhật ký và bàn giao kết quả đúng hạn',
    max_score: 1,
    score: 1,
    weight: 0.1,
    raw_score: 1,
    achieved: true,
    clo_required: false,
  },
];

/**
 * Phiếu A1.2 — Giảng viên hướng dẫn (Mẫu trang 14 Đề cương ĐH Vinh — 8 tiêu chí CLO, tổng 10.0đ)
 */
export const VINH_ADVISOR_RUBRIC_A12: RubricCriterionItem[] = [
  {
    criterion_code: 'CLO2.2',
    criterion: 'Xác định bài toán, khảo sát yêu cầu và xây dựng đề cương đồ án',
    label: 'Xác định bài toán, khảo sát yêu cầu và xây dựng đề cương đồ án',
    max_score: 2.0,
    score: 1.8,
    weight: 0.2,
    raw_score: 1.8,
    clo_required: true,
  },
  {
    criterion_code: 'CLO2.3',
    criterion: 'Phân tích đặc tả hệ thống và lựa chọn phương pháp/mô hình phù hợp',
    label: 'Phân tích đặc tả hệ thống và lựa chọn phương pháp/mô hình phù hợp',
    max_score: 1.0,
    score: 0.9,
    weight: 0.1,
    raw_score: 0.9,
    clo_required: true,
  },
  {
    criterion_code: 'CLO2.4',
    criterion: 'Thiết kế kiến trúc phần mềm, cơ sở dữ liệu và giao diện người dùng',
    label: 'Thiết kế kiến trúc phần mềm, cơ sở dữ liệu và giao diện người dùng',
    max_score: 1.0,
    score: 0.9,
    weight: 0.1,
    raw_score: 0.9,
    clo_required: true,
  },
  {
    criterion_code: 'CLO3.4',
    criterion: 'Tuân thủ tiến độ hàng tuần, quản lý phiên bản mã nguồn (Git) và tác phong làm việc',
    label: 'Tuân thủ tiến độ hàng tuần, quản lý phiên bản mã nguồn (Git) và tác phong làm việc',
    max_score: 1.0,
    score: 0.9,
    weight: 0.1,
    raw_score: 0.9,
    clo_required: true,
  },
  {
    criterion_code: 'CLO2.5',
    criterion: 'Cài đặt giải pháp, tích hợp hệ thống và kiểm thử đạt chất lượng',
    label: 'Cài đặt giải pháp, tích hợp hệ thống và kiểm thử đạt chất lượng',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.2',
    criterion: 'Khả năng tự nghiên cứu tài liệu chuyên ngành, công nghệ mới',
    label: 'Khả năng tự nghiên cứu tài liệu chuyên ngành, công nghệ mới',
    max_score: 1.0,
    score: 0.8,
    weight: 0.1,
    raw_score: 0.8,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.3',
    criterion: 'Hình thức, cấu trúc và chuẩn mực trình bày quyển báo cáo ĐATN',
    label: 'Hình thức, cấu trúc và chuẩn mực trình bày quyển báo cáo ĐATN',
    max_score: 1.0,
    score: 0.9,
    weight: 0.1,
    raw_score: 0.9,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.4',
    criterion: 'Tính trung thực khoa học, trích dẫn tài liệu và kiểm soát đạo văn',
    label: 'Tính trung thực khoa học, trích dẫn tài liệu và kiểm soát đạo văn',
    max_score: 1.0,
    score: 0.9,
    weight: 0.1,
    raw_score: 0.9,
    clo_required: true,
  },
];

/**
 * Phiếu A2.1 — Giảng viên phản biện (Rubric 3 trang 5–6 & Mẫu trang 15 — 5 tiêu chí × 2.0đ = 10.0đ)
 */
export const VINH_REVIEWER_RUBRIC_A21: RubricCriterionItem[] = [
  {
    criterion_code: 'CLO3.3',
    criterion: 'Tính hợp lý của mục tiêu, phạm vi, phương pháp và công nghệ áp dụng',
    label: 'Tính hợp lý của mục tiêu, phạm vi, phương pháp và công nghệ áp dụng',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.3',
    criterion: 'Chất lượng phân tích, thiết kế kiến trúc, dữ liệu và độ sâu chuyên môn',
    label: 'Chất lượng phân tích, thiết kế kiến trúc, dữ liệu và độ sâu chuyên môn',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.4',
    criterion: 'Mức độ hoàn thiện của sản phẩm phần mềm, kết quả thực nghiệm và kiểm thử',
    label: 'Mức độ hoàn thiện của sản phẩm phần mềm, kết quả thực nghiệm và kiểm thử',
    max_score: 2.0,
    score: 1.6,
    weight: 0.2,
    raw_score: 1.6,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.5',
    criterion: 'Bố cục, ngôn ngữ khoa học, thuật ngữ chuyên ngành và chuẩn định dạng báo cáo',
    label: 'Bố cục, ngôn ngữ khoa học, thuật ngữ chuyên ngành và chuẩn định dạng báo cáo',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.6',
    criterion: 'Tính mới, khả năng ứng dụng thực tiễn và giá trị tham khảo của đồ án',
    label: 'Tính mới, khả năng ứng dụng thực tiễn và giá trị tham khảo của đồ án',
    max_score: 2.0,
    score: 1.6,
    weight: 0.2,
    raw_score: 1.6,
    clo_required: true,
  },
];

/**
 * Phiếu A2.2 — Hội đồng bảo vệ ĐATN (Rubric 4 trang 6–7 & Mẫu trang 16 — 5 tiêu chí × 2.0đ = 10.0đ)
 */
export const VINH_COUNCIL_RUBRIC_A22: RubricCriterionItem[] = [
  {
    criterion_code: 'CLO3.2',
    criterion: 'Nội dung khoa học, độ phức tạp kỹ thuật và tính hoàn chỉnh của giải pháp',
    label: 'Nội dung khoa học, độ phức tạp kỹ thuật và tính hoàn chỉnh của giải pháp',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO3.3',
    criterion: 'Kết quả thực nghiệm, demo trực tiếp hệ thống và minh chứng kiểm thử',
    label: 'Kết quả thực nghiệm, demo trực tiếp hệ thống và minh chứng kiểm thử',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.6',
    criterion: 'Kỹ năng thuyết trình, chuẩn bị slide và quản lý thời gian bảo vệ',
    label: 'Kỹ năng thuyết trình, chuẩn bị slide và quản lý thời gian bảo vệ',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.7',
    criterion: 'Trả lời câu hỏi phản biện của GVPB và thành viên Hội đồng chính xác, thuyết phục',
    label: 'Trả lời câu hỏi phản biện của GVPB và thành viên Hội đồng chính xác, thuyết phục',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
  {
    criterion_code: 'CLO4.8',
    criterion: 'Hình thức quyển báo cáo, tuân thủ chuẩn mực học thuật và tiếp thu chỉnh sửa',
    label: 'Hình thức quyển báo cáo, tuân thủ chuẩn mực học thuật và tiếp thu chỉnh sửa',
    max_score: 2.0,
    score: 1.7,
    weight: 0.2,
    raw_score: 1.7,
    clo_required: true,
  },
];

export function scoreToLetterAndGpa4(
  score: number | null | undefined,
): { letter: string; gpa4: number } | null {
  if (score === null || score === undefined || Number.isNaN(score)) return null;
  if (score >= 8.5) return { letter: 'A', gpa4: 4.0 };
  if (score >= 8.0) return { letter: 'B+', gpa4: 3.5 };
  if (score >= 7.0) return { letter: 'B', gpa4: 3.0 };
  if (score >= 6.5) return { letter: 'C+', gpa4: 2.5 };
  if (score >= 5.5) return { letter: 'C', gpa4: 2.0 };
  if (score >= 5.0) return { letter: 'D+', gpa4: 1.5 };
  if (score >= 4.0) return { letter: 'D', gpa4: 1.0 };
  return { letter: 'F', gpa4: 0.0 };
}
