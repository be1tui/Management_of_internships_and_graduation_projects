export type UserRole =
  | 'STUDENT'
  | 'ENTERPRISE'
  | 'ADVISOR'
  | 'REVIEWER'
  | 'FACULTY'
  | 'TRAINING'
  | 'PANEL'
  | 'ADMIN';

export type UserStatus = 'INVITED' | 'ACTIVE' | 'LOCKED' | 'SUSPENDED' | 'DISABLED';

export type PartnershipStatus =
  | 'DRAFT'
  | 'VERIFYING'
  | 'PENDING'
  | 'ACTIVE'
  | 'EXPIRED'
  | 'SUSPENDED'
  | 'TERMINATED';

export type PostingStatus =
  | 'DRAFT'
  | 'PENDING_REVIEW'
  | 'PUBLISHED'
  | 'REJECTED'
  | 'CLOSED'
  | 'EXPIRED';

export type ApplicationStatus =
  | 'SUBMITTED'
  | 'APPLIED'
  | 'SCREENING'
  | 'IN_REVIEW'
  | 'INTERVIEW'
  | 'RESERVED'
  | 'STUDENT_CONFIRMED'
  | 'STUDENT_DECLINED'
  | 'CONFIRMED_BY_FACULTY'
  | 'ACCEPTED'
  | 'REJECTED'
  | 'EXPIRED'
  | 'WITHDRAWN';

export type ExternalCompanyRequestStatus =
  | 'DRAFT'
  | 'SUBMITTED'
  | 'VERIFYING'
  | 'CHANGES_REQUESTED'
  | 'APPROVED'
  | 'REJECTED'
  | 'WITHDRAWN';

export type PlacementStatus =
  | 'PENDING'
  | 'ACTIVE'
  | 'COMPLETED'
  | 'TRANSFERRED'
  | 'CANCELLED'
  | 'REJECTED';

export type InternshipSubmissionStatus =
  | 'DRAFT'
  | 'SUBMITTED'
  | 'CHANGES_REQUESTED'
  | 'VERIFIED'
  | 'GRADED'
  | 'REJECTED';

export type CompanyEvaluationStatus =
  | 'PENDING'
  | 'SUBMITTED'
  | 'VERIFIED'
  | 'CHANGES_REQUESTED'
  | 'REJECTED';

export type TopicProposalStatus =
  | 'DRAFT'
  | 'SUBMITTED'
  | 'ADVISOR_APPROVED'
  | 'CHANGES_REQUESTED'
  | 'REVISION'
  | 'FACULTY_APPROVED'
  | 'APPROVED'
  | 'REJECTED'
  | 'WITHDRAWN';

export type WeeklyReportStatus =
  | 'DRAFT'
  | 'SUBMITTED'
  | 'APPROVED'
  | 'REVIEWED'
  | 'NEEDS_REVISION'
  | 'REJECTED'
  | 'CLOSED';

export type WeeklyReviewDecision = 'APPROVED' | 'NEEDS_REVISION' | 'REJECTED';

export type DefenseEligibility =
  | 'PENDING'
  | 'NOT_READY'
  | 'READY'
  | 'SCHEDULED'
  | 'DEFENDED'
  | 'ABSENT'
  | 'POSTPONED'
  | 'SUSPENDED';

export type DefenseScheduleStatus =
  | 'SCHEDULED'
  | 'IN_PROGRESS'
  | 'COMPLETED'
  | 'CANCELLED'
  | 'POSTPONED'
  | 'ABSENT_EXCUSED'
  | 'ABSENT_UNEXCUSED';

export type ReviewerConclusion = 'ACCEPT' | 'REVISION_REQUIRED' | 'NOT_READY';

export type PanelMemberRole = 'CHAIR' | 'SECRETARY' | 'REVIEWER' | 'MEMBER';

export type GradeStatus =
  | 'INCOMPLETE'
  | 'CALCULATED'
  | 'APPROVED'
  | 'LOCKED'
  | 'PUBLISHED';

export type GradeAppealStatus =
  | 'SUBMITTED'
  | 'IN_REVIEW'
  | 'ACCEPTED'
  | 'REJECTED'
  | 'CLOSED';

export type GradeChangeRequestStatus =
  | 'PENDING'
  | 'APPROVED'
  | 'REJECTED'
  | 'APPLIED'
  | 'CANCELLED';

export type FileStatus =
  | 'QUARANTINED'
  | 'SCANNING'
  | 'READY'
  | 'BLOCKED'
  | 'FAILED'
  | 'DELETED';
