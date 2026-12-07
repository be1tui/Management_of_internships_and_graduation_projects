import test from 'node:test';
import assert from 'node:assert/strict';
import type { FacultyEnrollmentRow } from '../../features/theses/api';
import type { StaffProfile } from '../../types';
import {
  DEFAULT_MAX_SUPERVISIONS,
  buildAdvisorTierStats,
  computeAdvisorCapacitySummary,
  filterAdvisorsByLoad,
  filterFacultyEnrollments,
  resolveAdvisorMaxCap,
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
