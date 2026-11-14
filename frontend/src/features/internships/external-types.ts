export interface ExternalEnrollment {
  id: string; offering_id: string; status: string; offering_name: string; start_at: string; end_at: string;
}

export interface ExternalRequestInput {
  enrollment_id: string; evidence_file_id: string; company_name: string; tax_code?: string | null;
  website?: string | null; address: string; contact_name: string; contact_position?: string | null;
  contact_email: string; contact_phone: string; position_name: string; work_mode: 'ONSITE' | 'HYBRID' | 'REMOTE';
  job_description: string; start_date: string; end_date: string; privacy_consent: boolean;
  privacy_notice_version: 'external-placement-v1'; replaces_request_id?: string;
}

export type ExternalDecision = 'START_VERIFYING' | 'APPROVE' | 'CHANGES_REQUESTED' | 'REJECT';
