import type { FacultyEnrollmentRow, GpaTierCode } from '../../features/theses/api';
import type { StaffProfile } from '../../types';

export const DEFAULT_MAX_SUPERVISIONS = 15;
export const MIN_CHANGE_REASON_LENGTH = 5;

export type WorkspaceView = 'STUDENTS' | 'ADVISORS' | 'HISTORY';
export type StudentStatusFilter = 'ALL' | 'UNASSIGNED_ADVISOR' | 'ASSIGNED';
export type TierFilter = 'ALL' | GpaTierCode;
export type AdvisorLoadFilter = 'ALL' | 'AVAILABLE' | 'NEAR_FULL' | 'FULL' | 'EMPTY';
export type AdvisorTierCounts = Record<GpaTierCode, number>;

export interface AdvisorCapacitySummary {
  advisorCount: number;
  usedSlots: number;
  totalCapacity: number;
  remainingSlots: number;
  fullCount: number;
}

export function resolveAdvisorMaxCap(maxSupervisions: number | null | undefined): number {
  return maxSupervisions ?? DEFAULT_MAX_SUPERVISIONS;
}

export function createEmptyTierCounts(): AdvisorTierCounts {
  return {
    EXCELLENT: 0,
    GOOD: 0,
    FAIR: 0,
    AVERAGE: 0,
    WEAK: 0,
    UNKNOWN: 0,
  };
}

export function buildAdvisorTierStats(
  enrollments: FacultyEnrollmentRow[],
): Map<string, AdvisorTierCounts> {
  const map = new Map<string, AdvisorTierCounts>();
  for (const e of enrollments) {
    if (!e.assigned_advisor_id) continue;
    const current = map.get(e.assigned_advisor_id) ?? createEmptyTierCounts();
    current[e.gpa_tier ?? 'UNKNOWN'] += 1;
    map.set(e.assigned_advisor_id, current);
  }
  return map;
}

export function computeAdvisorCapacitySummary(advisors: StaffProfile[]): AdvisorCapacitySummary {
  let usedSlots = 0;
  let totalCapacity = 0;
  let remainingSlots = 0;
  let fullCount = 0;

  for (const a of advisors) {
    const current = a.current_supervisions ?? 0;
    const maxCap = resolveAdvisorMaxCap(a.max_supervisions);
    usedSlots += current;
    totalCapacity += maxCap;
    remainingSlots += Math.max(0, maxCap - current);
    if (current >= maxCap) {
      fullCount += 1;
    }
  }

  return {
    advisorCount: advisors.length,
    usedSlots,
    totalCapacity,
    remainingSlots,
    fullCount,
  };
}

export function filterFacultyEnrollments(
  enrollments: FacultyEnrollmentRow[],
  opts: {
    statusFilter: StudentStatusFilter;
    tierFilter: TierFilter;
    advisorFilter: string;
  },
): FacultyEnrollmentRow[] {
  return enrollments.filter((e) => {
    if (opts.statusFilter === 'UNASSIGNED_ADVISOR' && e.assigned_advisor_id) return false;
    if (opts.statusFilter === 'ASSIGNED' && !e.assigned_advisor_id) return false;
    if (opts.tierFilter !== 'ALL' && (e.gpa_tier ?? 'UNKNOWN') !== opts.tierFilter) return false;
    if (opts.advisorFilter !== 'ALL' && e.assigned_advisor_id !== opts.advisorFilter) return false;
    return true;
  });
}

export function filterAdvisorsByLoad(
  advisors: StaffProfile[],
  loadFilter: AdvisorLoadFilter,
): StaffProfile[] {
  if (loadFilter === 'ALL') return advisors;
  return advisors.filter((a) => {
    const current = a.current_supervisions ?? 0;
    const maxCap = resolveAdvisorMaxCap(a.max_supervisions);
    if (loadFilter === 'AVAILABLE') return current < maxCap;
    if (loadFilter === 'NEAR_FULL') {
      return maxCap > 0 && current / maxCap >= 0.85 && current < maxCap;
    }
    if (loadFilter === 'FULL') return current >= maxCap;
    if (loadFilter === 'EMPTY') return current === 0;
    return true;
  });
}

export function isValidChangeReason(reason: string | null | undefined): boolean {
  return Boolean(reason && reason.trim().length >= MIN_CHANGE_REASON_LENGTH);
}

export function requiresChangeReasonForSingle(
  currentAdvisorId: string | null | undefined,
  nextAdvisorId: string | null | undefined,
  unassign: boolean,
): boolean {
  if (!currentAdvisorId) return false;
  if (unassign) return true;
  return Boolean(nextAdvisorId && nextAdvisorId !== currentAdvisorId);
}

export function countReassignedInBulk(
  enrollments: FacultyEnrollmentRow[],
  selectedIds: string[],
  targetAdvisorId: string,
): number {
  if (!targetAdvisorId || selectedIds.length === 0) return 0;
  const selectedSet = new Set(selectedIds);
  let count = 0;
  for (const e of enrollments) {
    if (!selectedSet.has(e.enrollment_id)) continue;
    if (e.assigned_advisor_id && e.assigned_advisor_id !== targetAdvisorId) {
      count += 1;
    }
  }
  return count;
}

export function formatHistoryActionLabel(action: string): string {
  if (action === 'ENROLLMENT_ADVISOR_ASSIGNED') return 'Phân công mới';
  if (action === 'ENROLLMENT_ADVISOR_REASSIGNED') return 'Đổi GVHD';
  if (action === 'ENROLLMENT_ADVISOR_UNASSIGNED') return 'Gỡ GVHD';
  return action;
}

export function formatHistorySourceLabel(source: string | null | undefined): string {
  if (source === 'AUTO_ASSIGN') return 'Tự động';
  if (source === 'BULK') return 'Hàng loạt';
  if (source === 'EXCEL') return 'Excel';
  if (source === 'ASSIGNMENT_REASSIGN') return 'Điều chỉnh ĐATN';
  if (source === 'ROLLBACK') return 'Hoàn tác đợt';
  return 'Thủ công';
}

export function resolveInitialAutoOfferingId(
  currentOfferingId: string,
  activeOfferingFilter: string,
  offerings: Array<{ id: string }>,
): string {
  if (activeOfferingFilter !== 'ALL' && offerings.some((o) => o.id === activeOfferingFilter)) {
    return activeOfferingFilter;
  }
  if (currentOfferingId && offerings.some((o) => o.id === currentOfferingId)) {
    return currentOfferingId;
  }
  return offerings[0]?.id ?? '';
}

export function isEnrollmentLockedForAdvisorChange(
  row: Pick<FacultyEnrollmentRow, 'defense_eligibility'>,
): boolean {
  return row.defense_eligibility === 'READY';
}

export function isProposalLockedForUnassign(
  row: Pick<FacultyEnrollmentRow, 'proposal_status'>,
): boolean {
  return row.proposal_status === 'SUBMITTED' || row.proposal_status === 'ADVISOR_APPROVED';
}

export function getSelectableEnrollmentIds(enrollments: FacultyEnrollmentRow[]): string[] {
  return enrollments
    .filter((r) => !isEnrollmentLockedForAdvisorChange(r))
    .map((r) => r.enrollment_id);
}

export function buildBulkReassignWarning(
  enrollments: FacultyEnrollmentRow[],
  selectedIds: string[],
  targetAdvisorId: string,
): string | undefined {
  if (!targetAdvisorId || selectedIds.length === 0) return undefined;
  const selectedSet = new Set(selectedIds);
  let activeThesisCount = 0;
  let approvedProposalCount = 0;
  for (const e of enrollments) {
    if (!selectedSet.has(e.enrollment_id)) continue;
    if (!e.assigned_advisor_id || e.assigned_advisor_id === targetAdvisorId) continue;
    if (e.assignment_id) {
      activeThesisCount += 1;
    } else if (e.proposal_status === 'ADVISOR_APPROVED') {
      approvedProposalCount += 1;
    }
  }
  const parts: string[] = [];
  if (activeThesisCount > 0) {
    parts.push(
      `${activeThesisCount} SV đã có đề tài ĐATN chính thức (chỉ thành công nếu chưa có đánh giá/lịch hội đồng)`,
    );
  }
  if (approvedProposalCount > 0) {
    parts.push(
      `${approvedProposalCount} SV có đề xuất GVHD đã duyệt sẽ chuyển về Chờ GVHD mới duyệt`,
    );
  }
  return parts.length > 0 ? `Lưu ý: Trong nhóm đổi GVHD có ${parts.join('; ')}.` : undefined;
}

export interface RollbackEligibilitySummary {
  assignedCount: number;
  eligibleCount: number;
  lockedCount: number;
  lockedActiveThesisCount: number;
  lockedProposalCount: number;
}

export function summarizeRollbackEligibility(
  enrollments: FacultyEnrollmentRow[],
  offeringId: string,
  enrollmentIds?: string[],
): RollbackEligibilitySummary {
  const idSet = enrollmentIds ? new Set(enrollmentIds) : null;
  const inOffering = enrollments.filter(
    (e) =>
      e.offering_id === offeringId &&
      Boolean(e.assigned_advisor_id) &&
      (!idSet || idSet.has(e.enrollment_id)),
  );
  let lockedActiveThesisCount = 0;
  let lockedProposalCount = 0;
  for (const e of inOffering) {
    if (e.assignment_id || isEnrollmentLockedForAdvisorChange(e)) {
      lockedActiveThesisCount += 1;
    } else if (isProposalLockedForUnassign(e)) {
      lockedProposalCount += 1;
    }
  }
  const lockedCount = lockedActiveThesisCount + lockedProposalCount;
  return {
    assignedCount: inOffering.length,
    eligibleCount: Math.max(0, inOffering.length - lockedCount),
    lockedCount,
    lockedActiveThesisCount,
    lockedProposalCount,
  };
}
