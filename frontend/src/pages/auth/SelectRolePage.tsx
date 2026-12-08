import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, ShieldCheck } from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { ROLE_META, getDefaultPathForRole } from '../../lib/permissions';
import { Card, CardContent } from '../../components/ui/card';
import type { UserRole } from '../../types';

export function SelectRolePage() {
  const { me, switchRole } = useAuth();
  const navigate = useNavigate();

  if (!me) return null;

  const handleSelect = (role: UserRole) => {
    switchRole(role);
    navigate(getDefaultPathForRole(role), { replace: true });
  };

  return (
    <div className="min-h-screen flex flex-col justify-center bg-slate-50 dark:bg-slate-950 px-4 py-10">
      <div className="mx-auto w-full max-w-xl space-y-5">
        <div className="text-center space-y-1.5">
          <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-indigo-600 dark:text-indigo-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
            Chọn vai trò làm việc
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Xin chào <strong className="text-slate-800 dark:text-slate-200">{me.user.full_name}</strong>, tài khoản của bạn được phân nhiều vai trò trong học kỳ này.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-3">
          {me.roles
            .filter((r) => r.role_code !== 'REVIEWER')
            .map((r) => {
            const meta = ROLE_META[r.role_code];
            return (
              <Card
                key={r.id}
                className="hover:border-indigo-400 dark:hover:border-indigo-600 transition-colors"
              >
                <CardContent className="p-4">
                  <button
                    type="button"
                    onClick={() => handleSelect(r.role_code)}
                    className="w-full flex items-center justify-between gap-4 text-left cursor-pointer"
                  >
                    <div>
                      <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {meta?.label ?? r.role_name}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                        {meta?.description}
                        {r.faculty_name ? ` · Phạm vi: ${r.faculty_name}` : ''}
                      </p>
                    </div>
                    <ArrowRight className="h-4 w-4 text-slate-400 shrink-0" />
                  </button>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>
    </div>
  );
}
