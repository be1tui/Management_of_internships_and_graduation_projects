ALTER TABLE ai.jobs ADD COLUMN operator_retries smallint NOT NULL DEFAULT 0
    CHECK (operator_retries BETWEEN 0 AND 1);

CREATE TABLE ai.requests (
    actor_id uuid NOT NULL REFERENCES public.users(id),
    action text NOT NULL CHECK (action IN ('SEED','REVOKE','RECHECK','RECONCILE','RETRY','REVIEW')),
    key_hash ai.sha256 NOT NULL,
    payload_hash ai.sha256 NOT NULL,
    outcome jsonb CHECK (outcome IS NULL OR jsonb_typeof(outcome)='object'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (actor_id,action,key_hash)
);
CREATE TABLE ai.api_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id uuid NOT NULL REFERENCES public.users(id),
    action text NOT NULL CHECK (action IN ('RETRY','EXPORT','REVIEW','RECHECK','RECONCILE','BIND','REVOKE')),
    object_id uuid NOT NULL,
    reason text CHECK (length(reason) <= 1000),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX api_event_object ON ai.api_events(object_id,created_at);
CREATE TRIGGER api_events_immutable BEFORE UPDATE ON ai.api_events
    FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

CREATE TABLE ai.panel_version_bindings (
    schedule_id uuid PRIMARY KEY REFERENCES public.defense_schedules(id),
    version_id uuid NOT NULL REFERENCES public.thesis_submission_versions(id),
    bound_by uuid NOT NULL REFERENCES public.users(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX panel_binding_version ON ai.panel_version_bindings(version_id);
CREATE FUNCTION ai.check_panel_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.defense_schedules ds
        JOIN public.thesis_submissions s ON s.assignment_id=ds.assignment_id
        JOIN public.thesis_submission_versions v ON v.submission_id=s.id
        WHERE ds.id=NEW.schedule_id AND v.id=NEW.version_id
    ) THEN
        RAISE EXCEPTION 'Invalid AI panel version binding' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER panel_version_check BEFORE INSERT OR UPDATE ON ai.panel_version_bindings
    FOR EACH ROW EXECUTE FUNCTION ai.check_panel_version();

CREATE TABLE ai.reconcile_items (
    offering_id uuid NOT NULL REFERENCES public.course_offerings(id),
    active_revision bigint NOT NULL CHECK (active_revision>=0),
    historical_revision bigint NOT NULL CHECK (historical_revision>=0),
    version_id uuid NOT NULL REFERENCES public.thesis_submission_versions(id),
    job_id uuid NOT NULL UNIQUE REFERENCES ai.jobs(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (offering_id,active_revision,historical_revision,version_id)
);

CREATE TABLE ai.cleanup_pending (
    document_id uuid PRIMARY KEY REFERENCES ai.documents(id),
    requested_by uuid NOT NULL REFERENCES public.users(id),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
