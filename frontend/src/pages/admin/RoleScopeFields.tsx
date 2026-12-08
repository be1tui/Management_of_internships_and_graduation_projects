import React from 'react';
import type { ManagedRole, RoleCatalog, RoleInput } from '../../features/admin/access-types';
import { FormField, Input, Select } from '../../components/ui/input';

export function scopeSummary(catalog: RoleCatalog | undefined, fields: GrantFields) {
  if (fields.role === 'ADMIN') return 'Quản trị toàn hệ thống';
  if (fields.scope === 'GLOBAL') return 'Toàn trường';
  const faculty = catalog?.faculties.find(f => f.id === fields.faculty)?.name ?? 'Chưa chọn khoa';
  const offering = catalog?.offerings.find(o => o.id === fields.offering)?.name ?? 'Chưa chọn đợt';
  return fields.scope === 'OFFERING' ? `${faculty} · ${offering}` : faculty;
}

export interface GrantFields {
  role: ManagedRole | ''; scope: 'GLOBAL' | 'FACULTY' | 'OFFERING'; faculty: string; offering: string; start: string; end: string;
}
export const emptyGrant: GrantFields = { role: '', scope: 'FACULTY', faculty: '', offering: '', start: '', end: '' };
export function period(start: string, end: string) {
  if (start && end && end <= start) throw new Error('Thời điểm kết thúc phải sau bắt đầu');
  return { valid_from: start ? new Date(start).toISOString() : null, valid_to: end ? new Date(end).toISOString() : null };
}
export function grantPayload(fields: GrantFields): RoleInput {
  if (!fields.role) throw new Error('Cần chọn vai trò thực từ danh mục');
  if (fields.role !== 'ADMIN' && fields.scope !== 'GLOBAL' && !fields.faculty) throw new Error('Cần chọn khoa');
  if (fields.role !== 'ADMIN' && fields.scope === 'OFFERING' && !fields.offering) throw new Error('Cần chọn đợt học phần');
  return { role_code: fields.role, faculty_id: fields.role === 'ADMIN' || fields.scope === 'GLOBAL' ? null : fields.faculty, offering_id: fields.role !== 'ADMIN' && fields.scope === 'OFFERING' ? fields.offering : null, ...period(fields.start, fields.end) };
}
export function PeriodFields({ start, end, onChange, disabled }: { start: string; end: string; onChange: (start: string, end: string) => void; disabled?: boolean }) {
  return <div className="space-y-3"><FormField label="Hiệu lực từ (giờ địa phương)" hint="Để trống nếu hiệu lực ngay."><Input aria-label="Hiệu lực từ" type="datetime-local" value={start} disabled={disabled} onChange={e => onChange(e.target.value, end)} /></FormField><FormField label="Hiệu lực đến (giờ địa phương)" hint="Để trống nếu không có ngày kết thúc."><Input aria-label="Hiệu lực đến" type="datetime-local" value={end} disabled={disabled} onChange={e => onChange(start, e.target.value)} /></FormField></div>;
}
export function RoleScopeFields({ catalog, fields, onChange, invite = false, disabled = false }: { catalog: RoleCatalog; fields: GrantFields; onChange: (fields: GrantFields) => void; invite?: boolean; disabled?: boolean }) {
  return <div className="space-y-3">
    <FormField label="Vai trò cần cấp" required><Select aria-label="Vai trò cần cấp" required value={fields.role} disabled={disabled} onChange={e => onChange({ ...fields, role: e.target.value as ManagedRole, scope: e.target.value === 'STUDENT' ? 'FACULTY' : fields.scope })}><option value="">Chọn vai trò</option>{catalog.roles.filter(r => r.code !== 'REVIEWER' && (!invite || r.code !== 'STUDENT')).map(r => <option key={r.code} value={r.code}>{r.code} · {r.name}</option>)}</Select></FormField>
    {fields.role === 'ADMIN' ? <p>ADMIN: phạm vi quản trị toàn hệ thống.</p> : <>
      <FormField label="Phạm vi quyền" required><Select aria-label="Phạm vi quyền" value={fields.scope} disabled={disabled} onChange={e => onChange({ ...fields, scope: e.target.value as GrantFields['scope'], offering: '' })}>{fields.role !== 'STUDENT' && <option value="GLOBAL">Toàn trường (không giới hạn khoa)</option>}<option value="FACULTY">Theo khoa</option><option value="OFFERING">Theo đợt học phần</option></Select></FormField>
      {fields.scope !== 'GLOBAL' && <FormField label="Khoa của quyền" required><Select aria-label="Khoa của quyền" required value={fields.faculty} disabled={disabled} onChange={e => onChange({ ...fields, faculty: e.target.value, offering: '' })}><option value="">Chọn khoa</option>{catalog.faculties.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}</Select></FormField>}
      {fields.scope === 'OFFERING' && <FormField label="Đợt của quyền" required><Select aria-label="Đợt của quyền" required value={fields.offering} disabled={disabled || !fields.faculty} onChange={e => onChange({ ...fields, offering: e.target.value })}><option value="">Chọn đợt học phần</option>{catalog.offerings.filter(o => o.faculty_id === fields.faculty).map(o => <option key={o.id} value={o.id}>{o.name} · {o.status}</option>)}</Select></FormField>}
    </>}
    <PeriodFields start={fields.start} end={fields.end} disabled={disabled} onChange={(start, end) => onChange({ ...fields, start, end })} />
  </div>;
}
