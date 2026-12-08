CREATE SCHEMA ai;
CREATE DOMAIN ai.sha256 AS text CHECK (VALUE ~ '^[a-f0-9]{64}$');
CREATE TYPE ai.scope AS ENUM ('ACTIVE_WITHIN_OFFERING', 'CORPUS_HISTORICAL');

CREATE TABLE ai.targets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    target_type text NOT NULL CHECK (target_type IN ('DRAFT', 'SUBMISSION_VERSION')),
    assignment_id uuid NOT NULL REFERENCES public.thesis_assignments(id),
    submission_version_id uuid UNIQUE REFERENCES public.thesis_submission_versions(id),
    file_id uuid NOT NULL REFERENCES public.files(id),
    owner_id uuid NOT NULL REFERENCES public.users(id),
    faculty_id uuid NOT NULL REFERENCES public.faculties(id),
    offering_id uuid NOT NULL REFERENCES public.course_offerings(id),
    checksum ai.sha256 NOT NULL,
    processing_basis text NOT NULL CHECK (btrim(processing_basis) <> ''),
    policy_revision text NOT NULL CHECK (btrim(policy_revision) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL CHECK (expires_at > created_at),
    CHECK ((target_type = 'DRAFT') = (submission_version_id IS NULL))
);

CREATE FUNCTION ai.check_target() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.thesis_assignments a JOIN public.course_offerings o ON o.id=a.offering_id
        JOIN public.course_enrollments e ON (e.id,e.offering_id)=(a.enrollment_id,a.offering_id)
        JOIN public.files f ON f.id=NEW.file_id AND f.owner_id=e.student_id
        WHERE a.id=NEW.assignment_id AND o.id=NEW.offering_id AND o.faculty_id=NEW.faculty_id
          AND e.student_id=NEW.owner_id AND f.sha256=NEW.checksum
          AND f.status='READY' AND f.scanned_at IS NOT NULL
          AND f.mime_type IN ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document')
          AND (NEW.target_type='DRAFT' OR EXISTS (
              SELECT 1 FROM public.thesis_submission_versions v
              JOIN public.thesis_submissions s ON s.id=v.submission_id
              WHERE v.id=NEW.submission_version_id AND s.assignment_id=a.id AND v.report_file_id=f.id))
        FOR SHARE OF f
    ) THEN
        RAISE EXCEPTION 'Invalid AI target references' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION ai.reject_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Immutable AI row' USING ERRCODE='23514';
END $$;

CREATE TRIGGER targets_check BEFORE INSERT ON ai.targets
    FOR EACH ROW EXECUTE FUNCTION ai.check_target();
CREATE TRIGGER targets_immutable BEFORE UPDATE ON ai.targets
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

CREATE TABLE ai.corpus_revisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    scope ai.scope NOT NULL,
    faculty_id uuid NOT NULL REFERENCES public.faculties(id),
    offering_id uuid REFERENCES public.course_offerings(id),
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE NULLS NOT DISTINCT (scope,faculty_id,offering_id),
    CHECK ((scope='ACTIVE_WITHIN_OFFERING') = (offering_id IS NOT NULL))
);

CREATE FUNCTION ai.check_scope() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='UPDATE' AND ((NEW.scope,NEW.faculty_id,NEW.offering_id,NEW.id,NEW.created_at)
        IS DISTINCT FROM (OLD.scope,OLD.faculty_id,OLD.offering_id,OLD.id,OLD.created_at)
        OR NEW.revision < OLD.revision) THEN
        RAISE EXCEPTION 'Invalid AI scope update' USING ERRCODE='23514';
    END IF;
    IF NEW.offering_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.course_offerings WHERE id=NEW.offering_id AND faculty_id=NEW.faculty_id
    ) THEN
        RAISE EXCEPTION 'Invalid AI scope offering' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER revisions_check BEFORE INSERT OR UPDATE ON ai.corpus_revisions
    FOR EACH ROW EXECUTE FUNCTION ai.check_scope();

CREATE TABLE ai.documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_type text NOT NULL CHECK (source_type IN ('SUBMISSION_VERSION','CORPUS_SEED')),
    target_id uuid REFERENCES ai.targets(id),
    seed_file_id uuid REFERENCES public.files(id),
    assignment_id uuid REFERENCES public.thesis_assignments(id),
    scope_id uuid NOT NULL REFERENCES ai.corpus_revisions(id),
    checksum ai.sha256 NOT NULL,
    processing_basis text NOT NULL CHECK (btrim(processing_basis) <> ''),
    policy_revision text NOT NULL CHECK (btrim(policy_revision) <> ''),
    evidence_ref text NOT NULL CHECK (btrim(evidence_ref) <> ''),
    confidentiality text NOT NULL CHECK (confidentiality IN ('INTERNAL','RESTRICTED')),
    index_status text NOT NULL DEFAULT 'PENDING'
        CHECK (index_status IN ('PENDING','INDEXING','READY','PARTIAL','FAILED','REVOKED')),
    published_revision bigint,
    staged_revision bigint,
    active boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL CHECK (expires_at > created_at),
    revoked_at timestamptz,
    UNIQUE (target_id,scope_id),
    UNIQUE (seed_file_id,scope_id),
    CHECK ((source_type='SUBMISSION_VERSION' AND target_id IS NOT NULL AND seed_file_id IS NULL AND assignment_id IS NOT NULL)
        OR (source_type='CORPUS_SEED' AND target_id IS NULL AND seed_file_id IS NOT NULL AND assignment_id IS NULL)),
    CHECK (NOT active OR (index_status='READY' AND published_revision IS NOT NULL)),
    CHECK (index_status <> 'INDEXING' OR staged_revision IS NOT NULL),
    CHECK (staged_revision IS NULL OR published_revision IS NULL OR staged_revision>published_revision),
    CHECK ((index_status='REVOKED') = (revoked_at IS NOT NULL))
);
CREATE UNIQUE INDEX one_active_version ON ai.documents(scope_id,assignment_id)
    WHERE active AND assignment_id IS NOT NULL;
CREATE INDEX active_scope_expiry ON ai.documents(scope_id,expires_at) WHERE active;
CREATE INDEX pending_scope_status ON ai.documents(scope_id,index_status,expires_at);
CREATE INDEX document_file_checksum ON ai.documents(checksum);

CREATE TABLE ai.document_index_revisions (
    document_id uuid NOT NULL REFERENCES ai.documents(id),
    index_revision bigint NOT NULL CHECK (index_revision > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id,index_revision)
);
ALTER TABLE ai.documents ADD FOREIGN KEY (id,published_revision)
    REFERENCES ai.document_index_revisions(document_id,index_revision);
ALTER TABLE ai.documents ADD FOREIGN KEY (id,staged_revision)
    REFERENCES ai.document_index_revisions(document_id,index_revision);

CREATE FUNCTION ai.check_document() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF (to_jsonb(NEW) - ARRAY['index_status','published_revision','staged_revision','active','revoked_at'])
            IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['index_status','published_revision','staged_revision','active','revoked_at'])
            OR OLD.index_status='REVOKED'
            OR NEW.published_revision < OLD.published_revision
            OR (OLD.published_revision IS NOT NULL AND NEW.published_revision IS NULL) THEN
            RAISE EXCEPTION 'Invalid AI source transition' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.target_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM ai.targets t JOIN ai.corpus_revisions s ON s.id=NEW.scope_id
        WHERE t.id=NEW.target_id AND t.target_type='SUBMISSION_VERSION'
          AND t.assignment_id=NEW.assignment_id AND t.checksum=NEW.checksum
          AND t.faculty_id=s.faculty_id AND (s.offering_id IS NULL OR t.offering_id=s.offering_id)
          AND NEW.expires_at <= t.expires_at
    ) THEN
        RAISE EXCEPTION 'Invalid AI source target' USING ERRCODE='23514';
    END IF;
    IF NEW.seed_file_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.files f WHERE f.id=NEW.seed_file_id AND f.sha256=NEW.checksum
          AND f.status='READY' AND f.scanned_at IS NOT NULL
          AND f.mime_type IN ('application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        FOR SHARE OF f
    ) THEN
        RAISE EXCEPTION 'Invalid AI seed file' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER documents_check BEFORE INSERT OR UPDATE ON ai.documents
    FOR EACH ROW EXECUTE FUNCTION ai.check_document();

CREATE TABLE ai.document_chunks (
    document_id uuid NOT NULL,
    index_revision bigint NOT NULL,
    chunk_index integer NOT NULL CHECK (chunk_index >= 0),
    block_id text NOT NULL CHECK (btrim(block_id) <> ''),
    page integer CHECK (page > 0),
    token_start integer NOT NULL CHECK (token_start >= 0),
    token_end integer NOT NULL CHECK (token_end > token_start),
    char_start integer NOT NULL CHECK (char_start >= 0),
    char_end integer NOT NULL CHECK (char_end > char_start),
    token_count integer GENERATED ALWAYS AS (token_end-token_start) STORED,
    original_text text NOT NULL CHECK (original_text <> ''),
    normalized_text text NOT NULL CHECK (normalized_text <> ''),
    unaccented_text text NOT NULL CHECK (unaccented_text <> ''),
    token_mapping jsonb NOT NULL CHECK (jsonb_typeof(token_mapping)='array'),
    fingerprints bigint[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document_id,index_revision,chunk_index),
    FOREIGN KEY (document_id,index_revision) REFERENCES ai.document_index_revisions(document_id,index_revision),
    CHECK (jsonb_array_length(token_mapping)=token_count AND char_length(original_text)=char_end-char_start)
);
CREATE INDEX chunk_fingerprint_lookup ON ai.document_chunks USING gin(fingerprints);
CREATE TRIGGER chunks_immutable BEFORE UPDATE ON ai.document_chunks
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

CREATE TABLE ai.corpus_snapshots (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    target_id uuid NOT NULL REFERENCES ai.targets(id),
    active_scope_id uuid NOT NULL REFERENCES ai.corpus_revisions(id),
    historical_scope_id uuid NOT NULL REFERENCES ai.corpus_revisions(id),
    active_revision bigint NOT NULL CHECK (active_revision >= 0),
    historical_revision bigint NOT NULL CHECK (historical_revision >= 0),
    config_hash ai.sha256 NOT NULL,
    policy_revision text NOT NULL,
    eligible_count integer NOT NULL CHECK (eligible_count >= 0),
    pending_count integer NOT NULL CHECK (pending_count >= 0),
    failed_count integer NOT NULL CHECK (failed_count >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL CHECK (expires_at > created_at),
    UNIQUE (id,target_id)
);
CREATE TRIGGER snapshots_immutable BEFORE UPDATE ON ai.corpus_snapshots
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

CREATE TABLE ai.snapshot_members (
    snapshot_id uuid NOT NULL REFERENCES ai.corpus_snapshots(id),
    document_id uuid NOT NULL,
    index_revision bigint NOT NULL,
    checksum ai.sha256 NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (snapshot_id,document_id),
    UNIQUE (snapshot_id,document_id,index_revision),
    FOREIGN KEY (document_id,index_revision) REFERENCES ai.document_index_revisions(document_id,index_revision)
);
CREATE INDEX member_source ON ai.snapshot_members(document_id,index_revision);
CREATE TRIGGER members_immutable BEFORE UPDATE ON ai.snapshot_members
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

CREATE TABLE ai.audit_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id uuid NOT NULL REFERENCES public.users(id),
    object_id uuid NOT NULL,
    scope_id uuid REFERENCES ai.corpus_revisions(id),
    action text NOT NULL CHECK (action IN ('SOURCE_ADDED','SOURCE_PUBLISHED','SOURCE_REVOKED','SOURCE_EXPIRED','INDEX_FAILED')),
    reason_code text NOT NULL CHECK (reason_code ~ '^[A-Z0-9_]{1,64}$'),
    request_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_object_history ON ai.audit_events(object_id,created_at);
CREATE TRIGGER events_immutable BEFORE UPDATE ON ai.audit_events
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();


CREATE TABLE ai.jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    job_type text NOT NULL CHECK (job_type IN ('INDEX_DOCUMENT','CHECK_SIMILARITY')),
    target_id uuid REFERENCES ai.targets(id),
    document_id uuid REFERENCES ai.documents(id),
    index_revision bigint,
    generation bigint CHECK (generation > 0),
    trigger_kind text NOT NULL CHECK (trigger_kind IN ('AUTO','DRAFT','RECHECK','RECONCILE','INDEX')),
    checksum ai.sha256 NOT NULL,
    config_hash ai.sha256 NOT NULL,
    profile text NOT NULL CHECK (profile <> ''),
    requested_by uuid REFERENCES public.users(id),
    depends_on uuid REFERENCES ai.jobs(id),
    idempotency_key text UNIQUE,
    payload_hash ai.sha256,
    status text NOT NULL DEFAULT 'QUEUED'
        CHECK (status IN ('QUEUED','RUNNING','SUCCEEDED','PARTIAL','FAILED','CANCELLED')),
    priority integer NOT NULL DEFAULT 0,
    attempts integer NOT NULL DEFAULT 0,
    max_attempts integer NOT NULL DEFAULT 3 CHECK (max_attempts > 0),
    lease_token uuid,
    lease_owner text,
    lease_expires_at timestamptz,
    heartbeat_at timestamptz,
    next_run_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    error_code text CHECK (error_code ~ '^[A-Z0-9_]{1,64}$'),
    UNIQUE (target_id,generation),
    UNIQUE (id,target_id,generation),
    UNIQUE (document_id,index_revision),
    FOREIGN KEY (document_id,index_revision) REFERENCES ai.document_index_revisions(document_id,index_revision),
    CHECK (depends_on IS NULL OR (depends_on <> id AND job_type='CHECK_SIMILARITY')),
    CHECK ((idempotency_key IS NULL) = (payload_hash IS NULL)),
    CHECK (attempts BETWEEN 0 AND max_attempts),
    CHECK (status <> 'RUNNING' OR attempts > 0),
    CHECK ((status='RUNNING') = (lease_token IS NOT NULL)
       AND (status='RUNNING') = (lease_owner IS NOT NULL)
       AND (status='RUNNING') = (lease_expires_at IS NOT NULL)
       AND (status='RUNNING') = (heartbeat_at IS NOT NULL)),
    CHECK ((status IN ('SUCCEEDED','PARTIAL','FAILED','CANCELLED')) = (finished_at IS NOT NULL)),
    CHECK ((job_type='INDEX_DOCUMENT' AND trigger_kind='INDEX' AND document_id IS NOT NULL
            AND index_revision IS NOT NULL AND target_id IS NULL AND generation IS NULL)
       OR (job_type='CHECK_SIMILARITY' AND trigger_kind<>'INDEX' AND document_id IS NULL
            AND index_revision IS NULL AND target_id IS NOT NULL AND generation IS NOT NULL))
);
CREATE UNIQUE INDEX one_initial_check ON ai.jobs(target_id,config_hash) WHERE trigger_kind='AUTO';
CREATE INDEX job_claim ON ai.jobs(priority DESC,next_run_at,id) WHERE status='QUEUED';
CREATE INDEX expired_lease ON ai.jobs(lease_expires_at) WHERE status='RUNNING';
CREATE INDEX job_dependencies ON ai.jobs(depends_on) WHERE depends_on IS NOT NULL;

CREATE TABLE ai.precheck_quota (
    assignment_id uuid NOT NULL REFERENCES public.thesis_assignments(id),
    owner_id uuid NOT NULL REFERENCES public.users(id),
    attempt_limit integer NOT NULL DEFAULT 2 CHECK (attempt_limit > 0),
    reserved integer NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    charged integer NOT NULL DEFAULT 0 CHECK (charged >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (assignment_id,owner_id),
    CHECK (reserved+charged <= attempt_limit)
);
CREATE TABLE ai.precheck_ledger (
    job_id uuid PRIMARY KEY REFERENCES ai.jobs(id),
    assignment_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    FOREIGN KEY (assignment_id,owner_id) REFERENCES ai.precheck_quota(assignment_id,owner_id),
    state text NOT NULL CHECK (state IN ('RESERVED','CHARGED','RELEASED')),
    created_at timestamptz NOT NULL DEFAULT now(),
    settled_at timestamptz,
    reason_code text CHECK (reason_code ~ '^[A-Z0-9_]{1,64}$'),
    CHECK ((state='RESERVED') = (settled_at IS NULL))
);

CREATE TABLE ai.similarity_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id uuid NOT NULL UNIQUE,
    target_id uuid NOT NULL,
    generation bigint NOT NULL CHECK (generation > 0),
    snapshot_id uuid NOT NULL,
    eligible_tokens integer NOT NULL CHECK (eligible_tokens >= 0),
    excluded_tokens integer NOT NULL CHECK (excluded_tokens >= 0),
    matched_tokens integer NOT NULL CHECK (matched_tokens BETWEEN 0 AND eligible_tokens),
    semantic_only_tokens integer CHECK (semantic_only_tokens BETWEEN 0 AND eligible_tokens-matched_tokens),
    lexical_percent numeric CHECK (lexical_percent BETWEEN 0 AND 100),
    semantic_only_percent numeric CHECK (semantic_only_percent BETWEEN 0 AND 100),
    coverage jsonb NOT NULL CHECK (jsonb_typeof(coverage)='object'),
    warnings jsonb NOT NULL CHECK (jsonb_typeof(warnings)='array'),
    revisions jsonb NOT NULL CHECK (jsonb_typeof(revisions)='object'),
    stage_statuses jsonb NOT NULL CHECK (jsonb_typeof(stage_statuses)='object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (target_id,generation),
    UNIQUE (id,snapshot_id),
    FOREIGN KEY (job_id,target_id,generation) REFERENCES ai.jobs(id,target_id,generation),
    FOREIGN KEY (snapshot_id,target_id) REFERENCES ai.corpus_snapshots(id,target_id),
    CHECK (eligible_tokens>0 OR (lexical_percent IS NULL AND semantic_only_percent IS NULL)),
    CHECK (semantic_only_percent IS NULL OR (lexical_percent IS NOT NULL AND semantic_only_tokens IS NOT NULL))
);
CREATE TRIGGER reports_immutable BEFORE UPDATE ON ai.similarity_reports
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

CREATE TABLE ai.similarity_matches (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id uuid NOT NULL,
    snapshot_id uuid NOT NULL,
    document_id uuid NOT NULL,
    index_revision bigint NOT NULL,
    match_type text NOT NULL CHECK (match_type IN ('EXACT','NEAR_EXACT','SEMANTIC')),
    alignment_score numeric NOT NULL CHECK (alignment_score BETWEEN 0 AND 1),
    target_span int4range NOT NULL CHECK (NOT isempty(target_span) AND NOT lower_inf(target_span) AND NOT upper_inf(target_span) AND lower(target_span)>=0),
    source_span int4range NOT NULL CHECK (NOT isempty(source_span) AND NOT lower_inf(source_span) AND NOT upper_inf(source_span) AND lower(source_span)>=0),
    positions jsonb NOT NULL CHECK (jsonb_typeof(positions)='object'),
    matched_tokens integer NOT NULL CHECK (matched_tokens BETWEEN 1 AND upper(target_span)-lower(target_span)),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (report_id,document_id,index_revision,match_type,target_span,source_span),
    FOREIGN KEY (report_id,snapshot_id) REFERENCES ai.similarity_reports(id,snapshot_id),
    FOREIGN KEY (snapshot_id,document_id,index_revision) REFERENCES ai.snapshot_members(snapshot_id,document_id,index_revision)
);
CREATE TRIGGER matches_immutable BEFORE UPDATE ON ai.similarity_matches
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

CREATE TABLE ai.similarity_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id uuid NOT NULL REFERENCES ai.similarity_reports(id),
    actor_id uuid NOT NULL REFERENCES public.users(id),
    actor_role text NOT NULL,
    action_type text NOT NULL,
    content text NOT NULL CHECK (btrim(content) <> ''),
    supersedes_id uuid UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id,report_id,action_type),
    FOREIGN KEY (supersedes_id,report_id,action_type) REFERENCES ai.similarity_reviews(id,report_id,action_type),
    CHECK (supersedes_id IS NULL OR supersedes_id<>id),
    CHECK ((actor_role,action_type) IN (('STUDENT','STUDENT_EXPLANATION'),('ADVISOR','ADVISOR_COMMENT'),
        ('REVIEWER','REVIEWER_COMMENT'),('FACULTY','FACULTY_CONCLUSION')))
);
CREATE INDEX review_history ON ai.similarity_reviews(report_id,created_at,id);
CREATE TRIGGER reviews_immutable BEFORE UPDATE ON ai.similarity_reviews
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();
