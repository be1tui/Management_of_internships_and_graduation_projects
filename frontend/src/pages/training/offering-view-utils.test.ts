import test from 'node:test';
import assert from 'node:assert/strict';
import type { AcademicTerm, CourseEnrollment, CourseOffering } from '../../types';
import {
  ALL_ACADEMIC_YEARS,
  ALL_FACULTIES,
  ALL_OFFERING_STATUSES,
  ALL_OFFERINGS_IN_VIEW,
  countOfferingsByYear,
  extractAcademicYears,
  filterEnrollmentsForView,
  filterOfferings,
  resolveCreatedOfferingYear,
  resolveDefaultAcademicYear,
  resolveSelectedOfferingId,
  sortTermsForAcademicYear,
} from './offering-view-utils.ts';

function makeTerm(overrides: Partial<AcademicTerm>): AcademicTerm {
  return {
    id: 'term-1',
    academic_year: '2025-2026',
    semester: 1,
    start_date: '2025-09-01',
    end_date: '2026-01-15',
    ...overrides,
  };
}

function makeOffering(overrides: Partial<CourseOffering>): CourseOffering {
  return {
    id: 'off-1',
    term_id: 'term-1',
    academic_year: '2025-2026',
    semester: 1,
    faculty_id: 'fac-1',
    faculty_name: 'Công nghệ thông tin',
    name: 'Đợt HK1',
    start_at: '2025-09-01T00:00:00Z',
    end_at: '2026-01-15T00:00:00Z',
    enrollment_deadline: '2025-09-20T00:00:00Z',
    internship_submission_deadline: null,
    thesis_submission_deadline: null,
    reviewer_required: true,
    offer_reservation_hours: 72,
    status: 'ACTIVE',
    ...overrides,
  };
}

function makeEnrollment(overrides: Partial<CourseEnrollment>): CourseEnrollment {
  return {
    id: 'enr-1',
    offering_id: 'off-1',
    offering_name: 'Đợt HK1',
    student_id: 'stu-1',
    student_code: 'SV001',
    student_name: 'Nguyễn Văn A',
    class_code: 'D21CQCN01',
    attempt_no: 1,
    status: 'ACTIVE',
    eligibility_status: 'APPROVED',
    enrolled_at: '2025-09-05T00:00:00Z',
    ...overrides,
  };
}

test('extractAcademicYears deduplicates across terms and offerings, sorts newest first, and ignores blanks', () => {
  const terms: AcademicTerm[] = [
    makeTerm({ id: 't1', academic_year: '2024-2025', start_date: '2024-09-01' }),
    makeTerm({ id: 't2', academic_year: '2025-2026', start_date: '2025-09-01' }),
    makeTerm({ id: 't3', academic_year: '2026-2027', start_date: '2026-09-01' }),
    makeTerm({ id: 't4', academic_year: '   ', start_date: '2027-09-01' }),
  ];
  const offerings: CourseOffering[] = [
    makeOffering({ id: 'o1', academic_year: '2025-2026', start_at: '2025-09-10T00:00:00Z' }),
    makeOffering({ id: 'o2', academic_year: '2023-2024', start_at: '2023-09-10T00:00:00Z' }),
    makeOffering({ id: 'o3', academic_year: '', start_at: '2028-09-10T00:00:00Z' }),
  ];

  assert.deepEqual(extractAcademicYears(offerings, terms), [
    '2026-2027',
    '2025-2026',
    '2024-2025',
    '2023-2024',
  ]);
});

test('resolveDefaultAcademicYear prioritizes latest ACTIVE/OPEN, then DRAFT, then newest year, then ALL', () => {
  const terms: AcademicTerm[] = [
    makeTerm({ id: 't1', academic_year: '2024-2025', start_date: '2024-09-01' }),
    makeTerm({ id: 't2', academic_year: '2025-2026', start_date: '2025-09-01' }),
    makeTerm({ id: 't3', academic_year: '2026-2027', start_date: '2026-09-01' }),
  ];

  // Priority 1: ACTIVE/OPEN wins over newer ARCHIVED/DRAFT
  const withRunning: CourseOffering[] = [
    makeOffering({ id: 'o1', academic_year: '2026-2027', status: 'DRAFT', start_at: '2026-09-01T00:00:00Z' }),
    makeOffering({ id: 'o2', academic_year: '2025-2026', status: 'ACTIVE', start_at: '2025-09-01T00:00:00Z' }),
    makeOffering({ id: 'o3', academic_year: '2024-2025', status: 'OPEN', start_at: '2024-09-01T00:00:00Z' }),
  ];
  assert.equal(resolveDefaultAcademicYear(withRunning, terms), '2025-2026');

  // Priority 2: DRAFT when no ACTIVE/OPEN exists
  const withDraftOnly: CourseOffering[] = [
    makeOffering({ id: 'o1', academic_year: '2026-2027', status: 'CLOSED', start_at: '2026-09-01T00:00:00Z' }),
    makeOffering({ id: 'o2', academic_year: '2025-2026', status: 'DRAFT', start_at: '2025-09-01T00:00:00Z' }),
  ];
  assert.equal(resolveDefaultAcademicYear(withDraftOnly, terms), '2025-2026');

  // Priority 3: newest term year when offerings is empty
  assert.equal(resolveDefaultAcademicYear([], terms), '2026-2027');

  // Fallback: ALL when both offerings and terms are empty
  assert.equal(resolveDefaultAcademicYear([], []), ALL_ACADEMIC_YEARS);
});

test('countOfferingsByYear aggregates offering counts accurately per academic year', () => {
  const offerings: CourseOffering[] = [
    makeOffering({ id: 'o1', academic_year: '2025-2026' }),
    makeOffering({ id: 'o2', academic_year: '2025-2026' }),
    makeOffering({ id: 'o3', academic_year: '2026-2027' }),
    makeOffering({ id: 'o4', academic_year: '  ' }),
  ];

  assert.deepEqual(countOfferingsByYear(offerings), {
    '2025-2026': 2,
    '2026-2027': 1,
  });
});

test('filterOfferings supports academicYear, facultyId, and status individually and combined', () => {
  const offerings: CourseOffering[] = [
    makeOffering({ id: 'o1', academic_year: '2025-2026', faculty_id: 'fac-1', status: 'ACTIVE' }),
    makeOffering({ id: 'o2', academic_year: '2025-2026', faculty_id: 'fac-2', status: 'DRAFT' }),
    makeOffering({ id: 'o3', academic_year: '2026-2027', faculty_id: 'fac-1', status: 'OPEN' }),
  ];

  assert.deepEqual(
    filterOfferings(offerings, {
      academicYear: ALL_ACADEMIC_YEARS,
      facultyId: ALL_FACULTIES,
      status: ALL_OFFERING_STATUSES,
    }).map((o) => o.id),
    ['o1', 'o2', 'o3'],
  );

  assert.deepEqual(
    filterOfferings(offerings, {
      academicYear: '2025-2026',
      facultyId: ALL_FACULTIES,
      status: ALL_OFFERING_STATUSES,
    }).map((o) => o.id),
    ['o1', 'o2'],
  );

  assert.deepEqual(
    filterOfferings(offerings, {
      academicYear: ALL_ACADEMIC_YEARS,
      facultyId: 'fac-1',
      status: 'OPEN',
    }).map((o) => o.id),
    ['o3'],
  );

  assert.deepEqual(
    filterOfferings(offerings, {
      academicYear: '2025-2026',
      facultyId: 'fac-2',
      status: 'DRAFT',
    }).map((o) => o.id),
    ['o2'],
  );
});

test('sortTermsForAcademicYear puts preferred year terms first without dropping other terms', () => {
  const terms: AcademicTerm[] = [
    makeTerm({ id: 't1', academic_year: '2026-2027', semester: 1 }),
    makeTerm({ id: 't2', academic_year: '2025-2026', semester: 2 }),
    makeTerm({ id: 't3', academic_year: '2025-2026', semester: 1 }),
    makeTerm({ id: 't4', academic_year: '2024-2025', semester: 1 }),
  ];

  assert.deepEqual(
    sortTermsForAcademicYear(terms, ALL_ACADEMIC_YEARS).map((t) => t.id),
    ['t1', 't2', 't3', 't4'],
  );

  assert.deepEqual(
    sortTermsForAcademicYear(terms, '2025-2026').map((t) => t.id),
    ['t2', 't3', 't1', 't4'],
  );
});

test('resolveSelectedOfferingId retains visible selection and resets to ALL when filtered out', () => {
  const visible = [makeOffering({ id: 'o1' }), makeOffering({ id: 'o2' })];
  assert.equal(resolveSelectedOfferingId(ALL_OFFERINGS_IN_VIEW, visible), ALL_OFFERINGS_IN_VIEW);
  assert.equal(resolveSelectedOfferingId('o2', visible), 'o2');
  assert.equal(resolveSelectedOfferingId('o3', visible), ALL_OFFERINGS_IN_VIEW);
});

test('filterEnrollmentsForView scopes enrollments to visible offerings or selected offering', () => {
  const visibleOfferings = [makeOffering({ id: 'o1' }), makeOffering({ id: 'o2' })];
  const enrollments: CourseEnrollment[] = [
    makeEnrollment({ id: 'e1', offering_id: 'o1' }),
    makeEnrollment({ id: 'e2', offering_id: 'o2' }),
    makeEnrollment({ id: 'e3', offering_id: 'o3' }),
  ];

  assert.deepEqual(
    filterEnrollmentsForView(enrollments, visibleOfferings, ALL_OFFERINGS_IN_VIEW).map((e) => e.id),
    ['e1', 'e2'],
  );
  assert.deepEqual(
    filterEnrollmentsForView(enrollments, visibleOfferings, 'o2').map((e) => e.id),
    ['e2'],
  );
  assert.deepEqual(filterEnrollmentsForView(enrollments, [], ALL_OFFERINGS_IN_VIEW), []);
});

test('resolveCreatedOfferingYear resolves academic_year from term_id or returns null', () => {
  const terms: AcademicTerm[] = [
    makeTerm({ id: 't1', academic_year: '2026-2027' }),
    makeTerm({ id: 't2', academic_year: '  ' }),
  ];

  assert.equal(resolveCreatedOfferingYear('t1', terms), '2026-2027');
  assert.equal(resolveCreatedOfferingYear('t2', terms), null);
  assert.equal(resolveCreatedOfferingYear('unknown', terms), null);
});
