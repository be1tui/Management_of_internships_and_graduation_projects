import test from 'node:test';
import assert from 'node:assert/strict';
import {
  canTransitionGradeStatus,
  classifyGpaTier,
  computeFinalGrades,
  computeRubricScore,
  evaluatePasswordStrength,
  findDefenseScheduleConflicts,
  formatGpa,
  roundHalfUp,
  validateFileUpload,
} from './business-rules';
import { scoreToVietnameseWords } from './vietnamese-number';

const defaultPolicy = {
  weight_tt: 0.4,
  weight_datn: 0.6,
  advisor_weight: 0.4,
  council_weight: 0.6,
  policy_json: {
    min_pass_tt: 5.0,
    min_pass_datn: 5.0,
    min_pass_council: 5.0,
    min_pass_final: 5.0,
    digits: 1,
  },
};

test('TC-23: computeFinalGrades calculates TT=8, GVHD=9, HD=7.5 -> DATN=8.10, FINAL=8.06 -> 8.1', () => {
  const res = computeFinalGrades({
    tt_score: 8.0,
    advisor_score: 9.0,
    council_score: 7.5,
    policy: defaultPolicy,
  });

  assert.equal(res.grade_status, 'CALCULATED');
  assert.equal(res.datn_score, 8.1);
  assert.equal(res.final_score, 8.06);
  assert.equal(res.final_display_score, 8.1);
  assert.equal(res.passed, true);
});

test('TC-82: roundHalfUp handles 8.05 -> 8.1 accurately without float drift', () => {
  assert.equal(roundHalfUp(8.05, 1), 8.1);
  assert.equal(roundHalfUp(7.78, 1), 7.8);
  assert.equal(roundHalfUp(4.94, 1), 4.9);
  assert.equal(roundHalfUp(4.95, 1), 5.0);
});

test('BR-19 / TC-22: Missing source score returns INCOMPLETE and never coerces NULL to 0', () => {
  const res = computeFinalGrades({
    tt_score: 8.5,
    advisor_score: 9.0,
    council_score: null,
    policy: defaultPolicy,
  });

  assert.equal(res.grade_status, 'INCOMPLETE');
  assert.equal(res.final_score, null);
  assert.equal(res.final_display_score, null);
  assert.equal(res.passed, null);
});

test('Rubric calculation computes weighted sum accurately', () => {
  const score = computeRubricScore([
    { criterion_code: 'PROGRESS', label: 'Tiến độ', weight: 0.25, raw_score: 9 },
    { criterion_code: 'PRODUCT', label: 'Sản phẩm', weight: 0.45, raw_score: 8 },
    { criterion_code: 'REPORT', label: 'Báo cáo', weight: 0.2, raw_score: 8.5 },
    { criterion_code: 'ATTITUDE', label: 'Thái độ', weight: 0.1, raw_score: 9 },
  ]);
  // 2.25 + 3.6 + 1.7 + 0.9 = 8.45
  assert.equal(score, 8.45);
});

const fourComponentPolicy = {
  weight_tt: 0.3,
  weight_datn: 0.7,
  weight_advisor: 0.2,
  weight_reviewer: 0.1,
  weight_council: 0.4,
  advisor_weight: 0.2857,
  council_weight: 0.7143,
  policy_json: {
    formula_mode: 'FOUR_COMPONENT' as const,
    min_pass_tt: 5.0,
    min_pass_datn: 5.0,
    min_pass_council: 5.0,
    min_pass_final: 5.0,
    digits: 1,
  },
};

test('Vinh FOUR_COMPONENT (30/20/10/40): computes A1, A2, final, letter_grade, gpa_4 accurately', () => {
  const res = computeFinalGrades({
    tt_score: 8.5,
    advisor_score: 9.0,
    reviewer_score: 8.0,
    council_score: 8.5,
    policy: fourComponentPolicy,
  });

  // A1 = 0.6*8.5 + 0.4*9.0 = 5.1 + 3.6 = 8.7
  // A2 = 0.2*8.0 + 0.8*8.5 = 1.6 + 6.8 = 8.4
  // final = 0.3*8.5 + 0.2*9.0 + 0.1*8.0 + 0.4*8.5 = 2.55 + 1.80 + 0.80 + 3.40 = 8.55 -> 8.6 (A, 4.0)
  assert.equal(res.grade_status, 'CALCULATED');
  assert.equal(res.a1_score, 8.7);
  assert.equal(res.a2_score, 8.4);
  assert.equal(res.final_score, 8.55);
  assert.equal(res.final_display_score, 8.6);
  assert.equal(res.letter_grade, 'A');
  assert.equal(res.gpa_4, 4.0);
  assert.equal(res.passed, true);
});

test('Vinh FOUR_COMPONENT: missing reviewer_score returns INCOMPLETE unless reviewer_required=false', () => {
  const missing = computeFinalGrades({
    tt_score: 8.0,
    advisor_score: 8.0,
    reviewer_score: null,
    council_score: 8.0,
    policy: fourComponentPolicy,
    reviewer_required: true,
  });
  assert.equal(missing.grade_status, 'INCOMPLETE');
  assert.equal(missing.final_display_score, null);

  const noReviewer = computeFinalGrades({
    tt_score: 8.0,
    advisor_score: 9.0,
    reviewer_score: null,
    council_score: 7.5,
    policy: fourComponentPolicy,
    reviewer_required: false,
  });
  // Renormalized weights over 0.9: 0.3/0.9 * 8 + 0.2/0.9 * 9 + 0.4/0.9 * 7.5 = (2.4 + 1.8 + 3.0) / 0.9 = 7.2 / 0.9 = 8.0
  assert.equal(noReviewer.grade_status, 'CALCULATED');
  assert.equal(noReviewer.final_display_score, 8.0);
  assert.equal(noReviewer.letter_grade, 'B+');
  assert.equal(noReviewer.gpa_4, 3.5);
  assert.equal(noReviewer.passed, true);
});

test('Vinh FOUR_COMPONENT: fails when component below threshold even if weighted average >= 5.0', () => {
  const failedTt = computeFinalGrades({
    tt_score: 4.5,
    advisor_score: 9.0,
    reviewer_score: 8.5,
    council_score: 9.0,
    policy: fourComponentPolicy,
  });
  assert.equal(failedTt.grade_status, 'CALCULATED');
  assert.equal(failedTt.passed, false);
});

test('Rubric calculation supports direct points mode (max_score + score)', () => {
  const score = computeRubricScore([
    { criterion_code: 'CLO3.2', label: 'Nội dung báo cáo', weight: 0.2, raw_score: 1.8, max_score: 2, score: 1.8 },
    { criterion_code: 'CLO3.3', label: 'Trình bày', weight: 0.2, raw_score: 1.6, max_score: 2, score: 1.6 },
    { criterion_code: 'CLO4.6', label: 'Trả lời', weight: 0.2, raw_score: 2.0, max_score: 2, score: 2.5 }, // clamped to max_score=2
  ]);
  assert.equal(score, 5.4);
});

test('TC-78 / D01: Grade state machine enforces APPROVED -> LOCKED -> PUBLISHED', () => {
  assert.equal(canTransitionGradeStatus('CALCULATED', 'APPROVED'), true);
  assert.equal(canTransitionGradeStatus('APPROVED', 'PUBLISHED'), false);
  assert.equal(canTransitionGradeStatus('APPROVED', 'LOCKED'), true);
  assert.equal(canTransitionGradeStatus('LOCKED', 'PUBLISHED'), true);
  assert.equal(canTransitionGradeStatus('PUBLISHED', 'LOCKED'), false);
});

test('TC-72 / TC-73 / TC-74: Defense schedule half-open interval conflict checks', () => {
  const existing = [
    {
      id: 'sch-1',
      panel_id: 'panel-1',
      panel_name: 'HĐ 1',
      assignment_id: 'assign-1',
      student_id: 'stu-1',
      student_code: 'SV20260001',
      student_name: 'Nguyễn Văn An',
      topic_title: 'Đề tài A',
      advisor_id: 'adv-1',
      advisor_name: 'TS. Trần Minh',
      reviewer_id: 'rev-1',
      reviewer_name: 'TS. Lê Hòa',
      start_at: '2026-12-20T08:00:00+07:00',
      end_at: '2026-12-20T09:00:00+07:00',
      room: 'P301',
      timezone: 'Asia/Ho_Chi_Minh',
      attempt_no: 1,
      status: 'SCHEDULED' as const,
      status_reason: null,
      scores: [],
      minutes: null,
      panel_staff_ids: ['staff-1', 'staff-2', 'staff-3'],
    },
  ];

  // Back-to-back 09:00 - 10:00 is allowed (TC-73)
  const backToBack = findDefenseScheduleConflicts(
    {
      panel_id: 'panel-1',
      assignment_id: 'assign-2',
      student_id: 'stu-2',
      advisor_id: 'adv-2',
      reviewer_id: 'rev-2',
      room: 'P301',
      start_at: '2026-12-20T09:00:00+07:00',
      end_at: '2026-12-20T10:00:00+07:00',
      panel_staff_ids: ['staff-1', 'staff-2', 'staff-3'],
    },
    existing,
  );
  assert.equal(backToBack.length, 0);

  // Overlapping room and panel member in different room (TC-72, TC-74)
  const overlapMember = findDefenseScheduleConflicts(
    {
      panel_id: 'panel-2',
      assignment_id: 'assign-2',
      student_id: 'stu-2',
      advisor_id: 'adv-2',
      reviewer_id: 'rev-2',
      room: 'P302',
      start_at: '2026-12-20T08:30:00+07:00',
      end_at: '2026-12-20T09:30:00+07:00',
      panel_staff_ids: ['staff-2', 'staff-4', 'staff-5'],
    },
    existing,
  );
  assert.equal(overlapMember.some((c) => c.type === 'PANEL_MEMBER'), true);
});

test('TC-28: File upload validation blocks double extension .pdf.exe and invalid MIME', () => {
  const badExe = validateFileUpload('cv.pdf.exe', 'application/x-msdownload', 1024, 'CV');
  assert.equal(badExe.valid, false);

  const okPdf = validateFileUpload('CV_NguyenVanAn.pdf', 'application/pdf', 250000, 'CV');
  assert.equal(okPdf.valid, true);
});

test('Password strength requires >= 12 characters', () => {
  const short = evaluatePasswordStrength('Abc123!@#');
  assert.equal(short.checks.minLength, false);

  const strong = evaluatePasswordStrength('DaiHocBachKhoa@2026');
  assert.equal(strong.checks.minLength, true);
  assert.equal(strong.score >= 3, true);
});

test('scoreToVietnameseWords converts scores 0..10 accurately to Vietnamese text', () => {
  assert.equal(scoreToVietnameseWords(0), 'Không');
  assert.equal(scoreToVietnameseWords(8), 'Tám');
  assert.equal(scoreToVietnameseWords(8.5), 'Tám phẩy năm');
  assert.equal(scoreToVietnameseWords(8.25), 'Tám phẩy hai lăm');
  assert.equal(scoreToVietnameseWords(10), 'Mười');
  assert.equal(scoreToVietnameseWords(null), 'Chưa có điểm');
});

test('GPA formatting and academic tier classification on scale 4.0', () => {
  assert.equal(formatGpa(null), '—');
  assert.equal(formatGpa(3.5), '3.50');
  assert.equal(classifyGpaTier(null), 'Chưa cập nhật');
  assert.equal(classifyGpaTier(3.75), 'Xuất sắc');
  assert.equal(classifyGpaTier(3.2), 'Giỏi');
  assert.equal(classifyGpaTier(2.85), 'Khá');
  assert.equal(classifyGpaTier(2.1), 'Trung bình');
  assert.equal(classifyGpaTier(1.85), 'Yếu');
});
