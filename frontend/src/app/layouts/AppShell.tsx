import React, { useEffect, useMemo, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import * as Dialog from '@radix-ui/react-dialog';
import {
  Activity,
  Award,
  Bell,
  BookOpen,
  Briefcase,
  Building2,
  CalendarDays,
  CheckCheck,
  ChevronDown,
  ClipboardCheck,
  ClipboardList,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  FolderKanban,
  Gavel,
  GraduationCap,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Search,
  Settings,
  Shield,
  Sliders,
  Upload,
  User as UserIcon,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../../features/auth/auth-context';
import { notificationsApi } from '../../features/notifications/api';
import { ROLE_META, getDefaultPathForRole } from '../../lib/permissions';
import { formatDateTimeVN } from '../../lib/format';
import type { UserRole } from '../../types';

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const ROLE_NAV: Record<UserRole, NavItem[]> = {
  STUDENT: [
    { to: '/student/dashboard', label: 'Tổng quan', icon: LayoutDashboard },
    { to: '/student/opportunities', label: 'Cơ hội thực tập', icon: Briefcase },
    { to: '/student/cvs', label: 'Quản lý CV', icon: FileText },
    { to: '/student/applications', label: 'Đơn ứng tuyển', icon: ClipboardList },
    { to: '/student/external-company', label: 'DN tự tìm', icon: Building2 },
    { to: '/student/internship', label: 'Hồ sơ thực tập', icon: FileCheck2 },
    { to: '/student/thesis', label: 'Đề tài đồ án', icon: BookOpen },
    { to: '/student/weekly-reports', label: 'Báo cáo tuần ĐATN', icon: CalendarDays },
    { to: '/student/defense', label: 'Lịch bảo vệ', icon: Gavel },
    { to: '/student/grades', label: 'Bảng điểm & Phúc khảo', icon: Award },
  ],
  ENTERPRISE: [
    { to: '/enterprise/dashboard', label: 'Tổng quan', icon: LayoutDashboard },
    { to: '/enterprise/profile', label: 'Hồ sơ & Hợp tác', icon: Building2 },
    { to: '/enterprise/postings', label: 'Tin tuyển dụng', icon: Briefcase },
    { to: '/enterprise/applicants', label: 'Ứng viên & Offer', icon: Users },
    { to: '/enterprise/interns', label: 'Sinh viên thực tập', icon: UserCheck },
  ],
  ADVISOR: [
    { to: '/advisor/dashboard', label: 'Tổng quan', icon: LayoutDashboard },
    { to: '/advisor/students', label: 'Sinh viên hướng dẫn', icon: Users },
    { to: '/advisor/proposals', label: 'Duyệt đề tài', icon: BookOpen },
    { to: '/advisor/weekly-reports', label: 'Nhận xét báo cáo tuần', icon: CalendarDays },
    { to: '/advisor/evaluations', label: 'Chấm điểm hướng dẫn', icon: ClipboardCheck },
  ],
  REVIEWER: [
    { to: '/reviewer/assignments', label: 'Hồ sơ phản biện', icon: FileCheck2 },
  ],
  FACULTY: [
    { to: '/faculty/dashboard', label: 'Tổng quan Khoa', icon: LayoutDashboard },
    { to: '/faculty/external-requests', label: 'Duyệt DN tự tìm', icon: Building2 },
    { to: '/faculty/partnerships', label: 'Đối tác liên kết', icon: Shield },
    { to: '/faculty/postings', label: 'Kiểm duyệt tin tuyển', icon: Briefcase },
    { to: '/faculty/placements', label: 'Đơn vị thực tập', icon: FolderKanban },
    { to: '/faculty/advisors', label: 'Phân công GVHD', icon: UserCheck },
    { to: '/faculty/proposals', label: 'Phê duyệt đề tài', icon: BookOpen },
    { to: '/faculty/thesis-review', label: 'Xác minh ĐATN & GVPB', icon: ClipboardCheck },
    { to: '/faculty/defenses', label: 'Hội đồng & Lịch bảo vệ', icon: Gavel },
    { to: '/faculty/similarity', label: 'Kiểm tra tương đồng', icon: FileCheck2 },
    { to: '/faculty/internship-grades', label: 'Xác minh & Điểm TT', icon: Award },
    { to: '/faculty/clo-report', label: 'Báo cáo CLO/PLO', icon: FileSpreadsheet },
  ],
  TRAINING: [
    { to: '/training/offerings', label: 'Đợt học phần', icon: FolderKanban },
    { to: '/training/partnerships', label: 'Đối tác doanh nghiệp', icon: Shield },
    { to: '/training/import', label: 'Import danh sách SV', icon: Upload },
    { to: '/training/policies', label: 'Chính sách điểm', icon: Sliders },
    { to: '/training/grades', label: 'Bảng điểm & Công bố', icon: FileSpreadsheet },
    { to: '/training/appeals', label: 'Phúc khảo & Đính chính', icon: Scale },
    { to: '/training/clo-report', label: 'Báo cáo CLO/PLO', icon: Award },
    { to: '/training/similarity', label: 'Thống kê tương đồng', icon: FileSpreadsheet },
  ],
  PANEL: [
    { to: '/council/schedules', label: 'Lịch bảo vệ', icon: CalendarDays },
    { to: '/council/scoring', label: 'Chấm điểm Hội đồng', icon: ClipboardCheck },
    { to: '/council/minutes', label: 'Biên bản bảo vệ', icon: FileCheck2 },
  ],
  ADMIN: [
    { to: '/admin/users', label: 'Quản lý người dùng', icon: Users },
    { to: '/admin/similarity', label: 'Vận hành tương đồng', icon: Activity },
    { to: '/admin/settings', label: 'Cấu hình hệ thống', icon: Settings },
    { to: '/admin/audit-logs', label: 'Nhật ký Audit', icon: FileText },
    { to: '/admin/system', label: 'Giám sát & Sao lưu', icon: Activity },
  ],
};

const ROUTE_TITLES: Record<string, string> = {
  '/me': 'Hồ sơ cá nhân',
  '/me/security': 'Bảo mật & Phiên đăng nhập',
  '/me/settings': 'Cài đặt giao diện & Thông báo',
};

export function AppShell() {
  const { me, activeRole, switchRole, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [roleMenuOpen, setRoleMenuOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState('');

  const visibleRoles = useMemo(
    () => (me?.roles ?? []).filter((r) => r.role_code !== 'REVIEWER'),
    [me?.roles],
  );
  const currentRole: UserRole =
    activeRole && activeRole !== 'REVIEWER'
      ? activeRole
      : (visibleRoles[0]?.role_code ?? 'STUDENT');
  const navItems = useMemo(() => ROLE_NAV[currentRole] ?? [], [currentRole]);

  const { data: notifications = [] } = useQuery({
    queryKey: ['notifications', me?.user.id],
    queryFn: () => notificationsApi.list(),
    enabled: Boolean(me),
    refetchInterval: 30_000,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => notificationsApi.markAsRead(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['notifications'] });
    },
  });

  const unreadCount = notifications.filter((n) => !n.read_at).length;

  useEffect(() => {
    setMobileMenuOpen(false);
    setNotifOpen(false);
    setUserMenuOpen(false);
    setRoleMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdOpen((v) => !v);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const currentPageLabel = useMemo(() => {
    if (ROUTE_TITLES[location.pathname]) return ROUTE_TITLES[location.pathname];
    const found = navItems.find((item) => location.pathname.startsWith(item.to));
    return found?.label ?? ROLE_META[currentRole].label;
  }, [location.pathname, navItems, currentRole]);

  const commandItems = useMemo(() => {
    const items = [
      ...navItems.map((item) => ({
        label: item.label,
        group: ROLE_META[currentRole].label,
        to: item.to,
      })),
      { label: 'Hồ sơ cá nhân', group: 'Tài khoản', to: '/me' },
      { label: 'Bảo mật & Đổi mật khẩu', group: 'Tài khoản', to: '/me/security' },
      { label: 'Cài đặt giao diện & Thông báo', group: 'Tài khoản', to: '/me/settings' },
    ];
    const q = cmdQuery.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (i) => i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q),
    );
  }, [navItems, currentRole, cmdQuery]);

  const handleRoleChange = (role: UserRole) => {
    switchRole(role);
    setRoleMenuOpen(false);
    navigate(getDefaultPathForRole(role));
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  const initials = (me?.user.full_name || 'U')
    .split(' ')
    .filter(Boolean)
    .slice(-2)
    .map((p) => p[0]?.toUpperCase())
    .join('');

  const renderNavLinks = (isCompact: boolean) => (
    <nav aria-label="Điều hướng chính" className="flex-1 space-y-1 px-2.5 py-3 overflow-y-auto">
      {navItems.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            title={isCompact ? item.label : undefined}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950/70 dark:text-indigo-300'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800/70 dark:hover:text-slate-100'
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!isCompact && <span className="truncate">{item.label}</span>}
          </NavLink>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:flex flex-col shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 transition-[width] duration-150 ${
          collapsed ? 'w-[68px]' : 'w-64'
        }`}
      >
        <div className="flex h-14 items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 px-3.5">
          <Link to={getDefaultPathForRole(currentRole)} className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <GraduationCap className="h-4 w-4" aria-hidden="true" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                  TT & ĐATN Portal
                </p>
                <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                  Học phần tích hợp 12 TC
                </p>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? 'Mở rộng thanh bên' : 'Thu gọn thanh bên'}
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-700"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        </div>

        {!collapsed && (
          <div className="px-3.5 pt-3 pb-1">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
              {ROLE_META[currentRole].label}
            </p>
          </div>
        )}

        {renderNavLinks(collapsed)}

        <div className="border-t border-slate-200 dark:border-slate-800 p-2.5">
          <Link
            to="/me"
            className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <UserIcon className="h-4 w-4 shrink-0" />
            {!collapsed && <span className="truncate">Hồ sơ & Cài đặt</span>}
          </Link>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800">
            <div className="flex h-14 items-center justify-between border-b border-slate-200 dark:border-slate-800 px-4">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
                  <GraduationCap className="h-4 w-4" />
                </div>
                <span className="text-sm font-semibold">TT & ĐATN Portal</span>
              </div>
              <button
                type="button"
                aria-label="Đóng menu"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="px-4 pt-3 pb-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                {ROLE_META[currentRole].label}
              </p>
            </div>
            {renderNavLinks(false)}
          </aside>
        </div>
      )}

      {/* Main Content Wrapper */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Topbar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-slate-900/90 backdrop-blur px-4 sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Mở menu điều hướng"
              className="lg:hidden rounded-lg p-1.5 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Menu className="h-5 w-5" />
            </button>
            <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-sm min-w-0">
              <span className="hidden sm:inline text-slate-400 dark:text-slate-500 truncate">
                {ROLE_META[currentRole].shortLabel}
              </span>
              <span className="hidden sm:inline text-slate-300 dark:text-slate-700">/</span>
              <span className="font-medium text-slate-900 dark:text-slate-100 truncate">
                {currentPageLabel}
              </span>
            </nav>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Command Palette Trigger */}
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="hidden md:inline-flex items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-1.5 text-xs text-slate-500 dark:text-slate-400 hover:border-slate-300 dark:hover:border-slate-600 cursor-pointer"
            >
              <Search className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Tìm nhanh...</span>
              <kbd className="rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-1.5 py-0.5 text-[10px] font-mono">
                Ctrl K
              </kbd>
            </button>

            {/* Role Switcher */}
            {me && visibleRoles.length > 0 && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setRoleMenuOpen((v) => !v)}
                  aria-label="Chọn vai trò đang làm việc"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
                >
                  <span className="hidden sm:inline text-slate-400">Vai trò:</span>
                  <span>{ROLE_META[currentRole].shortLabel}</span>
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                </button>
                {roleMenuOpen && (
                  <div className="absolute right-0 mt-1.5 z-40 w-64 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-1.5 shadow-xl">
                    <p className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Vai trò đang làm việc
                    </p>
                    {visibleRoles.map((r) => {
                      const active = r.role_code === currentRole;
                      return (
                        <button
                          key={r.id}
                          type="button"
                          onClick={() => handleRoleChange(r.role_code)}
                          className={`w-full flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors cursor-pointer ${
                            active
                              ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950/70 dark:text-indigo-300 font-semibold'
                              : 'text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800'
                          }`}
                        >
                          <div>
                            <p>{ROLE_META[r.role_code]?.label ?? r.role_name}</p>
                            {r.faculty_name && (
                              <p className="text-[11px] text-slate-400 font-normal">
                                {r.faculty_name}
                              </p>
                            )}
                          </div>
                          {active && <span className="text-[10px]">Đang chọn</span>}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Notifications Popover */}
            <div className="relative">
              <button
                type="button"
                aria-label="Thông báo"
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute right-1.5 top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-semibold text-white tabular-nums">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-1.5 z-40 w-80 sm:w-96 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-xl">
                  <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 px-4 py-3">
                    <span className="text-sm font-semibold">Thông báo ({unreadCount} chưa đọc)</span>
                    <button
                      type="button"
                      onClick={() => {
                        notifications
                          .filter((n) => !n.read_at)
                          .forEach((n) => markReadMutation.mutate(n.id));
                      }}
                      className="inline-flex items-center gap-1 text-xs text-indigo-600 dark:text-indigo-400 hover:underline cursor-pointer"
                    >
                      <CheckCheck className="h-3.5 w-3.5" />
                      Đọc tất cả
                    </button>
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800">
                    {notifications.length === 0 ? (
                      <p className="p-4 text-xs text-slate-500 text-center">
                        Không có thông báo mới.
                      </p>
                    ) : (
                      notifications.map((n) => (
                        <button
                          key={n.id}
                          type="button"
                          onClick={() => {
                            if (!n.read_at) markReadMutation.mutate(n.id);
                            if (n.link) navigate(n.link);
                            setNotifOpen(false);
                          }}
                          className={`w-full text-left px-4 py-3 transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60 cursor-pointer ${
                            !n.read_at ? 'bg-indigo-50/40 dark:bg-indigo-950/20' : ''
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                              {n.subject}
                            </p>
                            {!n.read_at && (
                              <span className="mt-1 h-2 w-2 rounded-full bg-indigo-600 shrink-0" />
                            )}
                          </div>
                          <p className="mt-1 text-xs text-slate-600 dark:text-slate-300 line-clamp-2">
                            {n.body}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-400 tabular-nums">
                            {formatDateTimeVN(n.created_at)}
                          </p>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* User Avatar Menu */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setUserMenuOpen((v) => !v)}
                aria-label="Menu tài khoản"
                className="flex items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-2 py-1 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-md bg-indigo-600 text-xs font-semibold text-white">
                  {initials}
                </span>
                <span className="hidden md:block text-left max-w-[130px]">
                  <span className="block truncate text-xs font-medium text-slate-900 dark:text-slate-100">
                    {me?.user.full_name}
                  </span>
                  <span className="block truncate text-[10px] text-slate-500 dark:text-slate-400">
                    {me?.student_profile?.student_code ||
                      me?.staff_profile?.staff_code ||
                      me?.user.username}
                  </span>
                </span>
              </button>

              {userMenuOpen && (
                <div className="absolute right-0 mt-1.5 z-40 w-56 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-1.5 shadow-xl">
                  <div className="px-2.5 py-2 border-b border-slate-100 dark:border-slate-800 mb-1">
                    <p className="truncate text-xs font-semibold text-slate-900 dark:text-slate-100">
                      {me?.user.full_name}
                    </p>
                    <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                      {me?.user.email}
                    </p>
                  </div>
                  <Link
                    to="/me"
                    className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <UserIcon className="h-3.5 w-3.5" />
                    Hồ sơ cá nhân
                  </Link>
                  <Link
                    to="/me/security"
                    className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <Lock className="h-3.5 w-3.5" />
                    Bảo mật & Phiên
                  </Link>
                  <Link
                    to="/me/settings"
                    className="flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <Settings className="h-3.5 w-3.5" />
                    Cài đặt
                  </Link>
                  <div className="my-1 border-t border-slate-100 dark:border-slate-800" />
                  <button
                    type="button"
                    onClick={() => void handleLogout()}
                    className="w-full flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 cursor-pointer"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Đăng xuất
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Main Workspace */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>

      {/* Command Palette (Ctrl+K) */}
      <Dialog.Root open={cmdOpen} onOpenChange={setCmdOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-slate-950/50 backdrop-blur-[2px]" />
          <Dialog.Content className="fixed left-1/2 top-[18%] z-50 w-[92vw] max-w-lg -translate-x-1/2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl focus:outline-none overflow-hidden">
            <Dialog.Title className="sr-only">Tìm nhanh chức năng</Dialog.Title>
            <Dialog.Description className="sr-only">
              Nhập tên trang để chuyển hướng nhanh
            </Dialog.Description>
            <div className="flex items-center gap-2 border-b border-slate-200 dark:border-slate-800 px-4 py-3">
              <Search className="h-4 w-4 text-slate-400" />
              <input
                autoFocus
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
                placeholder="Tìm trang hoặc chức năng..."
                className="flex-1 bg-transparent text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none"
              />
              <kbd className="rounded border border-slate-200 dark:border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                ESC
              </kbd>
            </div>
            <div className="max-h-72 overflow-y-auto p-2 space-y-1">
              {commandItems.length === 0 ? (
                <p className="p-4 text-center text-xs text-slate-500">Không tìm thấy kết quả.</p>
              ) : (
                commandItems.map((item) => (
                  <button
                    key={item.to}
                    type="button"
                    onClick={() => {
                      navigate(item.to);
                      setCmdOpen(false);
                      setCmdQuery('');
                    }}
                    className="w-full flex items-center justify-between rounded-lg px-3 py-2 text-left text-sm text-slate-700 dark:text-slate-200 hover:bg-indigo-50 dark:hover:bg-indigo-950/60 hover:text-indigo-700 dark:hover:text-indigo-300 cursor-pointer"
                  >
                    <span>{item.label}</span>
                    <span className="text-xs text-slate-400">{item.group}</span>
                  </button>
                ))
              )}
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
