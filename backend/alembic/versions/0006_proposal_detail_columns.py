"""Add english_title, problem_statement, keywords, preliminary_plan to topic_proposal_versions."""

from alembic import op

revision = "0006_proposal_detail_columns"
down_revision = "0005_enrollment_advisor_reviewer"
branch_labels = None
depends_on = None


def upgrade():
    ddl = """
    ALTER TABLE public.topic_proposal_versions
        ADD COLUMN IF NOT EXISTS english_title VARCHAR(300),
        ADD COLUMN IF NOT EXISTS problem_statement TEXT,
        ADD COLUMN IF NOT EXISTS keywords TEXT,
        ADD COLUMN IF NOT EXISTS preliminary_plan TEXT;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)


def downgrade():
    ddl = """
    ALTER TABLE public.topic_proposal_versions
        DROP COLUMN IF EXISTS preliminary_plan,
        DROP COLUMN IF EXISTS keywords,
        DROP COLUMN IF EXISTS problem_statement,
        DROP COLUMN IF EXISTS english_title;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)
