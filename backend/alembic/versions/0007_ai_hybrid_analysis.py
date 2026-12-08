"""Add explanation_payload jsonb column on ai.similarity_reports."""

from alembic import op

revision = "0007_ai_hybrid_analysis"
down_revision = "0006_proposal_detail_columns"
branch_labels = None
depends_on = None


def upgrade():
    ddl = """
    ALTER TABLE ai.similarity_reports
        ADD COLUMN IF NOT EXISTS explanation_payload jsonb
        CHECK (explanation_payload IS NULL OR jsonb_typeof(explanation_payload) = 'object');
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)


def downgrade():
    ddl = """
    ALTER TABLE ai.similarity_reports
        DROP COLUMN IF EXISTS explanation_payload;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)
