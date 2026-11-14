import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { academicApi, type AcademicCatalog } from '../../features/academic/api';
import { useAuth } from '../../features/auth/auth-context';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useToast } from '../../hooks/use-toast';
import { DataTable, type DataColumn } from '../../components/data-table/DataTable';
import { Card, CardContent } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { FormField, Input, Select } from '../../components/ui/input';
import { ApprovalModal } from '../../components/common/ApprovalModal';

type Kind = 'faculties' | 'programs' | 'classes' | 'terms';
const LABELS: Record<Kind, string> = { faculties: 'Khoa', programs: 'Chương trình đào tạo', classes: 'Lớp học', terms: 'Học kỳ' };

export function AcademicCatalogPanel() {
  const [kind, setKind] = useState<Kind>('faculties');
  const catalog = useQuery({ queryKey: ['academic-catalog'], queryFn: academicApi.catalog });
  return <Card><CardContent className="space-y-4">
    <p className="text-sm font-semibold">Danh mục học vụ</p>
    <p className="text-xs">Tạo danh mục từ dữ liệu chính thức trước khi mở đợt hoặc nhập tài khoản. Thao tác được kiểm quyền và lưu nhật ký trên máy chủ.</p>
    <Select aria-label="Loại danh mục học vụ" value={kind} onChange={e => setKind(e.target.value as Kind)}>{Object.entries(LABELS).map(([value, name]) => <option key={value} value={value}>{name}</option>)}</Select>
    {catalog.isFetching && <p role="status">Đang tải danh mục…</p>}
    {catalog.isError && <p role="alert">{extractApiErrorMessage(catalog.error)}</p>}
    {catalog.data && !catalog.isError && <CatalogContent key={kind} kind={kind} catalog={catalog.data} refreshing={catalog.isFetching} />}
  </CardContent></Card>;
}

function CatalogContent({ kind, catalog, refreshing }: { kind: Kind; catalog: AcademicCatalog; refreshing: boolean }) {
  const { me } = useAuth();
  const { toast } = useToast();
  const cache = useQueryClient();
  const [fields, setFields] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ id: string; revision: string } | null>(null);
  const [decision, setDecision] = useState<{ id: string; revision: string; delete: boolean } | null>(null);
  const roles = me?.roles.filter(r => r.role_code === 'TRAINING' && !r.offering_id) ?? [];
  const global = roles.some(r => !r.faculty_id);
  const faculties = catalog.faculties.filter(f => roles.some(r => !r.faculty_id || r.faculty_id === f.id));
  const programs = catalog.programs.filter(p => faculties.some(f => f.id === p.faculty_id));
  const canCreate = kind === 'faculties' || kind === 'terms' ? global : kind === 'programs' ? faculties.length > 0 : programs.length > 0;
  const update = (key: string, value: string) => { setFields(previous => ({ ...previous, [key]: value })); setError(null); };
  const changing = useMutation({
    mutationFn: async (reason: string) => {
      if (!decision) throw new Error('Chưa chọn danh mục');
      const body = { expected_revision: decision.revision, reason };
      if (decision.delete) return academicApi.deleteCatalog(kind, decision.id, body);
      const value = (key: string) => (fields[key] ?? '').trim();
      switch (kind) {
        case 'faculties': return academicApi.editFaculty(decision.id, { ...body, code: value('code'), name: value('name') });
        case 'programs': return academicApi.editProgram(decision.id, { ...body, code: value('code'), name: value('name') });
        case 'classes': return academicApi.editClass(decision.id, { ...body, code: value('code'), cohort: value('cohort') });
        case 'terms': return academicApi.editTerm(decision.id, { ...body, academic_year: value('academic_year'), semester: Number(value('semester')), start_date: value('start_date'), end_date: value('end_date') });
      }
    },
    onSuccess: () => { setDecision(null); setEditing(null); setFields({}); setError(null); void cache.invalidateQueries({ queryKey: ['academic-catalog'] }); void cache.invalidateQueries({ queryKey: ['academic-offerings'] }); toast({ title: 'Đã lưu quyết định danh mục', variant: 'success' }); },
    onError: err => { setError(extractApiErrorMessage(err)); setDecision(null); void cache.invalidateQueries({ queryKey: ['academic-catalog'] }); },
  });
  const canChange = (id: string) => {
    if (kind === 'faculties' || kind === 'terms') return global;
    if (kind === 'programs') return programs.some(p => p.id === id);
    return catalog.classes.some(c => c.id === id && programs.some(p => p.id === c.program_id));
  };
  const beginEdit = (id: string) => {
    const item = catalog[kind].find(row => row.id === id);
    if (!item) return;
    setEditing({ id, revision: item.revision }); setError(null);
    setFields(Object.fromEntries(Object.entries(item).map(([key, value]) => [key, String(value ?? '')])));
  };
  const creating = useMutation({
    mutationFn: async () => {
      const value = (key: string) => (fields[key] ?? '').trim();
      switch (kind) {
        case 'faculties': return academicApi.createFaculty({ code: value('code'), name: value('name') });
        case 'programs': return academicApi.createProgram({ faculty_id: value('faculty_id'), code: value('code'), name: value('name') });
        case 'classes': return academicApi.createClass({ program_id: value('program_id'), code: value('code'), cohort: value('cohort') });
        case 'terms': return academicApi.createTerm({ academic_year: value('academic_year'), semester: Number(value('semester')), start_date: value('start_date'), end_date: value('end_date') });
      }
    },
    onSuccess: () => {
      setFields({}); setError(null);
      void cache.invalidateQueries({ queryKey: ['academic-catalog'] });
      void cache.invalidateQueries({ queryKey: ['academic-offerings'] });
      toast({ title: `Đã tạo ${LABELS[kind].toLowerCase()}`, variant: 'success' });
    },
    onError: err => setError(extractApiErrorMessage(err)),
  });
  const input = (key: string, label: string, maxLength: number, type = 'text') => <FormField key={key} label={label} htmlFor={`catalog-${key}`} required><Input id={`catalog-${key}`} aria-label={label} required type={type} maxLength={maxLength} value={fields[key] ?? ''} disabled={creating.isPending} onChange={e => update(key, e.target.value)} /></FormField>;
  const rows = kind === 'faculties' ? catalog.faculties.map(f => ({ id: f.id, code: f.code, name: f.name, relation: '—' }))
    : kind === 'programs' ? catalog.programs.map(p => ({ id: p.id, code: p.code, name: p.name, relation: catalog.faculties.find(f => f.id === p.faculty_id)?.name ?? '—' }))
    : kind === 'classes' ? catalog.classes.map(c => ({ id: c.id, code: c.code, name: c.cohort, relation: catalog.programs.find(p => p.id === c.program_id)?.name ?? '—' }))
    : catalog.terms.map(t => ({ id: t.id, code: `${t.academic_year} - HK${t.semester}`, name: `${t.start_date} → ${t.end_date}`, relation: '—' }));
  const columns: DataColumn<typeof rows[number]>[] = [
    { key: 'code', header: 'Mã / Học kỳ', sortable: true, render: r => r.code },
    { key: 'name', header: kind === 'classes' ? 'Khóa' : kind === 'terms' ? 'Thời gian' : 'Tên', sortable: true, render: r => r.name },
    { key: 'relation', header: kind === 'classes' ? 'Chương trình' : 'Khoa', render: r => r.relation },
    { key: 'actions', header: 'Thao tác', render: r => <div className="flex gap-2"><Button size="sm" variant="outline" disabled={!canChange(r.id) || refreshing || changing.isPending} onClick={() => beginEdit(r.id)}>Sửa</Button><Button size="sm" variant="outline" disabled={!canChange(r.id) || refreshing || changing.isPending} onClick={() => { const item = catalog[kind].find(row => row.id === r.id); if (item) { setError(null); setDecision({ id: r.id, revision: item.revision, delete: true }); } }}>Xóa</Button></div> },
  ];
  return <div className="space-y-4">
    {!canCreate && <p className="text-xs">Chưa có danh mục cha phù hợp hoặc tài khoản chưa có quyền tạo danh mục này. Khoa và học kỳ cần quyền Đào tạo toàn trường.</p>}
    {canCreate && <form className="space-y-3" onSubmit={e => {
      e.preventDefault();
      if (kind === 'terms' && fields.end_date < fields.start_date) { setError('Ngày kết thúc phải sau ngày bắt đầu'); return; }
      if (editing) setDecision({ ...editing, delete: false }); else creating.mutate();
    }}>
      {kind === 'programs' && <FormField label="Khoa của chương trình" htmlFor="catalog-faculty" required><Select id="catalog-faculty" aria-label="Khoa của chương trình" required value={fields.faculty_id ?? ''} disabled={creating.isPending || !!editing} onChange={e => update('faculty_id', e.target.value)}><option value="">Chọn khoa</option>{faculties.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</Select></FormField>}
      {kind === 'classes' && <FormField label="Chương trình của lớp" htmlFor="catalog-program" required><Select id="catalog-program" aria-label="Chương trình của lớp" required value={fields.program_id ?? ''} disabled={creating.isPending || !!editing} onChange={e => update('program_id', e.target.value)}><option value="">Chọn chương trình</option>{programs.map(p => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</Select></FormField>}
      {kind !== 'terms' && input('code', 'Mã danh mục', kind === 'classes' ? 50 : 30)}
      {(kind === 'faculties' || kind === 'programs') && input('name', 'Tên danh mục', 200)}
      {kind === 'classes' && input('cohort', 'Khóa học', 30)}
      {kind === 'terms' && <>
        {input('academic_year', 'Năm học', 12)}
        <FormField label="Học kỳ" htmlFor="catalog-semester" required><Select id="catalog-semester" aria-label="Học kỳ" required value={fields.semester ?? ''} disabled={creating.isPending} onChange={e => update('semester', e.target.value)}><option value="">Chọn học kỳ</option>{[1, 2, 3].map(n => <option key={n} value={n}>Học kỳ {n}</option>)}</Select></FormField>
        {input('start_date', 'Ngày bắt đầu học kỳ', 10, 'date')}{input('end_date', 'Ngày kết thúc học kỳ', 10, 'date')}
      </>}
      <Button type="submit" loading={creating.isPending || changing.isPending} disabled={refreshing}>{editing ? 'Lưu sửa danh mục' : `Tạo ${LABELS[kind].toLowerCase()}`}</Button>
      {editing && <Button variant="outline" type="button" onClick={() => { setEditing(null); setFields({}); setError(null); }}>Hủy sửa</Button>}
    </form>}
    {error && <p role="alert">{error}</p>}
    <DataTable data={rows} columns={columns} rowKey={r => r.id} emptyTitle="Chưa có danh mục" />
    <ApprovalModal open={!!decision} onOpenChange={open => { if (!open && !changing.isPending) setDecision(null); }} title={decision?.delete ? 'Xóa danh mục chưa sử dụng' : 'Xác nhận sửa danh mục'} description="Cần lý do chính thức. Danh mục đang được tham chiếu không thể xóa; dữ liệu đã đổi phải tải lại trước khi quyết định." loading={changing.isPending} onSubmit={reason => changing.mutate(reason)} />
  </div>;
}
