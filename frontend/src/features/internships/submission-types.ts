export interface InternshipEvidenceInput {
  evidence_type: 'PHOTO' | 'PRODUCT' | 'CERTIFICATE' | 'DOCUMENT_LINK';
  file_id?: string; url?: string; description?: string;
}
export interface FinalInternshipInput {
  expected_revision: string; report_file_id: string; evaluation_file_id?: string | null;
  evaluation_score?: string | null; evidences: InternshipEvidenceInput[];
}
