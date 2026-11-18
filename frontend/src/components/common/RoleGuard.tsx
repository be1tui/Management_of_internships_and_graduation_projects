import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../features/auth/auth-context';
import { getDefaultPathForRole, hasAnyRole } from '../../lib/permissions';
import type { UserRole } from '../../types';

export function ProtectedRoute({ children }: { children?: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 text-sm text-slate-500">
        Đang tải phiên làm việc...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return children ? <>{children}</> : <Outlet />;
}

export function RoleGuard({
  allowedRoles,
  children,
}: {
  allowedRoles: UserRole[];
  children?: React.ReactNode;
}) {
  const { me, activeRole } = useAuth();

  if (!me) {
    return <Navigate to="/login" replace />;
  }

  const assignedRoles = me.roles.map((r) => r.role_code);
  const currentRole = activeRole ?? assignedRoles[0];

  if (!currentRole || !hasAnyRole([currentRole], allowedRoles)) {
    // Nếu tài khoản có vai trò khớp trong danh sách nhưng đang chọn vai trò khác -> hướng về defaultPath của vai trò đang chọn
    return <Navigate to={getDefaultPathForRole(currentRole ?? 'STUDENT')} replace />;
  }

  return children ? <>{children}</> : <Outlet />;
}
