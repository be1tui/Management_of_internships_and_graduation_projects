import type { AcademicTerm, CourseEnrollment, CourseOffering } from '../../types';

export const ALL_ACADEMIC_YEARS = 'ALL';
export const ALL_FACULTIES = 'ALL';
export const ALL_OFFERING_STATUSES = 'ALL';
export const ALL_OFFERINGS_IN_VIEW = 'ALL';

export interface OfferingFilterCriteria {
  academicYear: string;
  facultyId: string;
  status: string;
}

function parseTimestamp(iso: string | undefined | null): number {
  if (!iso) return 0;
  const parsed = Date.parse(iso);
  return Number.isNaN(parsed) ? 0 : parsed;
}

function pickLatestOffering(offerings: CourseOffering[]): CourseOffering | undefined {
  let best: CourseOffering | undefined;
  let bestTs = -Infinity;
  for (const offering of offerings) {
    const ts = parseTimestamp(offering.start_at);
    if (!best || ts > bestTs || (ts === bestTs && offering.start_at > best.start_at)) {
      best = offering;
      bestTs = ts;
    }
  }
  return best;
}

/**
 * Extracts unique non-empty academic years from offerings and terms, sorted newest first.
 */
export function extractAcademicYears(
  offerings: CourseOffering[],
  terms: AcademicTerm[],
): string[] {
  const dateAnchors = new Map<string, string>();

  const registerAnchor = (rawYear: string | undefined | null, anchor: string) => {
    const year = rawYear?.trim();
    if (!year) return;
    const prev = dateAnchors.get(year) ?? '';
    if (!dateAnchors.has(year) || anchor > prev) {
      dateAnchors.set(year, anchor);
    }
  };

  for (const term of terms) {
    registerAnchor(term.academic_year, term.start_date ?? '');
  }
  for (const offering of offerings) {
    registerAnchor(offering.academic_year, (offering.start_at ?? '').slice(0, 10));
  }

  return Array.from(dateAnchors.entries())
    .sort(([yearA, anchorA], [yearB, anchorB]) => {
      if (anchorA !== anchorB) {
        return anchorB.localeCompare(anchorA);
      }
      return yearB.localeCompare(yearA, 'vi', { numeric: true });
    })
    .map(([year]) => year);
}

/**
 * Resolves the default academic year to display on initial page load:
 * latest ACTIVE/OPEN offering's year -> latest DRAFT offering's year -> newest year -> ALL.
 */
export function resolveDefaultAcademicYear(
  offerings: CourseOffering[],
  terms: AcademicTerm[],
): string {
  const years = extractAcademicYears(offerings, terms);
  if (years.length === 0) return ALL_ACADEMIC_YEARS;

  const running = offerings.filter((o) => o.status === 'ACTIVE' || o.status === 'OPEN');
  const latestRunning = pickLatestOffering(running);
  if (latestRunning?.academic_year?.trim()) {
    return latestRunning.academic_year.trim();
  }

  const drafts = offerings.filter((o) => o.status === 'DRAFT');
  const latestDraft = pickLatestOffering(drafts);
  if (latestDraft?.academic_year?.trim()) {
    return latestDraft.academic_year.trim();
  }

  return years[0];
}

/**
 * Counts how many offerings belong to each academic year.
 */
export function countOfferingsByYear(offerings: CourseOffering[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const offering of offerings) {
    const year = offering.academic_year?.trim();
    if (!year) continue;
    counts[year] = (counts[year] ?? 0) + 1;
  }
  return counts;
}

/**
 * Filters offerings by academic year, faculty, and lifecycle status.
 */
export function filterOfferings(
  offerings: CourseOffering[],
  filters: OfferingFilterCriteria,
): CourseOffering[] {
  return offerings.filter((o) => {
    if (filters.academicYear !== ALL_ACADEMIC_YEARS && o.academic_year?.trim() !== filters.academicYear) {
      return false;
    }
    if (filters.facultyId !== ALL_FACULTIES && o.faculty_id !== filters.facultyId) {
      return false;
    }
    if (filters.status !== ALL_OFFERING_STATUSES && o.status !== filters.status) {
      return false;
    }
    return true;
  });
}

/**
 * Places terms matching the preferred academic year first while retaining all other terms.
 */
export function sortTermsForAcademicYear<T extends AcademicTerm>(
  terms: T[],
  preferredYear: string,
): T[] {
  if (preferredYear === ALL_ACADEMIC_YEARS) {
    return [...terms];
  }
  const matched: T[] = [];
  const rest: T[] = [];
  for (const term of terms) {
    if (term.academic_year?.trim() === preferredYear) {
      matched.push(term);
    } else {
      rest.push(term);
    }
  }
  return [...matched, ...rest];
}

/**
 * Keeps the selected offering id if it remains in visibleOfferings; otherwise falls back to ALL.
 */
export function resolveSelectedOfferingId(
  currentOfferingId: string,
  visibleOfferings: CourseOffering[],
): string {
  if (currentOfferingId === ALL_OFFERINGS_IN_VIEW) {
    return ALL_OFFERINGS_IN_VIEW;
  }
  return visibleOfferings.some((o) => o.id === currentOfferingId)
    ? currentOfferingId
    : ALL_OFFERINGS_IN_VIEW;
}

/**
 * Filters enrollments to match either the selected offering or the currently visible offerings.
 */
export function filterEnrollmentsForView(
  enrollments: CourseEnrollment[],
  visibleOfferings: CourseOffering[],
  selectedOfferingId: string,
): CourseEnrollment[] {
  if (visibleOfferings.length === 0) {
    return [];
  }
  if (selectedOfferingId !== ALL_OFFERINGS_IN_VIEW) {
    return enrollments.filter((en) => en.offering_id === selectedOfferingId);
  }
  const visibleIds = new Set(visibleOfferings.map((o) => o.id));
  return enrollments.filter((en) => visibleIds.has(en.offering_id));
}

/**
 * Resolves the academic year of a newly created offering from its term_id.
 */
export function resolveCreatedOfferingYear(
  createdTermId: string,
  terms: AcademicTerm[],
): string | null {
  const matched = terms.find((t) => t.id === createdTermId);
  const year = matched?.academic_year?.trim();
  return year || null;
}
