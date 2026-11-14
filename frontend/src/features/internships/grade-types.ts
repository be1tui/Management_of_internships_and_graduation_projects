export interface InternshipGradePolicy {
  id: string; version: number; credits_tt: number; weight_tt: number | string;
  policy_json: Record<string, unknown>; revision?: string;
}
export interface InternshipGradeSource {
  submission_id: string; submission_version: number; evaluation_id: string;
  company_score: string; score: string; reason: string; policy_snapshot: InternshipGradePolicy;
}
export interface InternshipGradeDecision {
  id: string; placement_id: string; company_evaluation_id: string | null; score: number | string | null;
  status: string; approver_id: string | null; approved_at: string | null;
  approver_name?: string | null;
  approval_source: InternshipGradeSource | null;
}
