"""Add nullable gpa (0..4) column to student_profiles."""

from alembic import op

revision = "0009_student_profile_gpa"
down_revision = "0008_ai_external_and_viewer"
branch_labels = None
depends_on = None


def upgrade():
    ddl = """
    ALTER TABLE public.student_profiles
        ADD COLUMN IF NOT EXISTS gpa NUMERIC(3,2);

    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint WHERE conname = 'student_profiles_gpa_check'
        ) THEN
            ALTER TABLE public.student_profiles
                ADD CONSTRAINT student_profiles_gpa_check
                CHECK (gpa IS NULL OR (gpa >= 0 AND gpa <= 4));
        END IF;
    END$$;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)


def downgrade():
    ddl = """
    ALTER TABLE public.student_profiles
        DROP CONSTRAINT IF EXISTS student_profiles_gpa_check,
        DROP COLUMN IF EXISTS gpa;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)
