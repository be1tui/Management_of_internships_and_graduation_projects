"""Chuẩn hóa hệ thống tính điểm 4 thành phần, điểm chữ/GPA4, CLO JSONB và 4 bộ Rubric ĐH Vinh."""

from alembic import op

revision = "0010_vinh_grading_and_rubrics"
down_revision = "0009_student_profile_gpa"
branch_labels = None
depends_on = None


def upgrade():
    # 1. reviewer_evaluations.score (A2.1)
    op.execute(
        """
        ALTER TABLE reviewer_evaluations
            ADD COLUMN IF NOT EXISTS score NUMERIC(5,2);
        ALTER TABLE reviewer_evaluations
            DROP CONSTRAINT IF EXISTS reviewer_evaluations_score_check;
        ALTER TABLE reviewer_evaluations
            ADD CONSTRAINT reviewer_evaluations_score_check
            CHECK (score IS NULL OR (score >= 0 AND score <= 10));
        """
    )

    # 2. grading_policies 4-component weights (backward compatible with legacy 2-stage columns)
    op.execute(
        """
        ALTER TABLE grading_policies
            ADD COLUMN IF NOT EXISTS weight_advisor NUMERIC(5,4),
            ADD COLUMN IF NOT EXISTS weight_reviewer NUMERIC(5,4),
            ADD COLUMN IF NOT EXISTS weight_council NUMERIC(5,4);
        ALTER TABLE grading_policies
            DROP CONSTRAINT IF EXISTS grading_policies_weight_advisor_check,
            DROP CONSTRAINT IF EXISTS grading_policies_weight_reviewer_check,
            DROP CONSTRAINT IF EXISTS grading_policies_weight_council_check,
            DROP CONSTRAINT IF EXISTS grading_policies_four_weights_sum_check;
        ALTER TABLE grading_policies
            ADD CONSTRAINT grading_policies_weight_advisor_check
            CHECK (weight_advisor IS NULL OR (weight_advisor >= 0 AND weight_advisor <= 1)),
            ADD CONSTRAINT grading_policies_weight_reviewer_check
            CHECK (weight_reviewer IS NULL OR (weight_reviewer >= 0 AND weight_reviewer <= 1)),
            ADD CONSTRAINT grading_policies_weight_council_check
            CHECK (weight_council IS NULL OR (weight_council >= 0 AND weight_council <= 1)),
            ADD CONSTRAINT grading_policies_four_weights_sum_check
            CHECK (
                (weight_advisor IS NULL AND weight_reviewer IS NULL AND weight_council IS NULL)
                OR (
                    weight_advisor IS NOT NULL
                    AND weight_reviewer IS NOT NULL
                    AND weight_council IS NOT NULL
                    AND weight_tt + weight_advisor + weight_reviewer + weight_council = 1.0000
                )
            );
        """
    )

    # 3. final_grades: reviewer_score, a1_score, a2_score, letter_grade, gpa_4, clo_scores_json
    op.execute(
        """
        ALTER TABLE final_grades
            ADD COLUMN IF NOT EXISTS reviewer_score NUMERIC(8,4),
            ADD COLUMN IF NOT EXISTS a1_score NUMERIC(8,4),
            ADD COLUMN IF NOT EXISTS a2_score NUMERIC(8,4),
            ADD COLUMN IF NOT EXISTS letter_grade VARCHAR(4),
            ADD COLUMN IF NOT EXISTS gpa_4 NUMERIC(3,2),
            ADD COLUMN IF NOT EXISTS clo_scores_json JSONB NOT NULL DEFAULT '{}'::jsonb;
        ALTER TABLE final_grades
            DROP CONSTRAINT IF EXISTS final_grades_reviewer_score_check,
            DROP CONSTRAINT IF EXISTS final_grades_a1_score_check,
            DROP CONSTRAINT IF EXISTS final_grades_a2_score_check,
            DROP CONSTRAINT IF EXISTS final_grades_gpa_4_check,
            DROP CONSTRAINT IF EXISTS final_grades_clo_scores_json_check;
        ALTER TABLE final_grades
            ADD CONSTRAINT final_grades_reviewer_score_check
            CHECK (reviewer_score IS NULL OR (reviewer_score >= 0 AND reviewer_score <= 10)),
            ADD CONSTRAINT final_grades_a1_score_check
            CHECK (a1_score IS NULL OR (a1_score >= 0 AND a1_score <= 10)),
            ADD CONSTRAINT final_grades_a2_score_check
            CHECK (a2_score IS NULL OR (a2_score >= 0 AND a2_score <= 10)),
            ADD CONSTRAINT final_grades_gpa_4_check
            CHECK (gpa_4 IS NULL OR (gpa_4 >= 0 AND gpa_4 <= 4)),
            ADD CONSTRAINT final_grades_clo_scores_json_check
            CHECK (jsonb_typeof(clo_scores_json) = 'object');
        """
    )

    # 4. panel_members role CHECK extended with REVIEWER
    op.execute(
        """
        DO $$
        DECLARE
            con_name text;
        BEGIN
            FOR con_name IN
                SELECT con.conname
                FROM pg_constraint con
                JOIN pg_class c ON c.oid = con.conrelid
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public'
                  AND c.relname = 'panel_members'
                  AND con.contype = 'c'
                  AND pg_get_constraintdef(con.oid) LIKE '%role%'
            LOOP
                EXECUTE format('ALTER TABLE panel_members DROP CONSTRAINT %I', con_name);
            END LOOP;
        END $$;
        ALTER TABLE panel_members
            ADD CONSTRAINT panel_members_role_check
            CHECK (role IN ('CHAIR', 'SECRETARY', 'REVIEWER', 'MEMBER'));
        """
    )

    # 5. company_evaluations.rubric_json
    op.execute(
        """
        ALTER TABLE company_evaluations
            ADD COLUMN IF NOT EXISTS rubric_json JSONB NOT NULL DEFAULT '{}'::jsonb;
        ALTER TABLE company_evaluations
            DROP CONSTRAINT IF EXISTS company_evaluations_rubric_json_check;
        ALTER TABLE company_evaluations
            ADD CONSTRAINT company_evaluations_rubric_json_check
            CHECK (jsonb_typeof(rubric_json) = 'object');
        """
    )


def downgrade():
    op.execute(
        """
        ALTER TABLE company_evaluations
            DROP CONSTRAINT IF EXISTS company_evaluations_rubric_json_check,
            DROP COLUMN IF EXISTS rubric_json;

        ALTER TABLE panel_members
            DROP CONSTRAINT IF EXISTS panel_members_role_check;
        ALTER TABLE panel_members
            ADD CONSTRAINT panel_members_role_check
            CHECK (role IN ('CHAIR', 'SECRETARY', 'MEMBER'));

        ALTER TABLE final_grades
            DROP CONSTRAINT IF EXISTS final_grades_clo_scores_json_check,
            DROP CONSTRAINT IF EXISTS final_grades_gpa_4_check,
            DROP CONSTRAINT IF EXISTS final_grades_a2_score_check,
            DROP CONSTRAINT IF EXISTS final_grades_a1_score_check,
            DROP CONSTRAINT IF EXISTS final_grades_reviewer_score_check,
            DROP COLUMN IF EXISTS clo_scores_json,
            DROP COLUMN IF EXISTS gpa_4,
            DROP COLUMN IF EXISTS letter_grade,
            DROP COLUMN IF EXISTS a2_score,
            DROP COLUMN IF EXISTS a1_score,
            DROP COLUMN IF EXISTS reviewer_score;

        ALTER TABLE grading_policies
            DROP CONSTRAINT IF EXISTS grading_policies_four_weights_sum_check,
            DROP CONSTRAINT IF EXISTS grading_policies_weight_council_check,
            DROP CONSTRAINT IF EXISTS grading_policies_weight_reviewer_check,
            DROP CONSTRAINT IF EXISTS grading_policies_weight_advisor_check,
            DROP COLUMN IF EXISTS weight_council,
            DROP COLUMN IF EXISTS weight_reviewer,
            DROP COLUMN IF EXISTS weight_advisor;

        ALTER TABLE reviewer_evaluations
            DROP CONSTRAINT IF EXISTS reviewer_evaluations_score_check,
            DROP COLUMN IF EXISTS score;
        """
    )
