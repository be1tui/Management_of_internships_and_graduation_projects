"""Connect the original training forms without changing their layout/CSS."""

import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKUP = ROOT / "tests/.runtime/academic-frontend-baseline"
MANIFEST = json.loads(
    (ROOT / "docs/architecture/baseline-sha256.json").read_text(encoding="utf-8")
)
changes = []


def add_xlsx(name, text):
    if name.endswith("features/grades/api.ts"):
        text = text.replace("csv: string, mode:", "csv: string | File, mode:")
        text = text.replace(
            "form.append('file', new Blob([csv], { type: 'text/csv' }), 'official.csv');",
            "form.append('file', csv instanceof File ? csv : new File([csv], 'official.csv', { type: 'text/csv' }));",
        )
    if name.endswith("TrainingImportPage.tsx"):
        text = text.replace(
            "  const [rawCsv,",
            "  const [selectedFile, setSelectedFile] = useState<File | null>(null);\n  const [rawCsv,",
            1,
        )
        text = text.replace(
            "gradesApi.importEnrollmentCsv(offeringId, rawCsv,",
            "gradesApi.importEnrollmentCsv(offeringId, selectedFile ?? rawCsv,",
        )
        text = text.replace(
            "    if (!file) return;\n    const reader",
            "    if (!file) return;\n    if (file.name.toLowerCase().endsWith('.xlsx')) { setSelectedFile(file); setRawCsv(''); return; }\n    setSelectedFile(null);\n    const reader",
        )
        text = text.replace('accept=".csv"', 'accept=".csv,.xlsx"').replace(
            "Chọn file .CSV", "Chọn CSV / XLSX"
        )
        text = text.replace(
            "CSV UTF-8: kiểm tra hồ sơ", "CSV UTF-8/XLSX: kiểm tra hồ sơ"
        )
        text = text.replace(
            "!rawCsv.trim() || !offeringId",
            "(!rawCsv.trim() && !selectedFile) || !offeringId",
        )
        text = text.replace(
            "<Textarea rows={6} value={rawCsv} onChange={(e) => setRawCsv(e.target.value)} />",
            '{selectedFile && <p className="text-xs">Tệp Excel: {selectedFile.name}</p>}\n              <Textarea rows={6} value={rawCsv} onChange={(e) => { setSelectedFile(null); setRawCsv(e.target.value); }} />',
        )
    return text


def change(name, transform):
    path = ROOT / name
    original = path.read_text(encoding="utf-8")
    saved = BACKUP / name
    if saved.exists():
        baseline = saved.read_text(encoding="utf-8")
        intermediate = transform(baseline)
        updated = add_xlsx(name, intermediate)
        if original not in {updated, intermediate}:
            raise RuntimeError(f"Cần merge thay đổi mới của người dùng: {name}")
        if original != updated:
            path.write_text(updated, encoding="utf-8")
    else:
        if hashlib.sha256(path.read_bytes()).hexdigest() != MANIFEST[name]:
            raise RuntimeError(f"Source đã đổi trước patch: {name}")
        baseline = original
        updated = add_xlsx(name, transform(original))
        assert updated != original, name
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(original, encoding="utf-8")
        path.write_text(updated, encoding="utf-8")
    changes.append((name, baseline, updated))


def api(t):
    t = t.replace(
        "export const gradesApi = {",
        """export interface EnrollmentImportResult {
  imported_count: number;
  skipped_count?: number;
  error_count: number;
  preview_token?: string | null;
  rows?: Array<{ line: number; student_code: string; full_name: string | null; class_code: string | null; errors: string[]; action: string }>;
}

export const gradesApi = {
  async getAcademicCatalog() {
    const res = await apiClient.get<ApiResponse<{ faculties: Array<{id: string; name: string}>; terms: AcademicTerm[] }>>('/academic/catalog');
    return res.data.data;
  },
  async transitionOffering(id: string, expected_status: CourseOffering['status'], status: CourseOffering['status'], reason: string) {
    const res = await apiClient.patch<ApiResponse<CourseOffering>>(`/academic/offerings/${id}/status`, { expected_status, status, reason });
    return res.data.data;
  },""",
    )
    t = t.replace(
        "  async createOffering(payload: {",
        "  async createOffering(payload: {\n    term_id: string;\n    faculty_id: string;",
    )
    t = t.replace(
        "createPolicy(payload: Partial<GradingPolicy>)",
        "createPolicy(payload: Partial<GradingPolicy> & { activate?: boolean })",
    )
    t = re.sub(
        r"  async importEnrollments\(.*?\n  \},",
        """  async importEnrollmentCsv(offeringId: string, csv: string, mode: 'PREVIEW' | 'COMMIT', previewToken?: string) {
    const form = new FormData();
    form.append('offering_id', offeringId);
    form.append('mode', mode);
    form.append('file', new Blob([csv], { type: 'text/csv' }), 'official.csv');
    if (previewToken) form.append('preview_token', previewToken);
    const res = await apiClient.post<ApiResponse<EnrollmentImportResult>>('/academic/enrollments/import-file', form, { headers: { 'Content-Type': 'multipart/form-data' } });
    return res.data.data;
  },""",
        t,
        count=1,
        flags=re.DOTALL,
    )
    return t


def offerings(t):
    t = t.replace("{ FormField, Input }", "{ FormField, Input, Select }")
    t = t.replace(
        "export function TrainingOfferingsPage()",
        """import type { CourseOffering } from '../../types';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { extractApiErrorMessage } from '../../lib/api-client';
const NEXT_STATUS: Partial<Record<CourseOffering['status'], CourseOffering['status']>> = { DRAFT: 'OPEN', OPEN: 'ACTIVE', ACTIVE: 'CLOSED', CLOSED: 'ARCHIVED' };

export function TrainingOfferingsPage()""",
    )
    t = (
        t.replace("useState('TT & ĐATN HK1 2026-2027 - Khoa CNTT')", "useState('')")
        .replace("useState('2026-09-01')", "useState('')")
        .replace("useState('2026-12-30')", "useState('')")
        .replace("useState('2026-09-15')", "useState('')")
    )
    t = t.replace(
        "  const [openCreate",
        """  const [termId, setTermId] = useState('');
  const [facultyId, setFacultyId] = useState('');
  const [transitionTarget, setTransitionTarget] = useState<CourseOffering | null>(null);
  const { data: catalog } = useQuery({ queryKey: ['academic-catalog'], queryFn: () => gradesApi.getAcademicCatalog() });
  const transitionMutation = useMutation({
    mutationFn: (reason: string) => gradesApi.transitionOffering(transitionTarget!.id, transitionTarget!.status, NEXT_STATUS[transitionTarget!.status]!, reason),
    onSuccess: () => { setTransitionTarget(null); void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] }); toast({ title: 'Đã cập nhật trạng thái đợt', variant: 'success' }); },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });
  const [openCreate""",
        1,
    )
    t = t.replace(
        "gradesApi.createOffering({\n        name,",
        "gradesApi.createOffering({\n        term_id: termId,\n        faculty_id: facultyId,\n        name,",
    )
    t = t.replace("Đã mở đợt học phần tích hợp mới", "Đã tạo bản nháp đợt học phần")
    t = t.replace(
        "      setOpenCreate(false);", "      setOpenCreate(false);\n      setName('');"
    )
    t = t.replace("  const offerings =", "  const offerings =", 1)
    t = t.replace(
        "              <p>\n                Phản biện độc lập:",
        '              {NEXT_STATUS[o.status] && <Button size="sm" variant="outline" onClick={() => setTransitionTarget(o)}>Chuyển sang {NEXT_STATUS[o.status]}</Button>}\n              <p>\n                Phản biện độc lập:',
    )
    t = t.replace(
        '            <div className="mt-4 space-y-3">',
        """            <div className="mt-4 space-y-3">
              <FormField label="Khoa" required><Select value={facultyId} onChange={(e) => setFacultyId(e.target.value)}><option value="">Chọn khoa</option>{catalog?.faculties.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</Select></FormField>
              <FormField label="Học kỳ" required><Select value={termId} onChange={(e) => setTermId(e.target.value)}><option value="">Chọn học kỳ</option>{catalog?.terms.map(term => <option key={term.id} value={term.id}>{term.academic_year} - HK{term.semester}</option>)}</Select></FormField>""",
    )
    t = t.replace(
        "                  loading={createMutation.isPending}",
        "                  disabled={!facultyId || !termId || !name.trim() || !startAt || !endAt || !deadline}\n                  loading={createMutation.isPending}",
    )
    t = t.replace(
        "      <Dialog.Root open={openCreate}",
        """      <ApprovalModal open={Boolean(transitionTarget)} onOpenChange={(open) => { if (!open) setTransitionTarget(null); }} title="Thay đổi trạng thái đợt học phần" description={transitionTarget ? `${transitionTarget.name}: ${transitionTarget.status} → ${NEXT_STATUS[transitionTarget.status]}` : ''} variant="primary" loading={transitionMutation.isPending} onSubmit={(reason) => transitionMutation.mutateAsync(reason).then(() => undefined)} />
      <Dialog.Root open={openCreate}""",
    )
    # Return genuine errors from the server, instead of leaving failed mutations silent.
    t = t.replace(
        "      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });\n    },",
        "      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });\n    },\n    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),",
    )
    return t


def policies(t):
    t = t.replace("{ FormField, Input }", "{ FormField, Input, Select }")
    t = t.replace(
        "export function TrainingPoliciesPage()",
        "import { extractApiErrorMessage } from '../../lib/api-client';\n\nexport function TrainingPoliciesPage()",
    )
    t = t.replace(
        "  const [weightTt",
        "  const [offeringId, setOfferingId] = useState('');\n  const [weightTt",
        1,
    )
    t = t.replace(
        "gradesApi.createPolicy({",
        "gradesApi.createPolicy({\n        offering_id: offeringId,\n        activate: true,",
    )
    t = t.replace("revision_days: 5", "revision_days: 7")
    t = t.replace(
        "      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });\n    },",
        "      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });\n    },\n    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),",
    )
    t = t.replace(
        '<CardContent className="space-y-4">',
        '<CardContent className="space-y-4">\n            <FormField label="Đợt học phần" required><Select value={offeringId} onChange={(e) => setOfferingId(e.target.value)}><option value="">Chọn đợt học phần</option>{data?.offerings.filter(o => ![\'CLOSED\', \'ARCHIVED\'].includes(o.status)).map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></FormField>',
        1,
    )
    t = t.replace(
        "              loading={createMutation.isPending}",
        "              disabled={!offeringId}\n              loading={createMutation.isPending}",
    )
    return t


def imports(t):
    t = t.replace("{ useMemo, useState }", "{ useState }").replace(
        "{ useMutation, useQueryClient }", "{ useMutation, useQuery, useQueryClient }"
    )
    t = t.replace("{ Textarea }", "{ FormField, Select, Textarea }")
    t = t.replace(
        "export function TrainingImportPage()",
        "import { extractApiErrorMessage } from '../../lib/api-client';\n\nexport function TrainingImportPage()",
    )
    t = re.sub(r"const SAMPLE_CSV = `.*?`;\n\n", "", t, count=1, flags=re.DOTALL)
    start = t.index("  const [rawCsv")
    end = t.index("    onSuccess: (res) => {", start)
    t = (
        t[:start]
        + """  const [rawCsv, setRawCsv] = useState('');
  const [offeringId, setOfferingId] = useState('');
  const [previewToken, setPreviewToken] = useState<string | undefined>();
  const [parsedRows, setParsedRows] = useState<Array<{index: number; student_code: string; full_name: string | null; class_code: string | null; valid: boolean; errors: string[]}>>([]);
  const { data: academic } = useQuery({ queryKey: ['academic-offerings'], queryFn: () => gradesApi.getAcademicOfferings() });
  const validRows = parsedRows.filter(r => r.valid);
  const previewMutation = useMutation({
    mutationFn: () => gradesApi.importEnrollmentCsv(offeringId, rawCsv, 'PREVIEW'),
    onSuccess: (res) => {
      setParsedRows((res.rows ?? []).map(r => ({ ...r, index: r.line, valid: r.errors.length === 0 })));
      setPreviewToken(res.preview_token ?? undefined);
      setStep(2);
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });
  const importMutation = useMutation({
    mutationFn: () => gradesApi.importEnrollmentCsv(offeringId, rawCsv, 'COMMIT', previewToken),
"""
        + t[end:]
    )
    t = t.replace(
        "      void queryClient.invalidateQueries({ queryKey: ['academic-enrollments'] });\n    },",
        "      void queryClient.invalidateQueries({ queryKey: ['academic-enrollments'] });\n    },\n    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),",
    )
    t = t.replace(
        "Hỗ trợ tệp CSV/Excel danh sách sinh viên đủ điều kiện tham gia học phần tích hợp 12 tín chỉ.",
        "CSV UTF-8: kiểm tra hồ sơ chính thức và eligibility APPROVED/OVERRIDDEN trước khi ghi danh. Không tự tạo sinh viên từ file này.",
    )
    t = t.replace(
        '<CardContent className="space-y-4">',
        '<CardContent className="space-y-4">\n          {step === 1 && <FormField label="Đợt học phần" required><Select value={offeringId} onChange={(e) => setOfferingId(e.target.value)}><option value="">Chọn đợt học phần</option>{academic?.offerings.filter(o => [\'OPEN\', \'ACTIVE\'].includes(o.status)).map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></FormField>}',
        1,
    )
    t = t.replace('accept=".csv,.txt"', 'accept=".csv"')
    t = t.replace(
        "disabled={validRows.length === 0} onClick={() => setStep(2)}",
        "disabled={!rawCsv.trim() || !offeringId} loading={previewMutation.isPending} onClick={() => previewMutation.mutate()}",
    )
    t = t.replace(
        "Xem trước dữ liệu ({validRows.length} dòng hợp lệ)",
        "Kiểm tra và xem trước từ máy chủ",
    )
    t = t.replace(
        '<span className="text-rose-600 font-medium">Thiếu cột</span>',
        '<span className="text-rose-600 font-medium">{r.errors.join("; ")}</span>',
    )
    t = t.replace(
        "                  loading={importMutation.isPending}",
        "                  disabled={!previewToken || validRows.length !== parsedRows.length}\n                  loading={importMutation.isPending}",
    )
    return t


change("frontend/src/features/grades/api.ts", api)
change("frontend/src/pages/training/TrainingOfferingsPage.tsx", offerings)
change("frontend/src/pages/training/TrainingPoliciesPage.tsx", policies)
change("frontend/src/pages/training/TrainingImportPage.tsx", imports)
target = ROOT / "docs/changes/phase2b-frontend.patch"
with target.open("w", encoding="utf-8", newline="\n") as output:
    for name, before, after in changes:
        output.write(f"diff --git a/{name} b/{name}\n")
        output.writelines(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile="a/" + name,
                tofile="b/" + name,
            )
        )
print(
    f"Connected {len(changes)} training files; patch contains only this phase's changes"
)
