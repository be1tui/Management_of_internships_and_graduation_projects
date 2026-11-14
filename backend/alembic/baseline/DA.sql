-- ============================================================================
-- HE THONG QUAN LY THUC TAP VA DO AN TOT NGHIEP - PostgreSQL >= 15
-- Schema version: 1.2 | Source: Bao cao dac ta trien khai v1.2 (13/11/2026)
-- Scope: 57 logical tables; academic / recruitment / internship / thesis / defense
-- Encoding: UTF-8. Run in a NEW, EMPTY database using psql -v ON_ERROR_STOP=1.
-- No demo users or real credentials are created. Roles only are seeded.
-- ============================================================================
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS btree_gist;
SET search_path TO public;

-- ============================================================================
-- F.1. TAI KHOAN VA HOC VU (15 TABLES)
-- ============================================================================
-- Bảng Tài khoản
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(), 
    email CITEXT NOT NULL UNIQUE,
    username CITEXT NOT NULL UNIQUE,
    password_hash TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'INVITED'
        CHECK (status IN ('INVITED','ACTIVE','LOCKED','SUSPENDED','DISABLED')),
    authz_version INT NOT NULL DEFAULT 1 CHECK (authz_version > 0),
    email_verified_at TIMESTAMPTZ,
    password_changed_at TIMESTAMPTZ,
    last_login_at TIMESTAMPTZ,
    failed_login_count INT NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until TIMESTAMPTZ,
    avatar_file_id UUID,  -- circular FK added after files is defined
    phone VARCHAR(30),
    alternate_email VARCHAR(250),
    contact_address TEXT,
    bio TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_user_active_password CHECK (status <> 'ACTIVE' OR password_hash IS NOT NULL)
);
-- Bảng vai trò
CREATE TABLE roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(40) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng Khoa 
CREATE TABLE faculties (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng Chương trình đào tạo
CREATE TABLE programs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    faculty_id UUID NOT NULL REFERENCES faculties(id),
    code VARCHAR(30) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng Lớp học
CREATE TABLE student_classes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    program_id UUID NOT NULL REFERENCES programs(id),
    code VARCHAR(50) NOT NULL,
    cohort VARCHAR(30) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(program_id, code, cohort)
);
-- Bảng hồ sơ sinh viên
CREATE TABLE student_profiles (
    user_id UUID PRIMARY KEY REFERENCES users(id),
    student_code VARCHAR(30) NOT NULL UNIQUE,
    class_id UUID NOT NULL REFERENCES student_classes(id),
    full_name VARCHAR(200) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    phone VARCHAR(20),
    contact_address TEXT,
    skills TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng hồ sơ giảng viên
CREATE TABLE staff_profiles (
    user_id UUID PRIMARY KEY REFERENCES users(id),
    staff_code VARCHAR(30) NOT NULL UNIQUE,
    faculty_id UUID NOT NULL REFERENCES faculties(id),
    full_name VARCHAR(200),
    title VARCHAR(100),
    max_supervisions INT CHECK (max_supervisions IS NULL OR max_supervisions >= 0),
    expertise TEXT,
    phone VARCHAR(20),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng hồ sơ cán bộ quản lý
CREATE TABLE academic_terms (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    academic_year VARCHAR(12) NOT NULL,
    semester SMALLINT NOT NULL CHECK (semester BETWEEN 1 AND 3),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(academic_year, semester),
    CHECK (end_date >= start_date)
);
-- Bảng học phần
CREATE TABLE course_offerings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    term_id UUID NOT NULL REFERENCES academic_terms(id),
    faculty_id UUID NOT NULL REFERENCES faculties(id),
    name VARCHAR(180) NOT NULL,
    start_at TIMESTAMPTZ NOT NULL,
    end_at TIMESTAMPTZ NOT NULL,
    enrollment_deadline TIMESTAMPTZ NOT NULL,
    internship_submission_deadline TIMESTAMPTZ,
    thesis_submission_deadline TIMESTAMPTZ,
    reviewer_required BOOLEAN NOT NULL DEFAULT TRUE,
    offer_reservation_hours INT NOT NULL DEFAULT 72 CHECK (offer_reservation_hours > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','OPEN','ACTIVE','CLOSED','ARCHIVED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_at > start_at),
    CHECK (enrollment_deadline <= end_at)
);
-- Bảng đăng ký học phần
CREATE TABLE course_enrollments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    offering_id UUID NOT NULL REFERENCES course_offerings(id),
    student_id UUID NOT NULL REFERENCES student_profiles(user_id),
    attempt_no SMALLINT NOT NULL DEFAULT 1 CHECK (attempt_no > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','ACTIVE','COMPLETED','FAILED','WITHDRAWN','SUSPENDED')),
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(offering_id, student_id, attempt_no),
    UNIQUE(id, offering_id),
    UNIQUE(id, student_id)
);
-- Bảng chính sách chấm điểm
CREATE TABLE grading_policies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    offering_id UUID NOT NULL REFERENCES course_offerings(id),
    version INT NOT NULL CHECK (version > 0),
    credits_tt SMALLINT NOT NULL DEFAULT 4 CHECK (credits_tt > 0),
    credits_datn SMALLINT NOT NULL DEFAULT 8 CHECK (credits_datn > 0),
    weight_tt NUMERIC(5,4) NOT NULL DEFAULT 0.4000 CHECK (weight_tt BETWEEN 0 AND 1),
    weight_datn NUMERIC(5,4) NOT NULL DEFAULT 0.6000 CHECK (weight_datn BETWEEN 0 AND 1),
    advisor_weight NUMERIC(5,4) NOT NULL DEFAULT 0.4000 CHECK (advisor_weight BETWEEN 0 AND 1),
    council_weight NUMERIC(5,4) NOT NULL DEFAULT 0.6000 CHECK (council_weight BETWEEN 0 AND 1),
    policy_json JSONB NOT NULL DEFAULT '{"min_pass_tt":5.0,"min_pass_datn":5.0,"min_pass_council":5.0,"min_pass_final":5.0,"round_mode":"ROUND_HALF_UP","digits":1,"required_panel_members":3,"max_redefenses_in_offering":1,"max_weekly_revisions":3,"revision_days":7}'::jsonb,
    effective_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','ACTIVE','FROZEN','RETIRED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(offering_id, version),
    CHECK (weight_tt + weight_datn = 1.0000),
    CHECK (advisor_weight + council_weight = 1.0000),
    CHECK (jsonb_typeof(policy_json) = 'object')
);
-- Bảng phân quyền người dùng
CREATE TABLE user_roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    role_id UUID NOT NULL REFERENCES roles(id),
    faculty_id UUID REFERENCES faculties(id),
    offering_id UUID REFERENCES course_offerings(id),
    valid_from TIMESTAMPTZ,
    valid_to TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (user_id, role_id, faculty_id, offering_id),
    CHECK (valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);
-- Bảng phiên đăng nhập
CREATE TABLE auth_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    refresh_token_hash CHAR(64) NOT NULL UNIQUE,
    family_id UUID NOT NULL DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    ip_address INET,
    user_agent TEXT,
    revoke_reason VARCHAR(120),
    CHECK (expires_at > created_at),
    CHECK (refresh_token_hash ~ '^[0-9a-fA-F]{64}$')
);
-- Bảng token xác thực
CREATE TABLE auth_action_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    token_hash CHAR(64) NOT NULL UNIQUE,
    purpose VARCHAR(30) NOT NULL CHECK (purpose IN ('RESET_PASSWORD','ACCOUNT_INVITE','VERIFY_EMAIL','CHANGE_EMAIL')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    requested_ip INET,
    CHECK (expires_at > created_at),
    CHECK (token_hash ~ '^[0-9a-fA-F]{64}$')
);
-- Bảng cài đặt người dùng
CREATE TABLE user_settings (
    user_id UUID PRIMARY KEY REFERENCES users(id),
    theme VARCHAR(15) NOT NULL DEFAULT 'SYSTEM' CHECK (theme IN ('SYSTEM','LIGHT','DARK')),
    preferred_language VARCHAR(10) NOT NULL DEFAULT 'vi',
    timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Ho_Chi_Minh',
    email_notifications BOOLEAN NOT NULL DEFAULT TRUE,
    security_notifications BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng lịch sử đăng nhập
CREATE TABLE files (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id UUID NOT NULL REFERENCES users(id),
    object_key TEXT NOT NULL UNIQUE,
    sha256 CHAR(64) NOT NULL CHECK (sha256 ~ '^[0-9a-fA-F]{64}$'),
    original_name TEXT,
    mime_type VARCHAR(150) NOT NULL,
    size_bytes BIGINT NOT NULL CHECK (size_bytes > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'QUARANTINED'
        CHECK (status IN ('QUARANTINED','SCANNING','READY','BLOCKED','FAILED','DELETED')),
    visibility VARCHAR(20) NOT NULL DEFAULT 'PRIVATE'
        CHECK (visibility IN ('PRIVATE','RESTRICTED','PUBLIC')),
    scanned_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE users ADD CONSTRAINT fk_users_avatar_file FOREIGN KEY (avatar_file_id) REFERENCES files(id);

-- ============================================================================
-- F.2. DOANH NGHIEP VA THUC TAP (12 TABLES)
-- ============================================================================
-- Bảng doanh nghiệp
CREATE TABLE enterprises (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tax_code VARCHAR(30) UNIQUE,
    legal_name VARCHAR(255) NOT NULL,
    address TEXT NOT NULL,
    email VARCHAR(250),
    phone VARCHAR(30),
    website TEXT,
    contact_person VARCHAR(200),
    verified_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng hợp tác doanh nghiệp
CREATE TABLE enterprise_partnerships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enterprise_id UUID NOT NULL REFERENCES enterprises(id),
    reference_no VARCHAR(80) NOT NULL,
    signed_at DATE,
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','PENDING','ACTIVE','SUSPENDED','EXPIRED','TERMINATED')),
    verified_by UUID REFERENCES users(id),
    verified_at TIMESTAMPTZ,
    document_file_id UUID REFERENCES files(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(enterprise_id, reference_no),
    CHECK (valid_to >= valid_from),
    CHECK (status <> 'ACTIVE' OR (verified_by IS NOT NULL AND verified_at IS NOT NULL))
);
-- Bảng thành viên doanh nghiệp
CREATE TABLE enterprise_members (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enterprise_id UUID NOT NULL REFERENCES enterprises(id),
    user_id UUID NOT NULL REFERENCES users(id),
    member_role VARCHAR(30) NOT NULL DEFAULT 'RECRUITER'
        CHECK (member_role IN ('ADMIN','RECRUITER','SUPERVISOR','VIEWER')),
    active BOOLEAN NOT NULL DEFAULT FALSE,
    invited_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(enterprise_id, user_id)
);
-- Bảng đăng tuyển thực tập
CREATE TABLE internship_postings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    partnership_id UUID NOT NULL REFERENCES enterprise_partnerships(id),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    requirements TEXT,
    position_name VARCHAR(200),
    location TEXT,
    work_mode VARCHAR(30),
    quota INT NOT NULL CHECK (quota > 0),
    due_at TIMESTAMPTZ NOT NULL,
    start_date DATE,
    end_date DATE,
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','PENDING_REVIEW','PUBLISHED','REJECTED','CLOSED','EXPIRED')),
    published_at TIMESTAMPTZ,
    moderated_by UUID REFERENCES users(id),
    moderation_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)
);
-- Bảng hồ sơ sinh viên
CREATE TABLE student_cvs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id UUID NOT NULL REFERENCES student_profiles(user_id),
    file_id UUID NOT NULL REFERENCES files(id),
    version INT NOT NULL CHECK (version > 0),
    visibility VARCHAR(20) NOT NULL DEFAULT 'PRIVATE'
        CHECK (visibility IN ('PRIVATE','APPLICATION_ONLY')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(student_id, version)
);
-- Bảng đăng ký thực tập
CREATE TABLE internship_applications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    posting_id UUID NOT NULL REFERENCES internship_postings(id),
    enrollment_id UUID NOT NULL REFERENCES course_enrollments(id),
    cv_id UUID NOT NULL REFERENCES student_cvs(id),
    cover_letter TEXT,
    status VARCHAR(25) NOT NULL DEFAULT 'APPLIED'
        CHECK (status IN ('APPLIED','IN_REVIEW','INTERVIEW','REJECTED','RESERVED','STUDENT_CONFIRMED','STUDENT_DECLINED','CONFIRMED_BY_FACULTY','EXPIRED','WITHDRAWN')),
    row_version INT NOT NULL DEFAULT 1 CHECK (row_version > 0),
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    reserved_until TIMESTAMPTZ,
    student_confirmed_at TIMESTAMPTZ,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(posting_id, enrollment_id),
    UNIQUE(id, enrollment_id),
    CHECK (status <> 'RESERVED' OR reserved_until IS NOT NULL)
);
-- Bảng hồ sơ ứng tuyển thực tập
CREATE TABLE external_company_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enrollment_id UUID NOT NULL REFERENCES course_enrollments(id),
    enterprise_id UUID NOT NULL REFERENCES enterprises(id),
    evidence_file_id UUID NOT NULL REFERENCES files(id),
    contact_name VARCHAR(200),
    contact_email VARCHAR(250),
    contact_phone VARCHAR(30),
    position_name VARCHAR(200),
    job_description TEXT,
    start_date DATE,
    end_date DATE,
    status VARCHAR(25) NOT NULL DEFAULT 'SUBMITTED'
        CHECK (status IN ('DRAFT','SUBMITTED','VERIFYING','CHANGES_REQUESTED','APPROVED','REJECTED','WITHDRAWN')),
    reviewed_by UUID REFERENCES users(id),
    reviewed_at TIMESTAMPTZ,
    decision_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(id, enrollment_id),
    CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)
);
-- Bảng các vị trí thực tập
CREATE TABLE internship_placements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enrollment_id UUID NOT NULL REFERENCES course_enrollments(id),
    enterprise_id UUID NOT NULL REFERENCES enterprises(id),
    source VARCHAR(15) NOT NULL CHECK (source IN ('PARTNER','EXTERNAL')),
    application_id UUID,
    request_id UUID,
    supervisor_name VARCHAR(200),
    supervisor_email VARCHAR(250),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    status VARCHAR(25) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','ACTIVE','COMPLETED','TRANSFERRED','CANCELLED','REJECTED')),
    faculty_approved_by UUID REFERENCES users(id),
    faculty_approved_at TIMESTAMPTZ,
    transfer_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (application_id, enrollment_id) REFERENCES internship_applications(id, enrollment_id),
    FOREIGN KEY (request_id, enrollment_id) REFERENCES external_company_requests(id, enrollment_id),
    CHECK (end_date >= start_date),
    CHECK ((source = 'PARTNER' AND application_id IS NOT NULL AND request_id IS NULL)
        OR (source = 'EXTERNAL' AND request_id IS NOT NULL AND application_id IS NULL))
);
-- Bảng các hồ sơ ứng tuyển thực tập
CREATE TABLE internship_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    placement_id UUID NOT NULL REFERENCES internship_placements(id),
    report_file_id UUID NOT NULL REFERENCES files(id),
    version INT NOT NULL DEFAULT 1 CHECK (version > 0),
    submitted_at TIMESTAMPTZ,
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','CHANGES_REQUESTED','VERIFIED','REJECTED')),
    review_note TEXT,
    reviewed_by UUID REFERENCES users(id),
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(placement_id, version)
);
-- Bảng các minh chứng thực tập
CREATE TABLE internship_evidences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID NOT NULL REFERENCES internship_submissions(id),
    file_id UUID REFERENCES files(id),
    url TEXT,
    evidence_type VARCHAR(30) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (file_id IS NOT NULL OR NULLIF(btrim(url), '') IS NOT NULL)
);
-- Bảng đánh giá doanh nghiệp về sinh viên thực tập
CREATE TABLE company_evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    placement_id UUID NOT NULL REFERENCES internship_placements(id),
    score NUMERIC(5,2) CHECK (score BETWEEN 0 AND 10),
    signed_file_id UUID NOT NULL REFERENCES files(id),
    evaluator_name VARCHAR(200),
    evaluator_notes TEXT,
    status VARCHAR(25) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','SUBMITTED','VERIFIED','CHANGES_REQUESTED','REJECTED')),
    verified_by UUID REFERENCES users(id),
    verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status <> 'VERIFIED' OR (score IS NOT NULL AND verified_by IS NOT NULL AND verified_at IS NOT NULL))
);
-- Bảng đánh giá điểm thực tập
CREATE TABLE internship_grades (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    placement_id UUID NOT NULL REFERENCES internship_placements(id),
    company_evaluation_id UUID REFERENCES company_evaluations(id),
    score NUMERIC(5,2) CHECK (score BETWEEN 0 AND 10),
    approver_id UUID REFERENCES users(id),
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','PENDING','APPROVED','REJECTED','SUPERSEDED')),
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status <> 'APPROVED' OR (score IS NOT NULL AND approver_id IS NOT NULL AND approved_at IS NOT NULL AND company_evaluation_id IS NOT NULL))
);

-- ============================================================================
-- F.3. DO AN / PHIEN BAN / PHAN BIEN (17 TABLES)
-- ============================================================================
-- Bảng đề tài đồ án
CREATE TABLE thesis_topics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    offering_id UUID NOT NULL REFERENCES course_offerings(id),
    title VARCHAR(300) NOT NULL,
    description TEXT,
    creator_id UUID NOT NULL REFERENCES users(id),
    scope TEXT,
    keywords TEXT,
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','AVAILABLE','RESERVED','APPROVED','CLOSED','ARCHIVED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(id, offering_id)
);
-- Bảng đề xuất đề tài
CREATE TABLE topic_proposals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enrollment_id UUID NOT NULL REFERENCES course_enrollments(id),
    advisor_id UUID REFERENCES staff_profiles(user_id),
    current_version_id UUID,
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','ADVISOR_APPROVED','CHANGES_REQUESTED','REJECTED','APPROVED','WITHDRAWN')),
    advisor_feedback TEXT,
    faculty_decision_by UUID REFERENCES users(id),
    faculty_decision_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng phiên bản đề xuất đề tài
CREATE TABLE topic_proposal_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id UUID NOT NULL REFERENCES topic_proposals(id),
    revision_no INT NOT NULL CHECK (revision_no > 0),
    proposed_title VARCHAR(300) NOT NULL,
    objectives TEXT NOT NULL,
    scope TEXT NOT NULL,
    features TEXT,
    technology_stack TEXT,
    docx_file_id UUID NOT NULL REFERENCES files(id),
    created_by UUID REFERENCES users(id),
    submitted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(proposal_id, revision_no),
    UNIQUE(proposal_id, id)
);
ALTER TABLE topic_proposals ADD CONSTRAINT fk_proposal_current_own_version
    FOREIGN KEY (id, current_version_id) REFERENCES topic_proposal_versions(proposal_id, id)
    DEFERRABLE INITIALLY IMMEDIATE;
-- Bảng phân công đề tài
CREATE TABLE thesis_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enrollment_id UUID NOT NULL,
    offering_id UUID NOT NULL,
    topic_id UUID NOT NULL,
    advisor_id UUID NOT NULL REFERENCES staff_profiles(user_id),
    status VARCHAR(25) NOT NULL DEFAULT 'ACTIVE'
        CHECK (status IN ('ACTIVE','COMPLETED','CHANGED','SUSPENDED','CANCELLED')),
    defense_eligibility VARCHAR(25)
        CHECK (defense_eligibility IN ('PENDING','READY','NOT_READY','SUSPENDED')),
    eligibility_reason TEXT,
    eligibility_decided_by UUID REFERENCES users(id),
    eligibility_decided_at TIMESTAMPTZ,
    start_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    end_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (enrollment_id, offering_id) REFERENCES course_enrollments(id, offering_id),
    FOREIGN KEY (topic_id, offering_id) REFERENCES thesis_topics(id, offering_id),
    CHECK (end_at IS NULL OR end_at >= start_at)
);
-- Bảng mốc thời gian
CREATE TABLE thesis_milestones (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL REFERENCES thesis_assignments(id),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    due_at TIMESTAMPTZ NOT NULL,
    completion NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (completion BETWEEN 0 AND 100),
    status VARCHAR(25) NOT NULL DEFAULT 'PLANNED',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng báo cáo tuần
CREATE TABLE weekly_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL REFERENCES thesis_assignments(id),
    week_no SMALLINT NOT NULL CHECK (week_no > 0),
    week_start DATE,
    week_end DATE,
    due_at TIMESTAMPTZ NOT NULL,
    current_version_id UUID,
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','REVIEWED','NEEDS_REVISION','CLOSED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(assignment_id, week_no),
    CHECK (week_end IS NULL OR week_start IS NULL OR week_end >= week_start)
);
-- Bảng phiên bản báo cáo tuần
CREATE TABLE weekly_report_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id UUID NOT NULL REFERENCES weekly_reports(id),
    revision_no INT NOT NULL CHECK (revision_no > 0),
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','WITHDRAWN')),
    completed_tasks TEXT NOT NULL DEFAULT '',
    issues TEXT NOT NULL DEFAULT '',
    next_plan TEXT NOT NULL DEFAULT '',
    progress_percent NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    submitted_at TIMESTAMPTZ,
    effective_due_at TIMESTAMPTZ NOT NULL,
    is_late BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(report_id, revision_no),
    UNIQUE(report_id, id),
    CHECK (status <> 'SUBMITTED' OR submitted_at IS NOT NULL)
);
ALTER TABLE weekly_reports ADD CONSTRAINT fk_weekly_report_current_own_version
    FOREIGN KEY (id, current_version_id) REFERENCES weekly_report_versions(report_id, id)
    DEFERRABLE INITIALLY IMMEDIATE;
-- Bảng minh chứng báo cáo tuần
CREATE TABLE weekly_report_evidences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_version_id UUID NOT NULL REFERENCES weekly_report_versions(id),
    file_id UUID REFERENCES files(id),
    github_url TEXT,
    branch VARCHAR(150),
    commit_sha VARCHAR(64),
    pull_request_url TEXT,
    evidence_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (file_id IS NOT NULL OR NULLIF(btrim(github_url), '') IS NOT NULL
           OR NULLIF(btrim(pull_request_url), '') IS NOT NULL)
);
-- Bảng đánh giá báo cáo tuần
CREATE TABLE weekly_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_version_id UUID NOT NULL REFERENCES weekly_report_versions(id),
    reviewer_id UUID NOT NULL REFERENCES staff_profiles(user_id),
    decision VARCHAR(25) NOT NULL CHECK (decision IN ('APPROVED','NEEDS_REVISION','REJECTED')),
    comment TEXT,
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(report_version_id, reviewer_id)
);
-- Bảng yêu cầu chỉnh sửa báo cáo tuần
CREATE TABLE revision_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id UUID NOT NULL REFERENCES weekly_reports(id),
    review_id UUID NOT NULL REFERENCES weekly_reviews(id),
    due_at TIMESTAMPTZ NOT NULL,
    status VARCHAR(25) NOT NULL DEFAULT 'OPEN'
        CHECK (status IN ('OPEN','RESOLVED','EXPIRED','CANCELLED')),
    resolved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng nộp báo cáo đồ án
CREATE TABLE thesis_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL UNIQUE REFERENCES thesis_assignments(id),
    current_version_id UUID,
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','CHANGES_REQUESTED','VERIFIED','REJECTED','CLOSED')),
    verified_by UUID REFERENCES users(id),
    verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng phiên bản nộp báo cáo đồ án
CREATE TABLE thesis_submission_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID NOT NULL REFERENCES thesis_submissions(id),
    revision_no INT NOT NULL CHECK (revision_no > 0),
    report_file_id UUID NOT NULL REFERENCES files(id),
    product_url TEXT,
    github_url TEXT,
    commit_sha VARCHAR(64),
    slide_file_id UUID REFERENCES files(id),
    submitted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(submission_id, revision_no),
    UNIQUE(submission_id, id)
);
ALTER TABLE thesis_submissions ADD CONSTRAINT fk_thesis_submission_current_own_version
    FOREIGN KEY (id, current_version_id) REFERENCES thesis_submission_versions(submission_id, id)
    DEFERRABLE INITIALLY IMMEDIATE;
-- Bảng đánh giá đồ án của giảng viên hướng dẫn
CREATE TABLE advisor_evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL REFERENCES thesis_assignments(id),
    evaluator_id UUID NOT NULL REFERENCES staff_profiles(user_id),
    score NUMERIC(5,2) CHECK (score BETWEEN 0 AND 10),
    rubric_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    defense_recommendation VARCHAR(25)
        CHECK (defense_recommendation IN ('READY','NOT_READY','NEEDS_REVISION')),
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','APPROVED','REJECTED')),
    submitted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(assignment_id, evaluator_id),
    CHECK (status NOT IN ('SUBMITTED','APPROVED') OR score IS NOT NULL)
);
-- Bảng phân công phản biện đồ án
CREATE TABLE reviewer_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL REFERENCES thesis_assignments(id),
    reviewer_id UUID NOT NULL REFERENCES staff_profiles(user_id),
    submission_version_id UUID NOT NULL REFERENCES thesis_submission_versions(id),
    status VARCHAR(25) NOT NULL DEFAULT 'ASSIGNED'
        CHECK (status IN ('ASSIGNED','IN_REVIEW','COMPLETED','CANCELLED')),
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(assignment_id, reviewer_id, submission_version_id)
);
-- Bảng đánh giá phản biện đồ án
CREATE TABLE reviewer_evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reviewer_assignment_id UUID NOT NULL REFERENCES reviewer_assignments(id),
    conclusion VARCHAR(25) NOT NULL CHECK (conclusion IN ('ACCEPT','REVISION_REQUIRED','NOT_READY')),
    comments TEXT NOT NULL,
    rubric_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    submitted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng điểm đồ án
CREATE TABLE thesis_grades (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL REFERENCES thesis_assignments(id),
    advisor_score NUMERIC(8,4) CHECK (advisor_score BETWEEN 0 AND 10),
    council_score NUMERIC(8,4) CHECK (council_score BETWEEN 0 AND 10),
    final_score NUMERIC(8,4) CHECK (final_score BETWEEN 0 AND 10),
    policy_version INT NOT NULL CHECK (policy_version > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'INCOMPLETE'
        CHECK (status IN ('INCOMPLETE','CALCULATED','APPROVED','SUPERSEDED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status <> 'CALCULATED' OR (advisor_score IS NOT NULL AND council_score IS NOT NULL AND final_score IS NOT NULL))
);
-- Bảng kiểm tra điều kiện đủ để tham gia bảo vệ đồ án
CREATE TABLE student_eligibility_checks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enrollment_id UUID REFERENCES course_enrollments(id),
    offering_id UUID NOT NULL REFERENCES course_offerings(id),
    student_id UUID NOT NULL REFERENCES student_profiles(user_id),
    source VARCHAR(20) NOT NULL DEFAULT 'IMPORT'
        CHECK (source IN ('IMPORT','MANUAL','SIS','OVERRIDE')),
    status VARCHAR(25) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','APPROVED','REJECTED','OVERRIDDEN')),
    reviewed_by UUID REFERENCES users(id),
    reviewed_at TIMESTAMPTZ,
    reason TEXT,
    evidence_file_id UUID REFERENCES files(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(offering_id, student_id),
    FOREIGN KEY (enrollment_id, offering_id) REFERENCES course_enrollments(id, offering_id),
    FOREIGN KEY (enrollment_id, student_id) REFERENCES course_enrollments(id, student_id),
    CHECK (status <> 'OVERRIDDEN' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND NULLIF(btrim(reason),'') IS NOT NULL))
);

-- ============================================================================
-- F.4. BAO VE / HOI DONG / KET QUA (9 TABLES)
-- ============================================================================
-- Bảng hộ đồng bảo vệ đồ án
CREATE TABLE defense_panels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    offering_id UUID NOT NULL REFERENCES course_offerings(id),
    name VARCHAR(180) NOT NULL,
    location TEXT,
    session_at TIMESTAMPTZ NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','CONFIRMED','IN_PROGRESS','CLOSED','CANCELLED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng thành viên hội đồng bảo vệ
CREATE TABLE panel_members (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    panel_id UUID NOT NULL REFERENCES defense_panels(id),
    staff_id UUID NOT NULL REFERENCES staff_profiles(user_id),
    role VARCHAR(25) NOT NULL CHECK (role IN ('CHAIR','SECRETARY','MEMBER')),
    required_flag BOOLEAN NOT NULL DEFAULT TRUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(panel_id, staff_id)
);
-- Bảng lịch bảo vệ đồ án
CREATE TABLE defense_schedules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    panel_id UUID NOT NULL REFERENCES defense_panels(id),
    assignment_id UUID NOT NULL REFERENCES thesis_assignments(id),
    start_at TIMESTAMPTZ NOT NULL,
    end_at TIMESTAMPTZ NOT NULL,
    room VARCHAR(120) NOT NULL,
    timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Ho_Chi_Minh',
    attempt_no SMALLINT NOT NULL DEFAULT 1 CHECK (attempt_no > 0),
    status VARCHAR(25) NOT NULL DEFAULT 'SCHEDULED'
        CHECK (status IN ('SCHEDULED','IN_PROGRESS','COMPLETED','CANCELLED','POSTPONED','ABSENT_EXCUSED','ABSENT_UNEXCUSED')),
    status_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_at > start_at)
);
-- Bảng điểm đánh giá của hội đồng
CREATE TABLE council_scores (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    schedule_id UUID NOT NULL REFERENCES defense_schedules(id),
    member_id UUID NOT NULL REFERENCES panel_members(id),
    final_score NUMERIC(5,2) CHECK (final_score BETWEEN 0 AND 10),
    notes TEXT,
    submitted_at TIMESTAMPTZ,
    status VARCHAR(25) NOT NULL DEFAULT 'DRAFT'
        CHECK (status IN ('DRAFT','SUBMITTED','CONFIRMED','VOIDED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(schedule_id, member_id),
    CHECK (status NOT IN ('SUBMITTED','CONFIRMED') OR (final_score IS NOT NULL AND submitted_at IS NOT NULL))
);
-- Bảng chi tiết điểm đánh giá của hội đồng
CREATE TABLE council_score_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    council_score_id UUID NOT NULL REFERENCES council_scores(id),
    criterion_code VARCHAR(40) NOT NULL,
    raw_score NUMERIC(5,2) NOT NULL CHECK (raw_score BETWEEN 0 AND 10),
    weight NUMERIC(5,4) NOT NULL CHECK (weight BETWEEN 0 AND 1),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(council_score_id, criterion_code)
);
-- Bảng biên bản bảo vệ đồ án
CREATE TABLE defense_minutes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    schedule_id UUID NOT NULL UNIQUE REFERENCES defense_schedules(id),
    created_by UUID NOT NULL REFERENCES users(id),
    signed_file_id UUID REFERENCES files(id),
    conclusion VARCHAR(30) NOT NULL
        CHECK (conclusion IN ('PASS','FAIL','NEEDS_REVISION','POSTPONED','PENDING')),
    attendance_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    notes TEXT,
    confirmed_at TIMESTAMPTZ,
    confirmed_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng điểm cuối cùng của sinh viên
CREATE TABLE final_grades (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enrollment_id UUID NOT NULL REFERENCES course_enrollments(id),
    policy_version INT NOT NULL CHECK (policy_version > 0),
    policy_snapshot JSONB NOT NULL,
    tt_score NUMERIC(8,4) CHECK (tt_score BETWEEN 0 AND 10),
    advisor_score NUMERIC(8,4) CHECK (advisor_score BETWEEN 0 AND 10),
    council_score NUMERIC(8,4) CHECK (council_score BETWEEN 0 AND 10),
    datn_score NUMERIC(8,4) CHECK (datn_score BETWEEN 0 AND 10),
    final_score NUMERIC(8,4) CHECK (final_score BETWEEN 0 AND 10),
    final_display_score NUMERIC(3,1) CHECK (final_display_score BETWEEN 0 AND 10),
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    version INT NOT NULL DEFAULT 1 CHECK (version > 0),
    grade_status VARCHAR(20) NOT NULL DEFAULT 'INCOMPLETE'
        CHECK (grade_status IN ('INCOMPLETE','CALCULATED','APPROVED','LOCKED','PUBLISHED')),
    calculated_at TIMESTAMPTZ,
    approved_by UUID REFERENCES users(id),
    approved_at TIMESTAMPTZ,
    locked_by UUID REFERENCES users(id),
    locked_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(enrollment_id, version),
    CHECK (jsonb_typeof(policy_snapshot) = 'object'),
    CHECK (grade_status NOT IN ('CALCULATED','APPROVED','LOCKED','PUBLISHED')
        OR (tt_score IS NOT NULL AND advisor_score IS NOT NULL AND council_score IS NOT NULL
            AND datn_score IS NOT NULL AND final_score IS NOT NULL AND final_display_score IS NOT NULL)),
    CHECK (grade_status NOT IN ('LOCKED','PUBLISHED') OR locked_at IS NOT NULL),
    CHECK (grade_status <> 'PUBLISHED' OR published_at IS NOT NULL)
);
-- Bảng khiếu nại điểm
CREATE TABLE grade_appeals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    enrollment_id UUID NOT NULL REFERENCES course_enrollments(id),
    grade_type VARCHAR(20) NOT NULL CHECK (grade_type IN ('INTERNSHIP','THESIS','FINAL')),
    reason TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'SUBMITTED'
        CHECK (status IN ('SUBMITTED','IN_REVIEW','ACCEPTED','REJECTED','CLOSED')),
    decision TEXT,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_by UUID REFERENCES users(id),
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng yêu cầu thay đổi điểm
CREATE TABLE grade_change_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    appeal_id UUID REFERENCES grade_appeals(id),
    enrollment_id UUID NOT NULL REFERENCES course_enrollments(id),
    old_grade_id UUID NOT NULL REFERENCES final_grades(id),
    new_grade_id UUID REFERENCES final_grades(id),
    reason TEXT NOT NULL,
    requested_by UUID NOT NULL REFERENCES users(id),
    approved_by UUID REFERENCES users(id),
    approved_at TIMESTAMPTZ,
    applied_at TIMESTAMPTZ,
    status VARCHAR(25) NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING','APPROVED','REJECTED','APPLIED','CANCELLED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status NOT IN ('APPROVED','APPLIED') OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)),
    CHECK (status <> 'APPLIED' OR (applied_at IS NOT NULL AND new_grade_id IS NOT NULL))
);

-- ============================================================================
-- F.5. SUPPORT TABLES: files above + the following 3 = 4 TABLES
-- ============================================================================
-- Bảng thông báo
CREATE TABLE notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recipient_id UUID NOT NULL REFERENCES users(id),
    type VARCHAR(60) NOT NULL,
    subject TEXT NOT NULL,
    payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    read_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng sự kiện phê duyệt
CREATE TABLE approval_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(60) NOT NULL,
    entity_id UUID NOT NULL,
    entity_version_id UUID,
    action VARCHAR(40) NOT NULL,
    actor_id UUID NOT NULL REFERENCES users(id),
    reason TEXT,
    before_json JSONB,
    after_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Bảng nhật ký 
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES users(id),
    entity VARCHAR(60) NOT NULL,
    entity_id UUID,
    action VARCHAR(60),
    before_json JSONB,
    after_json JSONB,
    ip INET,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- PARTIAL / UNIQUE / EXCLUSION CONSTRAINTS
-- ============================================================================
CREATE UNIQUE INDEX uq_active_enrollment ON course_enrollments(offering_id, student_id)
    WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX uq_active_placement ON internship_placements(enrollment_id)
    WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX uq_active_thesis_enrollment ON thesis_assignments(enrollment_id)
    WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX uq_active_thesis_topic_offering ON thesis_assignments(offering_id, topic_id)
    WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX uq_current_grade ON final_grades(enrollment_id)
    WHERE is_current = TRUE;
CREATE UNIQUE INDEX uq_active_chair_per_panel ON panel_members(panel_id)
    WHERE active AND role = 'CHAIR';
CREATE UNIQUE INDEX uq_active_secretary_per_panel ON panel_members(panel_id)
    WHERE active AND role = 'SECRETARY';
CREATE UNIQUE INDEX uq_approved_internship_grade ON internship_grades(placement_id)
    WHERE status = 'APPROVED';
CREATE UNIQUE INDEX uq_active_policy_by_offering ON grading_policies(offering_id)
    WHERE status = 'ACTIVE';
CREATE UNIQUE INDEX uq_active_defense_attempt ON defense_schedules(assignment_id,attempt_no)
    WHERE status IN ('SCHEDULED','IN_PROGRESS','COMPLETED');
CREATE UNIQUE INDEX uq_current_reviewer_per_assignment ON reviewer_assignments(assignment_id)
    WHERE status IN ('ASSIGNED','IN_REVIEW');

ALTER TABLE defense_schedules ADD CONSTRAINT ex_no_room_overlap
    EXCLUDE USING gist (room WITH =, tstzrange(start_at, end_at, '[)') WITH &&)
    WHERE (status IN ('SCHEDULED','IN_PROGRESS'));
ALTER TABLE defense_schedules ADD CONSTRAINT ex_no_student_defense_overlap
    EXCLUDE USING gist (assignment_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&)
    WHERE (status IN ('SCHEDULED','IN_PROGRESS'));

CREATE INDEX ix_application_status_post ON internship_applications(posting_id, status);
CREATE INDEX ix_application_reserved_until ON internship_applications(reserved_until)
    WHERE status = 'RESERVED';
CREATE INDEX ix_weekly_due_status ON weekly_reports(due_at, status);
CREATE INDEX ix_notifications_unread ON notifications(recipient_id, read_at);
CREATE INDEX ix_audit_entity_time ON audit_logs(entity,entity_id,created_at DESC);
CREATE INDEX ix_approval_entity_version ON approval_events(entity_type,entity_id,entity_version_id,created_at DESC);
CREATE INDEX ix_auth_sessions_live ON auth_sessions(user_id,revoked_at,expires_at);
CREATE INDEX ix_action_tokens_purpose_expire ON auth_action_tokens(user_id,purpose,expires_at)
    WHERE used_at IS NULL;
CREATE INDEX ix_panel_member_staff ON panel_members(staff_id) WHERE active;
CREATE INDEX ix_defense_schedule_time ON defense_schedules(start_at,end_at,status);
CREATE INDEX ix_final_grades_status ON final_grades(grade_status,created_at DESC);
CREATE INDEX ix_cv_student ON student_cvs(student_id,version DESC);
CREATE INDEX ix_postings_status_due ON internship_postings(status,due_at);
CREATE INDEX ix_placements_enterprise_status ON internship_placements(enterprise_id,status);

-- Every FK gets a supporting B-tree index. The identifier includes a short stable hash.
-- No role/authorization is inferred from presence of an FK; service must check row scope.
DO $auto_fk_indexes$
DECLARE r RECORD;
BEGIN
    FOR r IN
        SELECT con.conname, con.conrelid::regclass AS table_name,
               con.conrelid::oid AS table_oid,
               (SELECT string_agg(quote_ident(att.attname), ', ' ORDER BY cols.ordinality)
                  FROM unnest(con.conkey) WITH ORDINALITY AS cols(attnum, ordinality)
                  JOIN pg_attribute att ON att.attrelid = con.conrelid
                                       AND att.attnum = cols.attnum) AS cols_sql
          FROM pg_constraint con
         WHERE con.contype='f' AND con.connamespace='public'::regnamespace
    LOOP
        EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON %s (%s)',
            'ix_fk_' || substr(md5(r.table_name::text || '_' || r.conname),1,16),
            r.table_name, r.cols_sql);
    END LOOP;
END
$auto_fk_indexes$;

-- ============================================================================
-- AUTOMATIC updated_at + IMMUTABILITY / BUSINESS INVARIANTS
-- ============================================================================
CREATE FUNCTION trg_touch_updated_at() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END $$;

DO $touch$
DECLARE r RECORD;
BEGIN
    FOR r IN
        SELECT table_schema, table_name
          FROM information_schema.columns
         WHERE table_schema = 'public' AND column_name = 'updated_at'
    LOOP
        EXECUTE format('CREATE TRIGGER trg_touch_updated_at BEFORE UPDATE ON %I.%I '
            || 'FOR EACH ROW EXECUTE FUNCTION trg_touch_updated_at()',
            r.table_schema, r.table_name);
    END LOOP;
END
$touch$;

CREATE FUNCTION trg_prevent_submitted_version_change() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.submitted_at IS NOT NULL THEN
            RAISE EXCEPTION 'Submitted version is immutable: %.%', TG_TABLE_NAME, OLD.id
                USING ERRCODE = '23514';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.submitted_at IS NOT NULL THEN
        RAISE EXCEPTION 'Submitted version is immutable: %.%', TG_TABLE_NAME, OLD.id
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER trg_immutable_topic_version
    BEFORE UPDATE OR DELETE ON topic_proposal_versions
    FOR EACH ROW EXECUTE FUNCTION trg_prevent_submitted_version_change();
CREATE TRIGGER trg_immutable_week_version
    BEFORE UPDATE OR DELETE ON weekly_report_versions
    FOR EACH ROW EXECUTE FUNCTION trg_prevent_submitted_version_change();
CREATE TRIGGER trg_immutable_thesis_version
    BEFORE UPDATE OR DELETE ON thesis_submission_versions
    FOR EACH ROW EXECUTE FUNCTION trg_prevent_submitted_version_change();

CREATE FUNCTION trg_append_only_record() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Append-only table % cannot be updated/deleted', TG_TABLE_NAME
        USING ERRCODE = '23514';
END $$;
CREATE TRIGGER trg_append_only_approvals
    BEFORE UPDATE OR DELETE ON approval_events
    FOR EACH ROW EXECUTE FUNCTION trg_append_only_record();
CREATE TRIGGER trg_append_only_audit
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION trg_append_only_record();

-- A new ACTIVE enrollment requires an approved eligibility decision.
CREATE FUNCTION trg_check_active_enrollment_eligibility() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'ACTIVE' THEN
        IF TG_OP = 'UPDATE' THEN
            IF OLD.status = 'ACTIVE' THEN RETURN NEW; END IF;
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM student_eligibility_checks e
             WHERE e.offering_id = NEW.offering_id AND e.student_id = NEW.student_id
               AND e.status IN ('APPROVED','OVERRIDDEN')
        ) THEN
            RAISE EXCEPTION 'Eligibility must be APPROVED/OVERRIDDEN before enrollment ACTIVE'
                USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_active_enrollment_eligibility
    BEFORE INSERT OR UPDATE OF status ON course_enrollments
    FOR EACH ROW EXECUTE FUNCTION trg_check_active_enrollment_eligibility();

-- Publishing must be moderated and partnership must still be valid at that time.
CREATE FUNCTION trg_check_posting_publish() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE p enterprise_partnerships%ROWTYPE;
BEGIN
    IF NEW.status = 'PUBLISHED' THEN
        IF TG_OP = 'UPDATE' THEN
            IF OLD.status = 'PUBLISHED' THEN RETURN NEW; END IF;
        END IF;
        SELECT * INTO p FROM enterprise_partnerships WHERE id = NEW.partnership_id FOR SHARE;
        IF NOT FOUND OR p.status <> 'ACTIVE' OR CURRENT_DATE NOT BETWEEN p.valid_from AND p.valid_to
           OR NEW.moderated_by IS NULL THEN
            RAISE EXCEPTION 'Cannot publish without active partnership and moderation'
                USING ERRCODE = '23514';
        END IF;
        NEW.published_at := COALESCE(NEW.published_at, now());
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_posting_publish
    BEFORE INSERT OR UPDATE OF status ON internship_postings
    FOR EACH ROW EXECUTE FUNCTION trg_check_posting_publish();

-- CV must belong to applicant, and application can start only on published posting.
CREATE FUNCTION trg_check_application_owner() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE owner_id UUID;
BEGIN
    SELECT e.student_id INTO owner_id FROM course_enrollments e WHERE e.id = NEW.enrollment_id;
    IF NOT EXISTS (SELECT 1 FROM student_cvs cv WHERE cv.id = NEW.cv_id AND cv.student_id = owner_id) THEN
        RAISE EXCEPTION 'CV does not belong to the enrollment student' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'INSERT' AND NOT EXISTS (
        SELECT 1 FROM internship_postings p WHERE p.id = NEW.posting_id
            AND p.status = 'PUBLISHED' AND p.due_at >= now()
    ) THEN
        RAISE EXCEPTION 'Posting not open for applications' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_application_cv_owner
    BEFORE INSERT OR UPDATE OF cv_id, enrollment_id, posting_id ON internship_applications
    FOR EACH ROW EXECUTE FUNCTION trg_check_application_owner();

-- PARTNER and EXTERNAL placements require a distinct validated source decision.
CREATE FUNCTION trg_check_active_placement_source() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'ACTIVE' THEN
        IF NEW.faculty_approved_by IS NULL OR NEW.faculty_approved_at IS NULL THEN
            RAISE EXCEPTION 'Faculty approval required for active placement' USING ERRCODE = '23514';
        END IF;
        IF NEW.source = 'PARTNER' AND NOT EXISTS (
            SELECT 1 FROM internship_applications a
              JOIN internship_postings p ON p.id = a.posting_id
              JOIN enterprise_partnerships ep ON ep.id = p.partnership_id
             WHERE a.id = NEW.application_id AND a.enrollment_id = NEW.enrollment_id
               AND ep.enterprise_id = NEW.enterprise_id
               AND a.status = 'CONFIRMED_BY_FACULTY'
        ) THEN
            RAISE EXCEPTION 'Invalid partner acceptance, enterprise or enrollment' USING ERRCODE = '23514';
        END IF;
        IF NEW.source = 'EXTERNAL' AND NOT EXISTS (
            SELECT 1 FROM external_company_requests r
             WHERE r.id = NEW.request_id AND r.enrollment_id = NEW.enrollment_id
               AND r.enterprise_id = NEW.enterprise_id AND r.status = 'APPROVED'
        ) THEN
            RAISE EXCEPTION 'External company request not approved' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_active_placement_source
    BEFORE INSERT OR UPDATE ON internship_placements
    FOR EACH ROW EXECUTE FUNCTION trg_check_active_placement_source();

-- University may approve internship mark only from verified company evaluation.
CREATE FUNCTION trg_check_internship_grade_source() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status = 'APPROVED' AND NOT EXISTS (
        SELECT 1 FROM company_evaluations e
         WHERE e.id = NEW.company_evaluation_id
           AND e.placement_id = NEW.placement_id AND e.status = 'VERIFIED'
    ) THEN
        RAISE EXCEPTION 'Company evaluation must be VERIFIED before internship grade approval'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_internship_grade_source
    BEFORE INSERT OR UPDATE ON internship_grades
    FOR EACH ROW EXECUTE FUNCTION trg_check_internship_grade_source();


-- Reviews are allowed only by the actual advisor on the current submitted revision.
CREATE FUNCTION trg_check_weekly_review_scope() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE current_id UUID; assigned_advisor UUID; version_status VARCHAR(25);
BEGIN
    SELECT wr.current_version_id, a.advisor_id, rv.status
      INTO current_id, assigned_advisor, version_status
      FROM weekly_report_versions rv
      JOIN weekly_reports wr ON wr.id = rv.report_id
      JOIN thesis_assignments a ON a.id = wr.assignment_id
     WHERE rv.id = NEW.report_version_id;
    IF current_id IS DISTINCT FROM NEW.report_version_id
       OR assigned_advisor IS DISTINCT FROM NEW.reviewer_id
       OR version_status <> 'SUBMITTED' THEN
        RAISE EXCEPTION 'Only assigned advisor may review current submitted version'
           USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_weekly_review_scope
    BEFORE INSERT OR UPDATE OF report_version_id, reviewer_id ON weekly_reviews
    FOR EACH ROW EXECUTE FUNCTION trg_check_weekly_review_scope();

CREATE FUNCTION trg_check_independent_reviewer() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE a thesis_assignments%ROWTYPE;
BEGIN
    SELECT * INTO a FROM thesis_assignments WHERE id = NEW.assignment_id;
    IF NOT FOUND OR NEW.reviewer_id = a.advisor_id THEN
        RAISE EXCEPTION 'Reviewer must differ from assigned advisor' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM thesis_submission_versions v
          JOIN thesis_submissions s ON s.id = v.submission_id
         WHERE v.id = NEW.submission_version_id AND s.assignment_id = NEW.assignment_id
    ) THEN
        RAISE EXCEPTION 'Reviewer submission version belongs to different assignment'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_independent_reviewer
    BEFORE INSERT OR UPDATE OF reviewer_id, submission_version_id, assignment_id ON reviewer_assignments
    FOR EACH ROW EXECUTE FUNCTION trg_check_independent_reviewer();

CREATE FUNCTION trg_check_advisor_evaluation() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM thesis_assignments a WHERE a.id = NEW.assignment_id
                                             AND a.advisor_id = NEW.evaluator_id
    ) THEN
        RAISE EXCEPTION 'Only assigned advisor can grade this assignment' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_advisor_eval_actor
    BEFORE INSERT OR UPDATE OF evaluator_id, assignment_id ON advisor_evaluations
    FOR EACH ROW EXECUTE FUNCTION trg_check_advisor_evaluation();

CREATE FUNCTION trg_check_defense_panel_offering() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM thesis_assignments a JOIN defense_panels p ON p.id=NEW.panel_id
         WHERE a.id=NEW.assignment_id AND a.offering_id=p.offering_id
    ) THEN
        RAISE EXCEPTION 'Defense panel and thesis assignment must belong to same offering'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status IN ('SCHEDULED','IN_PROGRESS') AND NOT EXISTS (
        SELECT 1 FROM thesis_assignments a WHERE a.id=NEW.assignment_id
          AND a.defense_eligibility = 'READY'
    ) THEN
        RAISE EXCEPTION 'Thesis must be READY before defense scheduling' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_defense_offering
    BEFORE INSERT OR UPDATE OF panel_id, assignment_id, status ON defense_schedules
    FOR EACH ROW EXECUTE FUNCTION trg_check_defense_panel_offering();

CREATE FUNCTION trg_check_council_member_panel() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM defense_schedules s JOIN panel_members m ON m.panel_id=s.panel_id
         WHERE s.id = NEW.schedule_id AND m.id = NEW.member_id
    ) THEN
        RAISE EXCEPTION 'Council score member is outside defense panel' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_council_panel_member
    BEFORE INSERT OR UPDATE OF schedule_id, member_id ON council_scores
    FOR EACH ROW EXECUTE FUNCTION trg_check_council_member_panel();

-- LOCKED / PUBLISHED grade contents cannot be altered. Only publication metadata
-- and deactivation of old version are allowed; grade correction inserts new row.
CREATE FUNCTION trg_guard_final_grade() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.grade_status IN ('LOCKED','PUBLISHED') AND NEW.locked_at IS NULL THEN
            RAISE EXCEPTION 'Cannot insert locked grade without lock time' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    IF OLD.grade_status IN ('LOCKED','PUBLISHED') THEN
        IF (to_jsonb(NEW) - ARRAY['updated_at','grade_status','published_at','is_current'])
             IS DISTINCT FROM
           (to_jsonb(OLD) - ARRAY['updated_at','grade_status','published_at','is_current']) THEN
            RAISE EXCEPTION 'Locked grade version immutable; create a new grade version'
                USING ERRCODE = '23514';
        END IF;
        IF NEW.grade_status IS DISTINCT FROM OLD.grade_status
           AND NOT (OLD.grade_status = 'LOCKED' AND NEW.grade_status = 'PUBLISHED') THEN
            RAISE EXCEPTION 'Only LOCKED -> PUBLISHED transition is allowed'
                USING ERRCODE = '23514';
        END IF;
        IF OLD.grade_status = 'PUBLISHED' AND NEW.published_at IS DISTINCT FROM OLD.published_at THEN
            RAISE EXCEPTION 'Publication timestamp immutable' USING ERRCODE = '23514';
        END IF;
        IF OLD.is_current = FALSE AND NEW.is_current = TRUE THEN
            RAISE EXCEPTION 'Old locked grade cannot become current again' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF NEW.grade_status = 'PUBLISHED' AND OLD.grade_status <> 'PUBLISHED'
       AND OLD.grade_status <> 'LOCKED' THEN
        RAISE EXCEPTION 'Grade must be LOCKED before publication' USING ERRCODE = '23514';
    END IF;
    IF NEW.grade_status = 'LOCKED' AND OLD.grade_status NOT IN ('APPROVED','LOCKED') THEN
        RAISE EXCEPTION 'Grade must be APPROVED before locking' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_final_grade_guard
    BEFORE INSERT OR UPDATE ON final_grades
    FOR EACH ROW EXECUTE FUNCTION trg_guard_final_grade();

-- Every attached file must have finished its security scan before being linked.
-- Additional download-scope checks are always performed by the API.
CREATE FUNCTION trg_require_ready_file() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE col_name TEXT; file_uuid UUID;
BEGIN
    FOR i IN 0..TG_NARGS-1 LOOP
        col_name := TG_ARGV[i];
        file_uuid := NULLIF(to_jsonb(NEW)->>col_name,'')::uuid;
        IF file_uuid IS NOT NULL AND NOT EXISTS
            (SELECT 1 FROM files f WHERE f.id = file_uuid AND f.status = 'READY') THEN
            RAISE EXCEPTION 'Attached file % must have READY status', col_name
                USING ERRCODE = '23514';
        END IF;
    END LOOP;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_cv_file_ready BEFORE INSERT OR UPDATE OF file_id ON student_cvs
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('file_id');
CREATE TRIGGER trg_external_evidence_ready BEFORE INSERT OR UPDATE OF evidence_file_id ON external_company_requests
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('evidence_file_id');
CREATE TRIGGER trg_internship_report_ready BEFORE INSERT OR UPDATE OF report_file_id ON internship_submissions
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('report_file_id');
CREATE TRIGGER trg_internship_evidence_ready BEFORE INSERT OR UPDATE OF file_id ON internship_evidences
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('file_id');
CREATE TRIGGER trg_company_signed_file_ready BEFORE INSERT OR UPDATE OF signed_file_id ON company_evaluations
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('signed_file_id');
CREATE TRIGGER trg_topic_docx_ready BEFORE INSERT OR UPDATE OF docx_file_id ON topic_proposal_versions
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('docx_file_id');
CREATE TRIGGER trg_weekly_evidence_ready BEFORE INSERT OR UPDATE OF file_id ON weekly_report_evidences
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('file_id');
CREATE TRIGGER trg_thesis_submission_ready BEFORE INSERT OR UPDATE OF report_file_id,slide_file_id ON thesis_submission_versions
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('report_file_id','slide_file_id');
CREATE TRIGGER trg_defense_minutes_file_ready BEFORE INSERT OR UPDATE OF signed_file_id ON defense_minutes
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('signed_file_id');
CREATE TRIGGER trg_user_avatar_ready BEFORE INSERT OR UPDATE OF avatar_file_id ON users
    FOR EACH ROW EXECUTE FUNCTION trg_require_ready_file('avatar_file_id');

-- Seed ROLE catalog (without credentials / personal data)
INSERT INTO roles(code,name,description) VALUES
 ('ADMIN','Quản trị hệ thống','Quản lý cấu hình, tài khoản và nhật ký'),
 ('TRAINING','Phòng đào tạo / khảo thí','Quản lý đợt, chính sách, điểm và phúc khảo'),
 ('FACULTY','Quản lý khoa','Duyệt hồ sơ và phân công trong khoa'),
 ('ADVISOR','Giảng viên hướng dẫn','Hướng dẫn và chấm quá trình đồ án'),
 ('REVIEWER','Giảng viên phản biện','Phản biện độc lập theo phân công'),
 ('PANEL','Thành viên hội đồng','Đánh giá phiên bảo vệ'),
 ('STUDENT','Sinh viên','Thực tập và đồ án theo đợt'),
 ('ENTERPRISE','Đại diện doanh nghiệp','Tuyển thực tập sinh của DN liên kết')
ON CONFLICT (code) DO NOTHING;

COMMIT;
