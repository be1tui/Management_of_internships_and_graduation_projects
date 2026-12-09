import test from 'node:test';
import assert from 'node:assert/strict';
import type { FacultyEnrollmentRow } from '../../features/theses/api';
import type { StaffProfile } from '../../types';
import {
  DEFAULT_MAX_SUPERVISIONS,
  MIN_CHANGE_REASON_LENGTH,
  buildBulkReassignWarning,
  buildAdvisorTierStats,
  computeAdvisorCapacitySummary,
  countReassignedInBulk,
  filterAdvisorsByLoad,
  filterFacultyEnrollments,
  formatHistoryActionLabel,
  formatHistorySourceLabel,
  getSelectableEnrollmentIds,
  isProposalLockedForUnassign,
  isValidChangeReason,
  requiresChangeReasonForSingle,
  resolveAdvisorMaxCap,
  resolveInitialAutoOfferingId,
  summarizeRollbackEligibility,
} from './advisor-view-utils.ts';

function makeAdvisor(overrides: Partial<StaffProfile>): StaffProfile {
  return {
    user_id: 'adv-1',
    staff_code: 'GV01',
    faculty_id: 'fac-1',
    faculty_name: 'CNTT',
    full_name: 'Nguyễn Văn A',
    title: 'TS.',
    max_supervisions: null,
    current_supervisions: 0,
    offering_supervisions: 0,
    expertise: 'AI',
    phone: null,
    ...overrides,
  };
}

function makeEnrollment(overrides: Partial<FacultyEnrollmentRow>): FacultyEnrollmentRow {
  return {
    enrollment_id: 'enr-1',
    offering_id: 'off-1',
    faculty_id: 'fac-1',
    student_id: 'stu-1',
    offering_name: 'ĐATN HK1',
    student_name: 'Sinh viên 1',
    student_code: 'SV01',
    gpa: 3.5,
    gpa_tier: 'GOOD',
    assigned_advisor_id: null,
    ...overrides,
  };
}

test('resolveAdvisorMaxCap falls back to 15 when null/undefined and preserves explicit values', () => {
  assert.equal(DEFAULT_MAX_SUPERVISIONS, 15);
  assert.equal(resolveAdvisorMaxCap(null), 15);
  assert.equal(resolveAdvisorMaxCap(undefined), 15);
  assert.equal(resolveAdvisorMaxCap(0), 0);
  assert.equal(resolveAdvisorMaxCap(8), 8);
  assert.equal(resolveAdvisorMaxCap(20), 20);
});

test('computeAdvisorCapacitySummary aggregates slots and defaults null max_supervisions to 15', () => {
  const advisors: StaffProfile[] = [
    makeAdvisor({ user_id: 'a1', max_supervisions: null, current_supervisions: 5 }), // cap 15, rem 10
    makeAdvisor({ user_id: 'a2', max_supervisions: 10, current_supervisions: 10 }), // cap 10, rem 0, full
    makeAdvisor({ user_id: 'a3', max_supervisions: 8, current_supervisions: 9 }), // cap 8, rem 0 (clamped), full
  ];

  const summary = computeAdvisorCapacitySummary(advisors);
  assert.deepEqual(summary, {
    advisorCount: 3,
    usedSlots: 24,
    totalCapacity: 33,
    remainingSlots: 10,
    fullCount: 2,
  });
});

test('filterAdvisorsByLoad filters AVAILABLE, NEAR_FULL, FULL, EMPTY, and ALL accurately', () => {
  const advisors: StaffProfile[] = [
    makeAdvisor({ user_id: 'empty', max_supervisions: null, current_supervisions: 0 }), // 0/15
    makeAdvisor({ user_id: 'low', max_supervisions: 10, current_supervisions: 5 }), // 5/10 = 50%
    makeAdvisor({ user_id: 'near', max_supervisions: 10, current_supervisions: 9 }), // 9/10 = 90%
    makeAdvisor({ user_id: 'full', max_supervisions: null, current_supervisions: 15 }), // 15/15
  ];

  assert.deepEqual(
    filterAdvisorsByLoad(advisors, 'ALL').map((a) => a.user_id),
    ['empty', 'low', 'near', 'full'],
  );
  assert.deepEqual(
    filterAdvisorsByLoad(advisors, 'AVAILABLE').map((a) => a.user_id),
    ['empty', 'low', 'near'],
  );
  assert.deepEqual(
    filterAdvisorsByLoad(advisors, 'NEAR_FULL').map((a) => a.user_id),
    ['near'],
  );
  assert.deepEqual(
    filterAdvisorsByLoad(advisors, 'FULL').map((a) => a.user_id),
    ['full'],
  );
  assert.deepEqual(
    filterAdvisorsByLoad(advisors, 'EMPTY').map((a) => a.user_id),
    ['empty'],
  );
});

test('filterFacultyEnrollments supports statusFilter, tierFilter, and advisorFilter together', () => {
  const rows: FacultyEnrollmentRow[] = [
    makeEnrollment({ enrollment_id: 'e1', assigned_advisor_id: null, gpa_tier: 'EXCELLENT' }),
    makeEnrollment({ enrollment_id: 'e2', assigned_advisor_id: 'adv-1', gpa_tier: 'EXCELLENT' }),
    makeEnrollment({ enrollment_id: 'e3', assigned_advisor_id: 'adv-1', gpa_tier: 'FAIR' }),
    makeEnrollment({ enrollment_id: 'e4', assigned_advisor_id: 'adv-2', gpa_tier: undefined }),
  ];

  assert.deepEqual(
    filterFacultyEnrollments(rows, {
      statusFilter: 'UNASSIGNED_ADVISOR',
      tierFilter: 'ALL',
      advisorFilter: 'ALL',
    }).map((r) => r.enrollment_id),
    ['e1'],
  );

  assert.deepEqual(
    filterFacultyEnrollments(rows, {
      statusFilter: 'ASSIGNED',
      tierFilter: 'EXCELLENT',
      advisorFilter: 'ALL',
    }).map((r) => r.enrollment_id),
    ['e2'],
  );

  assert.deepEqual(
    filterFacultyEnrollments(rows, {
      statusFilter: 'ALL',
      tierFilter: 'ALL',
      advisorFilter: 'adv-1',
    }).map((r) => r.enrollment_id),
    ['e2', 'e3'],
  );

  assert.deepEqual(
    filterFacultyEnrollments(rows, {
      statusFilter: 'ALL',
      tierFilter: 'UNKNOWN',
      advisorFilter: 'adv-2',
    }).map((r) => r.enrollment_id),
    ['e4'],
  );
});

test('buildAdvisorTierStats aggregates academic tiers per advisor', () => {
  const rows: FacultyEnrollmentRow[] = [
    makeEnrollment({ enrollment_id: 'e1', assigned_advisor_id: 'adv-1', gpa_tier: 'EXCELLENT' }),
    makeEnrollment({ enrollment_id: 'e2', assigned_advisor_id: 'adv-1', gpa_tier: 'GOOD' }),
    makeEnrollment({ enrollment_id: 'e3', assigned_advisor_id: 'adv-1', gpa_tier: 'FAIR' }),
    makeEnrollment({ enrollment_id: 'e4', assigned_advisor_id: 'adv-1', gpa_tier: undefined }),
    makeEnrollment({ enrollment_id: 'e5', assigned_advisor_id: null, gpa_tier: 'EXCELLENT' }),
  ];

  const stats = buildAdvisorTierStats(rows);
  assert.deepEqual(stats.get('adv-1'), {
    EXCELLENT: 1,
    GOOD: 1,
    FAIR: 1,
    AVERAGE: 0,
    WEAK: 0,
    UNKNOWN: 1,
  });
  assert.equal(stats.size, 1);
});

test('isValidChangeReason enforces trimmed minimum length of 5 characters', () => {
  assert.equal(MIN_CHANGE_REASON_LENGTH, 5);
  assert.equal(isValidChangeReason(null), false);
  assert.equal(isValidChangeReason('   '), false);
  assert.equal(isValidChangeReason('  abc '), false);
  assert.equal(isValidChangeReason('abcde'), true);
  assert.equal(isValidChangeReason('GVHD bận công tác'), true);
});

test('requiresChangeReasonForSingle distinguishes first-time assign vs reassign/unassign', () => {
  assert.equal(requiresChangeReasonForSingle(null, 'adv-1', false), false);
  assert.equal(requiresChangeReasonForSingle(undefined, 'adv-1', false), false);
  assert.equal(requiresChangeReasonForSingle('adv-1', 'adv-1', false), false);
  assert.equal(requiresChangeReasonForSingle('adv-1', 'adv-2', false), true);
  assert.equal(requiresChangeReasonForSingle('adv-1', null, true), true);
});

test('countReassignedInBulk counts only selected students changing from another advisor', () => {
  const rows: FacultyEnrollmentRow[] = [
    makeEnrollment({ enrollment_id: 'e1', assigned_advisor_id: null }),
    makeEnrollment({ enrollment_id: 'e2', assigned_advisor_id: 'adv-1' }),
    makeEnrollment({ enrollment_id: 'e3', assigned_advisor_id: 'adv-2' }),
    makeEnrollment({ enrollment_id: 'e4', assigned_advisor_id: 'adv-1' }),
  ];

  assert.equal(countReassignedInBulk(rows, ['e1', 'e2', 'e3'], 'adv-2'), 1);
  assert.equal(countReassignedInBulk(rows, ['e1', 'e3'], 'adv-2'), 0);
  assert.equal(countReassignedInBulk(rows, ['e2', 'e4'], 'adv-2'), 2);
});

test('history formatters translate actions and sources to readable Vietnamese', () => {
  assert.equal(formatHistoryActionLabel('ENROLLMENT_ADVISOR_ASSIGNED'), 'Phân công mới');
  assert.equal(formatHistoryActionLabel('ENROLLMENT_ADVISOR_REASSIGNED'), 'Đổi GVHD');
  assert.equal(formatHistoryActionLabel('ENROLLMENT_ADVISOR_UNASSIGNED'), 'Gỡ GVHD');

  assert.equal(formatHistorySourceLabel('AUTO_ASSIGN'), 'Tự động');
  assert.equal(formatHistorySourceLabel('EXCEL'), 'Excel');
  assert.equal(formatHistorySourceLabel('BULK'), 'Hàng loạt');
  assert.equal(formatHistorySourceLabel('MANUAL'), 'Thủ công');
  assert.equal(formatHistorySourceLabel('ROLLBACK'), 'Hoàn tác đợt');
});

test('resolveInitialAutoOfferingId keeps selected offering 2 when outer filter is ALL', () => {
  const offerings = [{ id: 'off-1' }, { id: 'off-2' }];
  // Khi mới mở drawer với filter ALL và chưa chọn đợt -> lấy offering[0]
  assert.equal(resolveInitialAutoOfferingId('', 'ALL', offerings), 'off-1');
  // Khi người dùng đã chọn off-2 trong Drawer trong lúc filter ngoài trang là ALL -> giữ nguyên off-2
  assert.equal(resolveInitialAutoOfferingId('off-2', 'ALL', offerings), 'off-2');
  // Khi bộ lọc ngoài trang chọn cụ thể off-1 -> ưu tiên theo bộ lọc ngoài trang
  assert.equal(resolveInitialAutoOfferingId('off-2', 'off-1', offerings), 'off-1');
  // Khi ID hiện tại không còn tồn tại -> quay về off-1
  assert.equal(resolveInitialAutoOfferingId('off-stale', 'ALL', offerings), 'off-1');
});

test('getSelectableEnrollmentIds skips defense READY students and isProposalLockedForUnassign blocks SUBMITTED/ADVISOR_APPROVED', () => {
  const rows: FacultyEnrollmentRow[] = [
    makeEnrollment({ enrollment_id: 'e1', defense_eligibility: 'PENDING', proposal_status: 'DRAFT' }),
    makeEnrollment({ enrollment_id: 'e2', defense_eligibility: 'READY', proposal_status: 'APPROVED' }),
    makeEnrollment({ enrollment_id: 'e3', defense_eligibility: 'NOT_READY', proposal_status: 'SUBMITTED' }),
    makeEnrollment({ enrollment_id: 'e4', defense_eligibility: null, proposal_status: 'ADVISOR_APPROVED' }),
    makeEnrollment({ enrollment_id: 'e5', defense_eligibility: null, proposal_status: 'CHANGES_REQUESTED' }),
  ];

  assert.deepEqual(getSelectableEnrollmentIds(rows), ['e1', 'e3', 'e4', 'e5']);
  assert.equal(isProposalLockedForUnassign(rows[0]), false);
  assert.equal(isProposalLockedForUnassign(rows[2]), true);
  assert.equal(isProposalLockedForUnassign(rows[3]), true);
  assert.equal(isProposalLockedForUnassign(rows[4]), false);
});

test('buildBulkReassignWarning warns when bulk selection includes active thesis or ADVISOR_APPROVED proposal', () => {
  const rows: FacultyEnrollmentRow[] = [
    makeEnrollment({ enrollment_id: 'e1', assigned_advisor_id: 'adv-1', assignment_id: 'ta-1' }),
    makeEnrollment({ enrollment_id: 'e2', assigned_advisor_id: 'adv-1', proposal_status: 'ADVISOR_APPROVED' }),
    makeEnrollment({ enrollment_id: 'e3', assigned_advisor_id: 'adv-2', assignment_id: 'ta-2' }),
    makeEnrollment({ enrollment_id: 'e4', assigned_advisor_id: null }),
  ];

  const msg = buildBulkReassignWarning(rows, ['e1', 'e2', 'e3', 'e4'], 'adv-2');
  assert.ok(msg);
  assert.match(msg!, /1 SV đã có đề tài ĐATN chính thức/);
  assert.match(msg!, /1 SV có đề xuất GVHD đã duyệt/);

  assert.equal(buildBulkReassignWarning(rows, ['e3', 'e4'], 'adv-2'), undefined);
});

test('summarizeRollbackEligibility counts eligible vs locked students in offering', () => {
  const rows: FacultyEnrollmentRow[] = [
    makeEnrollment({ enrollment_id: 'e1', offering_id: 'off-1', assigned_advisor_id: 'adv-1' }),
    makeEnrollment({
      enrollment_id: 'e2',
      offering_id: 'off-1',
      assigned_advisor_id: 'adv-1',
      proposal_status: 'DRAFT',
    }),
    makeEnrollment({
      enrollment_id: 'e3',
      offering_id: 'off-1',
      assigned_advisor_id: 'adv-2',
      proposal_status: 'SUBMITTED',
    }),
    makeEnrollment({
      enrollment_id: 'e4',
      offering_id: 'off-1',
      assigned_advisor_id: 'adv-2',
      assignment_id: 'ta-1',
    }),
    makeEnrollment({ enrollment_id: 'e5', offering_id: 'off-1', assigned_advisor_id: null }),
    makeEnrollment({ enrollment_id: 'e6', offering_id: 'off-2', assigned_advisor_id: 'adv-1' }),
  ];

  const sum1 = summarizeRollbackEligibility(rows, 'off-1');
  assert.equal(sum1.assignedCount, 4);
  assert.equal(sum1.eligibleCount, 2);
  assert.equal(sum1.lockedActiveThesisCount, 1);
  assert.equal(sum1.lockedProposalCount, 1);
  assert.equal(sum1.lockedCount, 2);

  const sum2 = summarizeRollbackEligibility(rows, 'off-2');
  assert.equal(sum2.assignedCount, 1);
  assert.equal(sum2.eligibleCount, 1);
  assert.equal(sum2.lockedCount, 0);

  const sumSelected = summarizeRollbackEligibility(rows, 'off-1', ['e1', 'e3', 'e5']);
  assert.equal(sumSelected.assignedCount, 2);
  assert.equal(sumSelected.eligibleCount, 1);
  assert.equal(sumSelected.lockedProposalCount, 1);
  assert.equal(sumSelected.lockedCount, 1);
});
