import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { adminApi } from '../../features/admin/api';
import { extractApiErrorMessage } from '../../lib/api-client';
import { useToast } from '../../hooks/use-toast';
import { ApprovalModal } from '../../components/common/ApprovalModal';
import { Card, CardContent } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';
import { Button } from '../../components/ui/button';
import { emptyGrant, grantPayload, RoleScopeFields, scopeSummary } from './RoleScopeFields';

const STAFF_ROLES = new Set(['FACULTY', 'ADVISOR', 'REVIEWER', 'PANEL']);
const TITLE_SUGGESTIONS = ['CN.', 'KS.', 'ThS.', 'TS.', 'PGS.TS.', 'GS.TS.'];

export function AdminInvitePanel({ onClose }: { onClose: () => void }) {
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [staffCode, setStaffCode] = useState('');
  const [facultyId, setFacultyId] = useState('');
  const [title, setTitle] = useState('');
  const [maxSupervisions, setMaxSupervisions] = useState('');
  const [expertise, setExpertise] = useState('');
  const [verified, setVerified] = useState(false);
  const [fields, setFields] = useState(emptyGrant);
  const [approve, setApprove] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const catalog = useQuery({ queryKey: ['admin-role-catalog'], queryFn: adminApi.roleCatalog });
  const cache = useQueryClient();
  const { toast } = useToast();

  const effectiveFacultyId =
    fields.role !== 'ADMIN' && fields.scope !== 'GLOBAL'
      ? fields.faculty
      : facultyId || (catalog.data?.faculties[0]?.id ?? '');
  const needsStaffProfile = STAFF_ROLES.has(fields.role);

  const invite = useMutation({
    mutationFn: (reason: string) =>
      adminApi.inviteUser({
        username: username.trim(),
        email: email.trim(),
        full_name: fullName.trim(),
        phone: phone.trim() || undefined,
        staff_code: staffCode.trim() || undefined,
        faculty_id: effectiveFacultyId || null,
        title: title.trim() || undefined,
        max_supervisions: maxSupervisions.trim() ? Number(maxSupervisions) : null,
        expertise: expertise.trim() || undefined,
        roles: [grantPayload(fields)],
        reason,
      }),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ['admin-users'] });
      toast({ title: 'Đã tạo tài khoản INVITED và SMTP đã nhận thư kích hoạt', variant: 'success' });
      onClose();
    },
    onError: err => {
      setApprove(false);
      setError(extractApiErrorMessage(err));
    },
  });

  return (
    <Card>
      <CardContent className="space-y-4">
        <div>
          <p className="font-semibold">Mời tài khoản từ nguồn chính thức</p>
          <p className="text-xs text-slate-500">
            Sinh viên dùng import học vụ có hồ sơ chính thức. Doanh nghiệp phải qua liên kết đã xác minh. Form này tạo tài khoản `INVITED` kèm hồ sơ cán bộ/giảng viên (nếu có) và gửi thư kích hoạt.
          </p>
        </div>

        {catalog.isPending && <p role="status">Đang tải phạm vi cấp quyền…</p>}
        {catalog.isError && <p role="alert">{extractApiErrorMessage(catalog.error)}</p>}

        {catalog.data && (
          <form
            className="space-y-4"
            onSubmit={e => {
              e.preventDefault();
              try {
                grantPayload(fields);
                if (!fullName.trim()) {
                  throw new Error('Cần nhập họ và tên đầy đủ');
                }
                if (needsStaffProfile && !staffCode.trim()) {
                  throw new Error('Cần nhập mã cán bộ / giảng viên cho vai trò này');
                }
                if (needsStaffProfile && !effectiveFacultyId) {
                  throw new Error('Cần chọn Khoa công tác cho hồ sơ cán bộ/giảng viên');
                }
                setError(null);
                setApprove(true);
              } catch (err) {
                setError(extractApiErrorMessage(err));
              }
            }}
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <FormField label="Họ và tên" required hint="Hiển thị trên danh sách và hồ sơ cá nhân">
                <Input
                  aria-label="Họ và tên"
                  placeholder="Ví dụ: Nguyễn Văn An"
                  minLength={2}
                  maxLength={200}
                  required
                  value={fullName}
                  disabled={invite.isPending}
                  onChange={e => setFullName(e.target.value)}
                />
              </FormField>

              <FormField label="Tên đăng nhập chính thức" required hint="Chỉ gồm chữ, số và _ . -">
                <Input
                  aria-label="Tên đăng nhập được mời"
                  placeholder="Ví dụ: gv.an.nguyen"
                  minLength={3}
                  maxLength={100}
                  pattern="[A-Za-z0-9_.-]+"
                  required
                  value={username}
                  disabled={invite.isPending}
                  onChange={e => setUsername(e.target.value)}
                />
              </FormField>

              <FormField label="Email đã đối chiếu" required>
                <Input
                  aria-label="Email được mời"
                  type="email"
                  placeholder="an.nguyen@truong.edu.vn"
                  maxLength={250}
                  required
                  value={email}
                  disabled={invite.isPending}
                  onChange={e => setEmail(e.target.value)}
                />
              </FormField>

              <FormField label="Số điện thoại" hint="Tùy chọn">
                <Input
                  aria-label="Số điện thoại"
                  type="tel"
                  placeholder="09xxxxxxxx"
                  maxLength={20}
                  value={phone}
                  disabled={invite.isPending}
                  onChange={e => setPhone(e.target.value)}
                />
              </FormField>
            </div>

            <RoleScopeFields
              catalog={catalog.data}
              fields={fields}
              onChange={setFields}
              invite
              disabled={invite.isPending}
            />

            <div className="space-y-3 rounded-lg border border-slate-200 p-3 dark:border-slate-700">
              <p className="text-sm font-medium">
                Thông tin hồ sơ cán bộ / giảng viên{' '}
                {needsStaffProfile ? '(Bắt buộc cho vai trò chuyên môn)' : '(Tùy chọn)'}
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField label="Mã cán bộ / giảng viên" required={needsStaffProfile} hint="Ví dụ: GV001">
                  <Input
                    aria-label="Mã cán bộ"
                    placeholder="GV001"
                    minLength={2}
                    maxLength={30}
                    pattern="[A-Za-z0-9_.-]+"
                    required={needsStaffProfile}
                    value={staffCode}
                    disabled={invite.isPending}
                    onChange={e => setStaffCode(e.target.value)}
                  />
                </FormField>

                {(fields.role === 'ADMIN' || fields.scope === 'GLOBAL') && (
                  <FormField label="Khoa / Đơn vị công tác" required={needsStaffProfile}>
                    <Select
                      aria-label="Khoa công tác"
                      value={effectiveFacultyId}
                      required={needsStaffProfile}
                      disabled={invite.isPending}
                      onChange={e => setFacultyId(e.target.value)}
                    >
                      <option value="">Chọn khoa / đơn vị</option>
                      {catalog.data.faculties.map(f => (
                        <option key={f.id} value={f.id}>
                          {f.name}
                        </option>
                      ))}
                    </Select>
                  </FormField>
                )}

                <FormField label="Học hàm / Học vị" hint="Tùy chọn">
                  <Input
                    aria-label="Học hàm học vị"
                    placeholder="ThS., TS., PGS.TS...."
                    maxLength={100}
                    value={title}
                    disabled={invite.isPending}
                    onChange={e => setTitle(e.target.value)}
                  />
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {TITLE_SUGGESTIONS.map(item => (
                      <button
                        key={item}
                        type="button"
                        onClick={() => setTitle(item)}
                        className={`rounded border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                          title === item
                            ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300'
                            : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300'
                        }`}
                      >
                        {item}
                      </button>
                    ))}
                  </div>
                </FormField>

                {fields.role === 'ADVISOR' && (
                  <FormField label="Số SV hướng dẫn tối đa" hint="Để trống nếu dùng mặc định">
                    <Input
                      aria-label="Số SV hướng dẫn tối đa"
                      type="number"
                      min={0}
                      max={100}
                      placeholder="Ví dụ: 10"
                      value={maxSupervisions}
                      disabled={invite.isPending}
                      onChange={e => setMaxSupervisions(e.target.value)}
                    />
                  </FormField>
                )}
              </div>

              <FormField label="Chuyên môn / Lĩnh vực" hint="Tùy chọn">
                <Input
                  aria-label="Chuyên môn"
                  placeholder="Ví dụ: Trí tuệ nhân tạo, Kỹ thuật phần mềm..."
                  maxLength={1000}
                  value={expertise}
                  disabled={invite.isPending}
                  onChange={e => setExpertise(e.target.value)}
                />
              </FormField>
            </div>

            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={verified}
                disabled={invite.isPending}
                onChange={e => setVerified(e.target.checked)}
              />
              Đã đối chiếu danh sách nhân sự và phạm vi được phê duyệt
            </label>

            {error && <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">{error}</p>}

            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={!verified || !fields.role || invite.isPending}>
                Xác nhận mời tài khoản
              </Button>
              <Button type="button" variant="outline" disabled={invite.isPending} onClick={onClose}>
                Đóng form lời mời
              </Button>
            </div>
          </form>
        )}

        <ApprovalModal
          open={approve}
          onOpenChange={open => {
            if (!invite.isPending) setApprove(open);
          }}
          title="Quyết định mời tài khoản"
          description={`${fullName || username} (${username}) · ${email}${staffCode ? ` · Mã ${staffCode}` : ''} · ${fields.role} · ${scopeSummary(catalog.data, fields)} · ${fields.start || 'Hiệu lực ngay'} → ${fields.end || 'Không hạn kết thúc'}. Tài khoản cần xác minh qua email.`}
          loading={invite.isPending}
          onSubmit={reason => invite.mutate(reason)}
        />
      </CardContent>
    </Card>
  );
}
