"""Add assigned_advisor_id and assigned_reviewer_id to course_enrollments."""

from alembic import op

revision = "0005_enrollment_advisor_reviewer"
down_revision = "0004_ai_api"
branch_labels = None
depends_on = None


def upgrade():
    ddl = """
    ALTER TABLE public.course_enrollments
        ADD COLUMN IF NOT EXISTS assigned_advisor_id UUID REFERENCES public.staff_profiles(user_id),
        ADD COLUMN IF NOT EXISTS assigned_reviewer_id UUID REFERENCES public.staff_profiles(user_id);

    DO $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint WHERE conname = 'course_enrollments_advisor_reviewer_diff'
        ) THEN
            ALTER TABLE public.course_enrollments
                ADD CONSTRAINT course_enrollments_advisor_reviewer_diff
                CHECK (
                    assigned_reviewer_id IS NULL
                    OR assigned_advisor_id IS NULL
                    OR assigned_reviewer_id <> assigned_advisor_id
                );
        END IF;
    END$$;

    CREATE INDEX IF NOT EXISTS ix_course_enrollments_offering_advisor
        ON public.course_enrollments (offering_id, assigned_advisor_id);
    CREATE INDEX IF NOT EXISTS ix_course_enrollments_offering_reviewer
        ON public.course_enrollments (offering_id, assigned_reviewer_id);

    UPDATE public.course_enrollments ce
    SET assigned_advisor_id = ta.advisor_id
    FROM public.thesis_assignments ta
    WHERE ta.enrollment_id = ce.id
      AND ta.status = 'ACTIVE'
      AND ce.assigned_advisor_id IS NULL;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)


def downgrade():
    ddl = """
    DROP INDEX IF EXISTS public.ix_course_enrollments_offering_reviewer;
    DROP INDEX IF EXISTS public.ix_course_enrollments_offering_advisor;
    ALTER TABLE public.course_enrollments
        DROP CONSTRAINT IF EXISTS course_enrollments_advisor_reviewer_diff;
    ALTER TABLE public.course_enrollments
        DROP COLUMN IF EXISTS assigned_reviewer_id,
        DROP COLUMN IF EXISTS assigned_advisor_id;
    """
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(ddl, prepare=False)
