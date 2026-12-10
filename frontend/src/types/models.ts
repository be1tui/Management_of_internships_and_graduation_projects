import type {
  ApplicationStatus,
  CompanyEvaluationStatus,
  DefenseEligibility,
  DefenseScheduleStatus,
  ExternalCompanyRequestStatus,
  FileStatus,
  GradeAppealStatus,
  GradeChangeRequestStatus,
  GradeStatus,
  InternshipSubmissionStatus,
  PanelMemberRole,
  PartnershipStatus,
  PlacementStatus,
  PostingStatus,
  ReviewerConclusion,
  TopicProposalStatus,
  UserRole,
  UserStatus,
  WeeklyReportStatus,
  WeeklyReviewDecision,
} from './enums';

export interface User {
  id: string;
  email: string;
  username: string;
  full_name: string;
  status: UserStatus;
  authz_version: number;
  email_verified_at: string | null;
  password_changed_at: string | null;
  last_login_at: string | null;
  avatar_file_id: string | null;
  avatar_url?: string | null;
  phone: string | null;
  alternate_email: string | null;
  contact_address: string | null;
  bio: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserRoleAssignment {
  id: string;
  user_id: string;
  role_code: UserRole;
  role_name: string;
  faculty_id: string | null;
  faculty_name?: string | null;
  offering_id: string | null;
  valid_from: string | null;
  valid_to: string | null;
}

export interface AuthSession {
  id: string;
  user_id: string;
  created_at: string;
  expires_at: string;
  last_seen_at: string | null;
  revoked_at: string | null;
  ip_address: string | null;
  user_agent: string | null;
  is_current?: boolean;
}

export interface UserSettings {
  user_id: string;
  theme: 'SYSTEM' | 'LIGHT' | 'DARK';
  preferred_language: 'vi' | 'en';
  timezone: string;
  email_notifications: boolean;
  security_notifications: boolean;
  /** Legacy demo-only field; not accepted by the real settings API. */
  thesis_deadline_notifications?: boolean;
  updated_at: string;
}

export interface StudentProfile {
  user_id: string;
  student_code: string;
  class_id: string;
  class_code: string;
  program_name: string;
  faculty_id: string;
  faculty_name: string;
  cohort: string;
  full_name: string;
  status: string;
  phone: string | null;
  contact_address: string | null;
  skills: string | null;
  gpa?: number | null;
  accumulated_credits?: number | null;
}

export interface StaffProfile {
  user_id: string;
  staff_code: string;
  faculty_id: string;
  faculty_name: string;
  full_name: string;
  email?: string | null;
  title: string | null;
  max_supervisions: number | null;
  current_supervisions?: number;
  offering_supervisions?: number;
  expertise: string | null;
  phone: string | null;
}

export interface EnterpriseMemberProfile {
  enterprise_id: string;
  enterprise_name: string;
  tax_code: string | null;
  partnership_status: PartnershipStatus;
  partnership_valid_to: string | null;
  member_role: 'ADMIN' | 'RECRUITER' | 'SUPERVISOR' | 'VIEWER';
}

export interface MePayload {
  user: User;
  roles: UserRoleAssignment[];
  field_editable: string[];
  student_profile: StudentProfile | null;
  staff_profile: StaffProfile | null;
  enterprise_profile: EnterpriseMemberProfile | null;
  settings: UserSettings;
}

export interface FileRecord {
  id: string;
  owner_id: string;
  object_key?: string;
  sha256: string;
  original_name: string;
  mime_type: string;
  size_bytes: number;
  status: FileStatus;
  scanned_at?: string | null;
  visibility: 'PRIVATE' | 'RESTRICTED' | 'PUBLIC';
  created_at: string;
  preview_url?: string;
}

export interface AcademicTerm {
  id: string;
  academic_year: string;
  semester: number;
  start_date: string;
  end_date: string;
}

export interface GradingPolicyConfig {
  min_pass_tt: number;
  min_pass_datn: number;
  min_pass_council: number;
  min_pass_final: number;
  round_mode: 'ROUND_HALF_UP';
  digits: number;
  required_panel_members: number;
  max_redefenses_in_offering: number;
  max_weekly_revisions: number;
  revision_days: number;
  appeal_window_days?: number | null;
  formula_mode?: 'FOUR_COMPONENT' | 'LEGACY_TWO_STAGE';
}

export interface GradingPolicy {
  id: string;
  offering_id: string;
  version: number;
  credits_tt: number;
  credits_datn: number;
  weight_tt: number;
  weight_datn: number;
  advisor_weight: number;
  council_weight: number;
  weight_advisor?: number | null;
  weight_reviewer?: number | null;
  weight_council?: number | null;
  policy_json: GradingPolicyConfig;
  effective_at: string | null;
  status: 'DRAFT' | 'ACTIVE' | 'FROZEN' | 'RETIRED';
}

export interface CourseOffering {
  id: string;
  term_id: string;
  academic_year: string;
  semester: number;
  faculty_id: string;
  faculty_name: string;
  name: string;
  start_at: string;
  end_at: string;
  enrollment_deadline: string;
  internship_submission_deadline: string | null;
  thesis_submission_deadline: string | null;
  reviewer_required: boolean;
  offer_reservation_hours: number;
  status: 'DRAFT' | 'OPEN' | 'ACTIVE' | 'CLOSED' | 'ARCHIVED';
  active_policy?: GradingPolicy;
}

export interface CourseEnrollment {
  id: string;
  offering_id: string;
  offering_name: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code: string;
  attempt_no: number;
  status: 'PENDING' | 'ACTIVE' | 'COMPLETED' | 'FAILED' | 'WITHDRAWN' | 'SUSPENDED';
  eligibility_status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'OVERRIDDEN';
  enrolled_at: string;
}

export interface Enterprise {
  id: string;
  tax_code: string | null;
  legal_name: string;
  address: string;
  email: string | null;
  phone: string | null;
  website: string | null;
  contact_person: string | null;
  verified_at: string | null;
  status: string;
}

export interface EnterprisePartnership {
  id: string;
  enterprise_id: string;
  enterprise_name: string;
  tax_code: string | null;
  address: string;
  contact_person: string | null;
  contact_email: string | null;
  contact_phone?: string | null;
  website?: string | null;
  enterprise_status?: string;
  verified_by_username?: string | null;
  reference_no: string;
  signed_at: string | null;
  valid_from: string;
  valid_to: string;
  status: PartnershipStatus;
  verified_by: string | null;
  verified_at: string | null;
  document_file_id: string | null;
  document_name?: string | null;
  revision?: string;
}

export interface InternshipPosting {
  id: string;
  partnership_id: string;
  enterprise_id: string;
  enterprise_name: string;
  title: string;
  description: string;
  requirements: string;
  skills: string[];
  position_name: string;
  location: string;
  work_mode: 'ONSITE' | 'HYBRID' | 'REMOTE';
  allowance?: string | null;
  quota: number;
  remaining_quota: number;
  due_at: string;
  start_date: string | null;
  end_date: string | null;
  supervisor_name: string | null;
  status: PostingStatus;
  published_at: string | null;
  moderated_by: string | null;
  moderation_note: string | null;
  created_at: string;
}

export interface StudentCV {
  id: string;
  student_id: string;
  file_id: string;
  file_name: string;
  size_bytes: number;
  version: number;
  is_default?: boolean;
  mime_type?: string;
  file_status?: FileStatus;
  visibility: 'PRIVATE' | 'APPLICATION_ONLY';
  created_at: string;
}

export interface ApplicationEvent {
  id: string;
  status: ApplicationStatus;
  note: string;
  actor_name: string;
  created_at: string;
}

export interface InternshipApplication {
  id: string;
  posting_id: string;
  posting_title: string;
  enterprise_id: string;
  enterprise_name: string;
  enrollment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code: string;
  program_name: string;
  student_skills: string[];
  cv_id: string;
  cv_file_id?: string;
  cv_file_name: string;
  cv_version: number;
  cover_letter: string | null;
  consent_accepted: boolean;
  status: ApplicationStatus;
  row_version: number;
  applied_at: string;
  reserved_until: string | null;
  student_confirmed_at: string | null;
  decided_at: string | null;
  decision_note?: string | null;
  timeline?: ApplicationEvent[];
}

export interface ExternalCompanyRequest {
  revision?: string;
  offering_id?: string;
  offering_name?: string;
  evidence_mime_type?: string;
  evidence_size_bytes?: number;
  evidence_status?: FileStatus;
  privacy_notice_version?: string;
  id: string;
  enrollment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code: string;
  enterprise_id: string;
  company_name: string;
  tax_code: string | null;
  website: string | null;
  address: string;
  evidence_file_id: string;
  evidence_file_name: string;
  contact_name: string;
  contact_position: string | null;
  contact_email: string;
  contact_phone: string;
  position_name: string;
  work_mode: 'ONSITE' | 'HYBRID' | 'REMOTE';
  job_description: string;
  start_date: string;
  end_date: string;
  privacy_consent_at: string;
  matched_existing_enterprise_id?: string | null;
  status: ExternalCompanyRequestStatus;
  reviewed_by: string | null;
  reviewed_at: string | null;
  decision_reason: string | null;
  created_at: string;
}

export interface InternshipPlacement {
  revision?: string;
  offering_name?: string;
  internship_submission_deadline?: string | null;
  id: string;
  enrollment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code: string;
  enterprise_id: string;
  enterprise_name: string;
  source: 'PARTNER' | 'EXTERNAL';
  application_id: string | null;
  request_id: string | null;
  position_name: string;
  supervisor_name: string | null;
  supervisor_email: string | null;
  start_date: string;
  end_date: string;
  status: PlacementStatus;
  faculty_approved_by: string | null;
  faculty_approved_at: string | null;
  transfer_reason: string | null;
}

export interface InternshipEvidence {
  mime_type?: string;
  size_bytes?: number;
  id: string;
  submission_id: string;
  file_id: string | null;
  file_name: string | null;
  url: string | null;
  evidence_type: 'PHOTO' | 'PRODUCT' | 'CERTIFICATE' | 'DOCUMENT_LINK';
  description: string | null;
}

export interface InternshipSubmission {
  revision?: string;
  report_mime_type?: string;
  company_evaluation?: CompanyEvaluation | null;
  id: string;
  placement_id: string;
  report_file_id: string;
  report_file_name: string;
  report_size_bytes: number;
  version: number;
  submitted_at: string | null;
  status: InternshipSubmissionStatus;
  review_note: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  evidences: InternshipEvidence[];
}

export interface CompanyEvaluation {
  revision?: string;
  self_declared_score?: string | null;
  signed_mime_type?: string;
  signed_size_bytes?: number;
  id: string;
  placement_id: string;
  score: number | null;
  signed_file_id: string;
  signed_file_name: string;
  uploaded_by_role: 'ENTERPRISE' | 'STUDENT' | 'FACULTY';
  evaluator_name: string | null;
  evaluator_notes: string | null;
  rubric_json?: {
    items?: RubricCriterionItem[];
    outstanding_achievements?: string;
    limitations?: string;
  } | null;
  status: CompanyEvaluationStatus;
  verified_by: string | null;
  verified_at: string | null;
}

export interface InternshipGrade {
  id: string;
  placement_id: string;
  company_evaluation_id: string | null;
  score: number | null;
  approver_id: string | null;
  status: 'DRAFT' | 'PENDING' | 'APPROVED' | 'REJECTED' | 'SUPERSEDED';
  approved_at: string | null;
}

export interface ThesisTopic {
  id: string;
  offering_id: string;
  title: string;
  english_title?: string | null;
  description: string | null;
  creator_id: string;
  creator_name: string;
  scope: string | null;
  keywords: string | null;
  technology_stack?: string | null;
  status: 'DRAFT' | 'AVAILABLE' | 'RESERVED' | 'APPROVED' | 'CLOSED' | 'ARCHIVED';
  created_at: string;
}

export interface TopicProposalVersion {
  id: string;
  proposal_id: string;
  revision_no: number;
  proposed_title: string;
  english_title: string | null;
  problem_statement: string;
  objectives: string;
  scope: string;
  features: string;
  technology_stack: string;
  preliminary_plan: string;
  keywords: string;
  docx_file_id: string;
  docx_file_name: string;
  created_by: string;
  submitted_at: string | null;
  created_at: string;
}

export interface TopicProposal {
  id: string;
  enrollment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code: string;
  advisor_id: string | null;
  advisor_name: string | null;
  current_version_id: string | null;
  status: TopicProposalStatus;
  advisor_feedback: string | null;
  faculty_feedback: string | null;
  faculty_decision_by: string | null;
  faculty_decision_at: string | null;
  versions: TopicProposalVersion[];
  created_at: string;
  updated_at: string;
}

export interface ThesisAssignment {
  id: string;
  enrollment_id: string;
  offering_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code: string;
  topic_id: string;
  topic_title: string;
  advisor_id: string;
  advisor_name: string;
  status: 'ACTIVE' | 'COMPLETED' | 'CHANGED' | 'SUSPENDED' | 'CANCELLED';
  defense_eligibility: DefenseEligibility;
  eligibility_reason: string | null;
  start_at: string;
  end_at: string | null;
}

export interface WeeklyReportEvidence {
  id: string;
  report_version_id: string;
  type: 'FILE' | 'GITHUB';
  file_id: string | null;
  file_name: string | null;
  github_url: string | null;
  branch: string | null;
  commit_sha: string | null;
  pull_request_url: string | null;
  evidence_note: string | null;
}

export interface WeeklyReview {
  id: string;
  report_version_id: string;
  revision_no: number;
  reviewer_id: string;
  reviewer_name: string;
  decision: WeeklyReviewDecision;
  comment: string;
  revision_due_at?: string | null;
  reviewed_at: string;
}

export interface WeeklyReportVersion {
  id: string;
  report_id: string;
  revision_no: number;
  status: 'DRAFT' | 'SUBMITTED' | 'WITHDRAWN';
  completed_tasks: string;
  issues: string;
  next_plan: string;
  progress_percent: number;
  submitted_at: string | null;
  effective_due_at: string;
  is_late: boolean;
  evidences: WeeklyReportEvidence[];
  reviews: WeeklyReview[];
  created_at: string;
}

export interface WeeklyReport {
  id: string;
  assignment_id: string;
  student_name?: string;
  student_code?: string;
  topic_title?: string;
  week_no: number;
  week_start: string;
  week_end: string;
  due_at: string;
  current_version_id: string | null;
  status: WeeklyReportStatus;
  is_late: boolean;
  versions: WeeklyReportVersion[];
}

export interface ThesisSubmissionVersion {
  id: string;
  submission_id: string;
  revision_no: number;
  report_file_id: string;
  report_file_name: string;
  slide_file_id: string | null;
  slide_file_name: string | null;
  tech_doc_file_id: string | null;
  tech_doc_file_name: string | null;
  product_url: string | null;
  github_url: string | null;
  commit_sha: string | null;
  submitted_at: string | null;
}

export interface ThesisSubmission {
  id: string;
  assignment_id: string;
  current_version_id: string | null;
  status: 'DRAFT' | 'SUBMITTED' | 'CHANGES_REQUESTED' | 'VERIFIED' | 'REJECTED' | 'CLOSED';
  verified_by: string | null;
  verified_at: string | null;
  versions: ThesisSubmissionVersion[];
}

export interface RubricCriterionItem {
  criterion_code: string;
  criterion?: string;
  label: string;
  max_score?: number;
  score?: number;
  weight: number;
  raw_score: number;
  achieved?: boolean;
  clo_required?: boolean;
  comment?: string | null;
}

export interface AdvisorEvaluation {
  id: string;
  assignment_id: string;
  evaluator_id: string;
  evaluator_name: string;
  score: number | null;
  rubric_items: RubricCriterionItem[];
  defense_recommendation: 'READY' | 'NOT_READY' | 'NEEDS_REVISION' | null;
  comments: string | null;
  status: 'DRAFT' | 'SUBMITTED' | 'APPROVED' | 'REJECTED';
  submitted_at: string | null;
}

export interface ReviewerAssignment {
  id: string;
  assignment_id: string;
  offering_id?: string;
  offering_name?: string;
  student_code: string;
  student_name: string;
  topic_title: string;
  advisor_id: string;
  advisor_name: string;
  reviewer_id: string;
  reviewer_name: string;
  submission_version_id: string;
  revision_no?: number | null;
  github_url?: string | null;
  product_url?: string | null;
  report_file_id?: string | null;
  report_file_name?: string | null;
  slide_file_id?: string | null;
  slide_file_name?: string | null;
  status: 'ASSIGNED' | 'IN_REVIEW' | 'COMPLETED' | 'CANCELLED';
  assigned_at: string;
  evaluation?: {
    id: string;
    conclusion: ReviewerConclusion;
    score?: number | null;
    comments: string;
    rubric_items: RubricCriterionItem[];
    submitted_at: string | null;
  } | null;
}

export interface PanelMember {
  id: string;
  panel_id: string;
  staff_id: string;
  staff_name: string;
  full_name?: string;
  staff_code: string;
  role: PanelMemberRole;
  required_flag: boolean;
  active: boolean;
}

export interface DefensePanel {
  id: string;
  offering_id: string;
  name: string;
  location: string;
  session_at: string;
  status: 'DRAFT' | 'CONFIRMED' | 'IN_PROGRESS' | 'CLOSED' | 'CANCELLED';
  members: PanelMember[];
}

export interface CouncilScore {
  id: string;
  schedule_id: string;
  member_id: string;
  staff_id?: string;
  member_name: string;
  member_role: PanelMemberRole;
  required_flag: boolean;
  final_score: number | null;
  notes: string | null;
  rubric_items: RubricCriterionItem[];
  submitted_at: string | null;
  status: 'DRAFT' | 'SUBMITTED' | 'CONFIRMED' | 'VOIDED';
}

export interface DefenseMinutes {
  id: string;
  schedule_id: string;
  created_by: string;
  signed_file_id: string | null;
  conclusion: 'PASS' | 'FAIL' | 'NEEDS_REVISION' | 'POSTPONED' | 'PENDING';
  attendance_json: Record<string, boolean>;
  notes: string;
  confirmed_at: string | null;
  confirmed_by: string | null;
}

export interface DefenseSchedule {
  id: string;
  panel_id: string;
  panel_name: string;
  assignment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  topic_title: string;
  advisor_id: string;
  advisor_name: string;
  reviewer_id?: string | null;
  reviewer_name?: string | null;
  start_at: string;
  end_at: string;
  room: string;
  timezone: string;
  attempt_no: number;
  status: DefenseScheduleStatus;
  status_reason: string | null;
  scores: CouncilScore[];
  minutes: DefenseMinutes | null;
}

export interface FinalGrade {
  id: string;
  enrollment_id: string;
  student_id: string;
  student_code: string;
  student_name: string;
  class_code: string;
  offering_id: string;
  policy_version: number;
  policy_snapshot: {
    credits_tt: number;
    credits_datn: number;
    weight_tt: number;
    weight_datn: number;
    advisor_weight: number;
    council_weight: number;
    weight_advisor?: number | null;
    weight_reviewer?: number | null;
    weight_council?: number | null;
    formula_mode?: 'FOUR_COMPONENT' | 'LEGACY_TWO_STAGE';
    min_pass_tt: number;
    min_pass_datn: number;
    min_pass_council: number;
    min_pass_final: number;
    round_mode: 'ROUND_HALF_UP';
    digits: number;
  };
  tt_score: number | null;
  advisor_score: number | null;
  reviewer_score?: number | null;
  council_score: number | null;
  a1_score?: number | null;
  a2_score?: number | null;
  datn_score: number | null;
  final_score: number | null;
  final_display_score: number | null;
  letter_grade?: string | null;
  gpa_4?: number | null;
  clo_scores_json?: Record<string, unknown>;
  is_current: boolean;
  version: number;
  grade_status: GradeStatus;
  calculated_at: string | null;
  approved_by: string | null;
  approved_at: string | null;
  locked_by: string | null;
  locked_at: string | null;
  published_at: string | null;
  passed?: boolean | null;
}

export interface GradeAppeal {
  id: string;
  enrollment_id: string;
  student_code: string;
  student_name: string;
  grade_type: 'INTERNSHIP' | 'THESIS' | 'FINAL';
  reason: string;
  status: GradeAppealStatus;
  decision: string | null;
  requested_at: string;
  decided_by: string | null;
  decided_at: string | null;
}

export interface GradeChangeRequest {
  id: string;
  appeal_id: string | null;
  enrollment_id: string;
  student_code: string;
  student_name: string;
  old_grade_id: string;
  new_grade_id: string | null;
  old_scores?: {
    tt_score: number | null;
    advisor_score: number | null;
    reviewer_score?: number | null;
    council_score: number | null;
    final_display_score: number | null;
  };
  proposed_scores?: {
    tt_score: number | null;
    advisor_score: number | null;
    reviewer_score?: number | null;
    council_score: number | null;
    final_display_score: number | null;
  };
  reason: string;
  requested_by: string;
  requested_by_name: string;
  approved_by: string | null;
  approved_at: string | null;
  applied_at: string | null;
  status: GradeChangeRequestStatus;
  created_at: string;
}

export interface AppNotification {
  id: string;
  recipient_id: string;
  type: string;
  subject: string;
  body: string;
  link?: string | null;
  read_at: string | null;
  created_at: string;
}

export interface ApprovalEvent {
  id: string;
  entity_type: string;
  entity_id: string;
  entity_version_id: string | null;
  action: string;
  actor_id: string;
  actor_name: string;
  actor_role: string;
  status_before?: string | null;
  status_after?: string | null;
  reason: string | null;
  created_at: string;
}

export interface AuditLog {
  id: string;
  actor_id: string | null;
  actor_name: string;
  entity: string;
  entity_id: string | null;
  action: string;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
  ip: string | null;
  created_at: string;
}
