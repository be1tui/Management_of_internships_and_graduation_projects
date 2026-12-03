"""Add external source tables, check_scope, source_breakdown, and report_documents."""

from alembic import op

revision = "0008_ai_external_and_viewer"
down_revision = "0007_ai_hybrid_analysis"
branch_labels = None
depends_on = None


def upgrade():
    ddl = """
    ALTER TABLE ai.jobs
        ADD COLUMN IF NOT EXISTS check_scope text NOT NULL DEFAULT 'INTERNAL'
        CHECK (check_scope IN ('INTERNAL', 'EXTERNAL', 'FULL'));

    ALTER TABLE ai.similarity_reports
        ADD COLUMN IF NOT EXISTS check_scope text NOT NULL DEFAULT 'INTERNAL'
        CHECK (check_scope IN ('INTERNAL', 'EXTERNAL', 'FULL')),
        ADD COLUMN IF NOT EXISTS source_breakdown jsonb
        CHECK (source_breakdown IS NULL OR jsonb_typeof(source_breakdown) = 'object');

    CREATE TABLE IF NOT EXISTS ai.external_sources (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        report_id uuid NOT NULL REFERENCES ai.similarity_reports(id),
        source_category text NOT NULL CHECK (source_category IN ('ACADEMIC', 'INTERNET')),
        provider text NOT NULL CHECK (provider <> ''),
        title text NOT NULL,
        authors jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(authors) = 'array'),
        published_year integer,
        doi text,
        url text NOT NULL,
        canonical_url text NOT NULL,
        domain text NOT NULL,
        verification_status text NOT NULL CHECK (
            verification_status IN ('FULL_TEXT_VERIFIED', 'ABSTRACT_VERIFIED', 'SNIPPET_ONLY', 'UNREACHABLE')
        ),
        query_text text,
        excerpt text,
        fetched_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (report_id, canonical_url)
    );
    CREATE INDEX IF NOT EXISTS external_sources_report_idx
        ON ai.external_sources(report_id, source_category);
    DROP TRIGGER IF EXISTS external_sources_immutable ON ai.external_sources;
    CREATE TRIGGER external_sources_immutable BEFORE UPDATE ON ai.external_sources
        FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

    CREATE TABLE IF NOT EXISTS ai.external_matches (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        report_id uuid NOT NULL REFERENCES ai.similarity_reports(id),
        external_source_id uuid NOT NULL REFERENCES ai.external_sources(id),
        match_type text NOT NULL CHECK (match_type IN ('EXACT', 'NEAR_EXACT', 'SEMANTIC')),
        alignment_score numeric NOT NULL CHECK (alignment_score BETWEEN 0 AND 1),
        target_span int4range NOT NULL CHECK (
            NOT isempty(target_span)
            AND NOT lower_inf(target_span)
            AND NOT upper_inf(target_span)
            AND lower(target_span) >= 0
        ),
        source_span int4range NOT NULL CHECK (
            NOT isempty(source_span)
            AND NOT lower_inf(source_span)
            AND NOT upper_inf(source_span)
            AND lower(source_span) >= 0
        ),
        positions jsonb NOT NULL CHECK (jsonb_typeof(positions) = 'object'),
        matched_tokens integer NOT NULL CHECK (matched_tokens BETWEEN 1 AND upper(target_span) - lower(target_span)),
        source_excerpt text,
        created_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (report_id, external_source_id, match_type, target_span, source_span)
    );
    CREATE INDEX IF NOT EXISTS external_matches_report_idx
        ON ai.external_matches(report_id, match_type);
    DROP TRIGGER IF EXISTS external_matches_immutable ON ai.external_matches;
    CREATE TRIGGER external_matches_immutable BEFORE UPDATE ON ai.external_matches
        FOR EACH ROW EXECUTE FUNCTION ai.reject_update();

    CREATE TABLE IF NOT EXISTS ai.report_documents (
        report_id uuid PRIMARY KEY REFERENCES ai.similarity_reports(id),
        blocks jsonb NOT NULL CHECK (jsonb_typeof(blocks) = 'array'),
        token_count integer NOT NULL CHECK (token_count >= 0),
        eligible_token_count integer NOT NULL CHECK (eligible_token_count >= 0),
        created_at timestamptz NOT NULL DEFAULT now()
    );
    DROP TRIGGER IF EXISTS report_documents_immutable ON ai.report_documents;
    CREATE TRIGGER report_documents_immutable BEFORE UPDATE ON ai.report_documents
        FOR EACH ROW EXECUTE FUNCTION ai.reject_update();
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)


def downgrade():
    ddl = """
    DROP TABLE IF EXISTS ai.report_documents;
    DROP TABLE IF EXISTS ai.external_matches;
    DROP TABLE IF EXISTS ai.external_sources;
    ALTER TABLE ai.similarity_reports
        DROP COLUMN IF EXISTS source_breakdown,
        DROP COLUMN IF EXISTS check_scope;
    ALTER TABLE ai.jobs
        DROP COLUMN IF EXISTS check_scope;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)
