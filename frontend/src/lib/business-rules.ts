import type {
  DefenseSchedule,
  GradeStatus,
  GradingPolicyConfig,
  RubricCriterionItem,
} from '../types';

import { scoreToLetterAndGpa4 } from './vinh-rubrics';

export interface GradePolicyWeights {
  weight_tt: number;
  weight_datn: number;
  advisor_weight: number;
  council_weight: number;
  weight_advisor?: number | null;
  weight_reviewer?: number | null;
  weight_council?: number | null;
  formula_mode?: 'FOUR_COMPONENT' | 'LEGACY_TWO_STAGE';
  policy_json: Pick<
    GradingPolicyConfig,
    'min_pass_tt' | 'min_pass_datn' | 'min_pass_council' | 'min_pass_final' | 'digits'
  > & { formula_mode?: 'FOUR_COMPONENT' | 'LEGACY_TWO_STAGE' };
}

export interface ComputedGradeResult {
  grade_status: 'INCOMPLETE' | 'CALCULATED';
  a1_score: number | null;
  a2_score: number | null;
  datn_score: number | null;
  final_score: number | null;
  final_display_score: number | null;
  letter_grade: string | null;
  gpa_4: number | null;
  passed: boolean | null;
}

/**
 * Làm tròn ROUND_HALF_UP tránh sai lệch dấu phẩy động nhị phân (vd: 8.05 -> 8.1)
 */
export function roundHalfUp(value: number, digits = 1): number {
  const factor = Math.pow(10, digits);
  // Multiply with small epsilon compensation for exact binary representation issues like 8.05 * 10 = 80.49999999999999
  const shifted = Number(`${value}e${digits}`);
  const rounded = shifted >= 0 ? Math.floor(shifted + 0.5) : Math.ceil(shifted - 0.5);
  return rounded / factor;
}

/**
 * Tính điểm ĐATN và Tổng kết hỗ trợ cả 2 chế độ:
 * - FOUR_COMPONENT (chuẩn ĐH Vinh): A1 = 0.6*A1.1 + 0.4*A1.2; A2 = 0.2*A2.1 + 0.8*A2.2; HP = 0.5*A1 + 0.5*A2 (30/20/10/40)
 * - LEGACY_TWO_STAGE: ĐATN = advisor_weight*GVHD + council_weight*HĐ; HP = weight_tt*TT + weight_datn*ĐATN
 * - Nếu thiếu bất kỳ thành phần bắt buộc nào (null/undefined) -> INCOMPLETE, KHÔNG thay NULL bằng 0.
 */
export function computeFinalGrades(params: {
  tt_score: number | null | undefined;
  advisor_score: number | null | undefined;
  reviewer_score?: number | null | undefined;
  council_score: number | null | undefined;
  reviewer_required?: boolean;
  policy: GradePolicyWeights;
}): ComputedGradeResult {
  const { tt_score, advisor_score, reviewer_score, council_score, policy } = params;
  const reviewerRequired = params.reviewer_required ?? true;
  const formulaMode =
    policy.formula_mode ??
    policy.policy_json.formula_mode ??
    (policy.weight_advisor != null ? 'FOUR_COMPONENT' : 'LEGACY_TWO_STAGE');

  const incomplete = (): ComputedGradeResult => ({
    grade_status: 'INCOMPLETE',
    a1_score: null,
    a2_score: null,
    datn_score: null,
    final_score: null,
    final_display_score: null,
    letter_grade: null,
    gpa_4: null,
    passed: null,
  });

  if (
    tt_score === null ||
    tt_score === undefined ||
    advisor_score === null ||
    advisor_score === undefined ||
    council_score === null ||
    council_score === undefined
  ) {
    return incomplete();
  }

  const scale = 10000;
  const digits = policy.policy_json.digits ?? 1;
  const ttInt = Math.round(tt_score * scale);
  const advInt = Math.round(advisor_score * scale);
  const couInt = Math.round(council_score * scale);

  let a1Score: number | null = null;
  let a2Score: number | null = null;
  let datnRaw = 0;
  let finalRaw = 0;

  if (formulaMode === 'FOUR_COMPONENT') {
    let wTt = Math.round((policy.weight_tt ?? 0.3) * scale);
    let wAdv = Math.round((policy.weight_advisor ?? 0.2) * scale);
    let wRev = Math.round((policy.weight_reviewer ?? 0.1) * scale);
    let wCou = Math.round((policy.weight_council ?? 0.4) * scale);

    const needsReviewer = reviewerRequired && wRev > 0;
    if (needsReviewer && (reviewer_score === null || reviewer_score === undefined)) {
      return incomplete();
    }
    if (!reviewerRequired && wRev > 0 && (reviewer_score === null || reviewer_score === undefined)) {
      const denom = wTt + wAdv + wCou;
      if (denom > 0) {
        wTt = Math.round((wTt * scale) / denom);
        wAdv = Math.round((wAdv * scale) / denom);
        wCou = scale - wTt - wAdv;
        wRev = 0;
      }
    }

    const revInt =
      reviewer_score !== null && reviewer_score !== undefined ? Math.round(reviewer_score * scale) : 0;

    if (wTt + wAdv > 0) {
      a1Score = Math.round(((ttInt * wTt + advInt * wAdv) / (wTt + wAdv)) ) / scale;
    }
    if (wRev + wCou > 0) {
      a2Score = Math.round((revInt * wRev + couInt * wCou) / (wRev + wCou)) / scale;
    }
    const wDatnEff = wAdv + wRev + wCou;
    datnRaw =
      wDatnEff > 0 ? (advInt * wAdv + revInt * wRev + couInt * wCou) / (wDatnEff * scale) : council_score;
    finalRaw = (ttInt * wTt + advInt * wAdv + revInt * wRev + couInt * wCou) / (scale * scale);
  } else {
    const wAdv = Math.round(policy.advisor_weight * scale);
    const wCou = Math.round(policy.council_weight * scale);
    const wTt = Math.round(policy.weight_tt * scale);
    const wDatn = Math.round(policy.weight_datn * scale);

    datnRaw = (advInt * wAdv + couInt * wCou) / (scale * scale);
    finalRaw = (ttInt * wTt + Math.round(datnRaw * scale) * wDatn) / (scale * scale);
  }

  const datnRounded4 = Math.round(datnRaw * scale) / scale;
  const finalRounded4 = Math.round(finalRaw * scale) / scale;
  const displayScore = roundHalfUp(finalRaw, digits);
  const converted = scoreToLetterAndGpa4(displayScore);

  const ttDisp = roundHalfUp(tt_score, digits);
  const datnDisp = roundHalfUp(datnRaw, digits);
  const couDisp = roundHalfUp(council_score, digits);

  const passed =
    ttDisp >= policy.policy_json.min_pass_tt &&
    datnDisp >= policy.policy_json.min_pass_datn &&
    couDisp >= policy.policy_json.min_pass_council &&
    displayScore >= policy.policy_json.min_pass_final;

  return {
    grade_status: 'CALCULATED',
    a1_score: a1Score,
    a2_score: a2Score,
    datn_score: datnRounded4,
    final_score: finalRounded4,
    final_display_score: displayScore,
    letter_grade: converted?.letter ?? null,
    gpa_4: converted?.gpa4 ?? null,
    passed,
  };
}

export function computeRubricScore(items: RubricCriterionItem[]): number {
  if (items.length === 0) return 0;
  const usesDirectPoints = items.every(
    (item) => typeof item.max_score === 'number' && item.max_score > 0 && typeof item.score === 'number',
  );
  if (usesDirectPoints) {
    const total = items.reduce((acc, item) => {
      const maxSc = item.max_score ?? 10;
      const sc = Math.max(0, Math.min(maxSc, Number(item.score) || 0));
      return acc + sc;
    }, 0);
    return Math.round(total * 100) / 100;
  }
  const total = items.reduce((acc, item) => {
    const score = Math.max(0, Math.min(10, Number(item.raw_score) || 0));
    return acc + score * item.weight;
  }, 0);
  return Math.round(total * 100) / 100;
}

export const ALLOWED_GRADE_TRANSITIONS: Record<GradeStatus, GradeStatus[]> = {
  INCOMPLETE: ['CALCULATED'],
  CALCULATED: ['APPROVED', 'INCOMPLETE'],
  APPROVED: ['LOCKED'],
  LOCKED: ['PUBLISHED'],
  PUBLISHED: [],
};

export function canTransitionGradeStatus(from: GradeStatus, to: GradeStatus): boolean {
  return ALLOWED_GRADE_TRANSITIONS[from]?.includes(to) ?? false;
}

export interface ScheduleOverlapCheckInput {
  id?: string;
  panel_id: string;
  assignment_id: string;
  student_id: string;
  advisor_id: string;
  reviewer_id?: string | null;
  room: string;
  start_at: string;
  end_at: string;
  panel_staff_ids: string[];
}

export interface ScheduleConflict {
  type: 'ROOM' | 'STUDENT' | 'PANEL_MEMBER' | 'ADVISOR_REVIEWER';
  message: string;
  conflicting_schedule_id: string;
}

/**
 * Kiểm tra xung đột lịch bảo vệ theo khoảng nửa mở [start_at, end_at).
 * Lịch sát nhau (vd: 08:00-09:00 và 09:00-10:00) KHÔNG chồng lấn.
 * Lịch CANCELLED / POSTPONED không chiếm tài nguyên.
 */
export function findDefenseScheduleConflicts(
  candidate: ScheduleOverlapCheckInput,
  existingSchedules: Array<
    DefenseSchedule & { panel_staff_ids?: string[] }
  >,
): ScheduleConflict[] {
  const startA = new Date(candidate.start_at).getTime();
  const endA = new Date(candidate.end_at).getTime();
  if (Number.isNaN(startA) || Number.isNaN(endA) || endA <= startA) {
    return [
      {
        type: 'ROOM',
        message: 'Thời gian kết thúc phải lớn hơn thời gian bắt đầu.',
        conflicting_schedule_id: '',
      },
    ];
  }

  const conflicts: ScheduleConflict[] = [];
  const normalizeRoom = (r: string) => r.trim().toLowerCase().replace(/\s+/g, ' ');

  for (const s of existingSchedules) {
    if (candidate.id && s.id === candidate.id) continue;
    if (s.status === 'CANCELLED' || s.status === 'POSTPONED') continue;

    const startB = new Date(s.start_at).getTime();
    const endB = new Date(s.end_at).getTime();
    // Half-open [start, end) overlap condition
    const overlaps = startA < endB && startB < endA;
    if (!overlaps) continue;

    if (normalizeRoom(candidate.room) === normalizeRoom(s.room)) {
      conflicts.push({
        type: 'ROOM',
        message: `Trùng phòng "${s.room}" với phiên bảo vệ của ${s.student_name}.`,
        conflicting_schedule_id: s.id,
      });
    }

    if (candidate.student_id === s.student_id || candidate.assignment_id === s.assignment_id) {
      conflicts.push({
        type: 'STUDENT',
        message: `Sinh viên ${s.student_name} đã có lịch bảo vệ trùng giờ.`,
        conflicting_schedule_id: s.id,
      });
    }

    const otherStaff = new Set(s.panel_staff_ids ?? []);
    const sharedMember = candidate.panel_staff_ids.find((id) => otherStaff.has(id));
    if (sharedMember) {
      conflicts.push({
        type: 'PANEL_MEMBER',
        message: `Thành viên hội đồng bị trùng lịch ở phiên của ${s.student_name} (${s.room}).`,
        conflicting_schedule_id: s.id,
      });
    }

    if (
      candidate.advisor_id === s.advisor_id ||
      (candidate.reviewer_id && s.reviewer_id && candidate.reviewer_id === s.reviewer_id)
    ) {
      conflicts.push({
        type: 'ADVISOR_REVIEWER',
        message: `GVHD trùng lịch tham dự phiên của ${s.student_name}.`,
        conflicting_schedule_id: s.id,
      });
    }
  }

  return conflicts;
}

export type UploadCategory =
  | 'CV'
  | 'TOPIC_DOCX'
  | 'COMPANY_FORM'
  | 'REPORT'
  | 'WEEKLY_EVIDENCE'
  | 'AVATAR';

export const UPLOAD_RULES: Record<
  UploadCategory,
  { extensions: string[]; mimes: string[]; maxBytes: number; label: string }
> = {
  CV: {
    extensions: ['.pdf', '.docx'],
    mimes: [
      'application/pdf',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    ],
    maxBytes: 10 * 1024 * 1024,
    label: 'PDF hoặc DOCX (tối đa 10 MB)',
  },
  TOPIC_DOCX: {
    extensions: ['.docx', '.pdf'],
    mimes: [
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'application/pdf',
    ],
    maxBytes: 20 * 1024 * 1024,
    label: 'DOCX hoặc PDF đặc tả đề tài (tối đa 20 MB)',
  },
  COMPANY_FORM: {
    extensions: ['.pdf', '.png', '.jpg', '.jpeg', '.docx'],
    mimes: [
      'application/pdf',
      'image/png',
      'image/jpeg',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    ],
    maxBytes: 15 * 1024 * 1024,
    label: 'PDF, PNG, JPG hoặc DOCX (tối đa 15 MB)',
  },
  REPORT: {
    extensions: ['.pdf', '.docx'],
    mimes: [
      'application/pdf',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    ],
    maxBytes: 30 * 1024 * 1024,
    label: 'PDF hoặc DOCX (tối đa 30 MB)',
  },
  WEEKLY_EVIDENCE: {
    extensions: ['.pdf', '.docx', '.png', '.jpg', '.jpeg', '.zip'],
    mimes: [
      'application/pdf',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'image/png',
      'image/jpeg',
      'application/zip',
      'application/x-zip-compressed',
    ],
    maxBytes: 30 * 1024 * 1024,
    label: 'PDF, DOCX, PNG, JPG hoặc ZIP (tối đa 30 MB)',
  },
  AVATAR: {
    extensions: ['.png', '.jpg', '.jpeg', '.webp'],
    mimes: ['image/png', 'image/jpeg', 'image/webp'],
    maxBytes: 5 * 1024 * 1024,
    label: 'PNG, JPG, WEBP (tối đa 5 MB)',
  },
};

const DANGEROUS_EXTENSIONS = ['.exe', '.bat', '.cmd', '.sh', '.js', '.msi', '.php', '.ps1'];

export function validateFileUpload(
  fileName: string,
  mimeType: string,
  sizeBytes: number,
  category: UploadCategory,
): { valid: true } | { valid: false; reason: string } {
  const lower = fileName.trim().toLowerCase();
  if (!lower) {
    return { valid: false, reason: 'Tên tệp không hợp lệ.' };
  }

  // Chống phần mở rộng kép nguy hiểm (vd: cv.pdf.exe)
  const parts = lower.split('.');
  if (parts.length > 2) {
    const anyDangerous = parts.slice(1).some((ext) => DANGEROUS_EXTENSIONS.includes(`.${ext}`));
    if (anyDangerous) {
      return { valid: false, reason: 'Từ chối tệp có phần mở rộng kép hoặc thực thi không an toàn.' };
    }
  }

  const rule = UPLOAD_RULES[category];
  const ext = parts.length > 1 ? `.${parts[parts.length - 1]}` : '';
  if (!rule.extensions.includes(ext)) {
    return { valid: false, reason: `Định dạng tệp không hợp lệ. Chấp nhận: ${rule.label}.` };
  }

  if (mimeType && mimeType !== 'application/octet-stream' && !rule.mimes.includes(mimeType)) {
    return { valid: false, reason: `Loại MIME "${mimeType}" không khớp định dạng cho phép.` };
  }

  if (sizeBytes <= 0 || sizeBytes > rule.maxBytes) {
    return {
      valid: false,
      reason: `Dung lượng tệp vượt quá giới hạn (${Math.round(rule.maxBytes / (1024 * 1024))} MB).`,
    };
  }

  return { valid: true };
}

export interface PasswordStrengthResult {
  score: number; // 0..4
  label: 'Rất yếu' | 'Yếu' | 'Trung bình' | 'Mạnh' | 'Rất mạnh';
  checks: {
    minLength: boolean;
    hasUpper: boolean;
    hasLower: boolean;
    hasNumber: boolean;
    hasSpecial: boolean;
    notCommon: boolean;
  };
}

const COMMON_WEAK_PASSWORDS = new Set([
  '123456789012',
  'password1234',
  'qwertyuiop12',
  'sinhvien2026',
  'admin1234567',
]);

export function evaluatePasswordStrength(password: string): PasswordStrengthResult {
  const checks = {
    minLength: password.length >= 12,
    hasUpper: /[A-Z]/.test(password),
    hasLower: /[a-z]/.test(password),
    hasNumber: /[0-9]/.test(password),
    hasSpecial: /[^A-Za-z0-9]/.test(password),
    notCommon: !COMMON_WEAK_PASSWORDS.has(password.toLowerCase()),
  };

  if (!password) {
    return { score: 0, label: 'Rất yếu', checks };
  }

  let score = 0;
  if (checks.minLength) score += 1;
  if (checks.hasUpper && checks.hasLower) score += 1;
  if (checks.hasNumber) score += 1;
  if (checks.hasSpecial) score += 1;
  if (!checks.notCommon || password.length < 8) score = Math.min(score, 1);

  const labels: PasswordStrengthResult['label'][] = [
    'Rất yếu',
    'Yếu',
    'Trung bình',
    'Mạnh',
    'Rất mạnh',
  ];

  return {
    score,
    label: labels[score],
    checks,
  };
}

export type GpaTierLabel = 'Xuất sắc' | 'Giỏi' | 'Khá' | 'Trung bình' | 'Yếu' | 'Chưa cập nhật';

export function classifyGpaTier(gpa: number | null | undefined): GpaTierLabel {
  if (gpa === null || gpa === undefined || !Number.isFinite(gpa)) {
    return 'Chưa cập nhật';
  }
  if (gpa >= 3.6) return 'Xuất sắc';
  if (gpa >= 3.2) return 'Giỏi';
  if (gpa >= 2.5) return 'Khá';
  if (gpa >= 2.0) return 'Trung bình';
  return 'Yếu';
}

export function formatGpa(gpa: number | null | undefined): string {
  if (gpa === null || gpa === undefined || !Number.isFinite(gpa)) {
    return '—';
  }
  return gpa.toFixed(2);
}
