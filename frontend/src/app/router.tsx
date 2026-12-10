import React from 'react';
import { Navigate, createBrowserRouter } from 'react-router-dom';
import { ProtectedRoute, RoleGuard } from '../components/common/RoleGuard';
import { AppShell } from './layouts/AppShell';
import { LoginPage } from '../pages/auth/LoginPage';
import { ForgotPasswordPage } from '../pages/auth/ForgotPasswordPage';
import { ResetPasswordPage } from '../pages/auth/ResetPasswordPage';
import { ActivateAccountPage } from '../pages/auth/ActivateAccountPage';
import { SelectRolePage } from '../pages/auth/SelectRolePage';
import { ProfilePage } from '../pages/account/ProfilePage';
import { SecurityPage } from '../pages/account/SecurityPage';
import { SettingsPage } from '../pages/account/SettingsPage';
import { StudentDashboardPage } from '../pages/student/StudentDashboardPage';
import { OpportunitiesPage } from '../pages/student/OpportunitiesPage';
import { CvsPage } from '../pages/student/CvsPage';
import { ApplicationsPage } from '../pages/student/ApplicationsPage';
import { ExternalCompanyPage } from '../pages/student/ExternalCompanyPage';
import { InternshipProfilePage } from '../pages/student/InternshipProfilePage';
import { ThesisPage } from '../pages/student/ThesisPage';
import { WeeklyReportsPage } from '../pages/student/WeeklyReportsPage';
import { DefensePage } from '../pages/student/DefensePage';
import { StudentGradesPage } from '../pages/student/StudentGradesPage';
import { EnterpriseDashboardPage } from '../pages/enterprise/EnterpriseDashboardPage';
import { EnterpriseProfilePage } from '../pages/enterprise/EnterpriseProfilePage';
import { EnterprisePostingsPage } from '../pages/enterprise/EnterprisePostingsPage';
import { EnterpriseApplicantsPage } from '../pages/enterprise/EnterpriseApplicantsPage';
import { EnterpriseInternsPage } from '../pages/enterprise/EnterpriseInternsPage';
import { AdvisorDashboardPage } from '../pages/advisor/AdvisorDashboardPage';
import { AdvisorStudentsPage } from '../pages/advisor/AdvisorStudentsPage';
import { AdvisorProposalsPage } from '../pages/advisor/AdvisorProposalsPage';
import { AdvisorWeeklyReportsPage } from '../pages/advisor/AdvisorWeeklyReportsPage';
import { AdvisorEvaluationsPage } from '../pages/advisor/AdvisorEvaluationsPage';
import { FacultyDashboardPage } from '../pages/faculty/FacultyDashboardPage';
import { FacultyExternalRequestsPage } from '../pages/faculty/FacultyExternalRequestsPage';
import { FacultyPartnershipsPage } from '../pages/faculty/FacultyPartnershipsPage';
import { FacultyPostingsPage } from '../pages/faculty/FacultyPostingsPage';
import { FacultyPlacementsPage } from '../pages/faculty/FacultyPlacementsPage';
import { FacultyAdvisorsPage } from '../pages/faculty/FacultyAdvisorsPage';
import { FacultyProposalsPage } from '../pages/faculty/FacultyProposalsPage';
import { FacultyThesisReviewPage } from '../pages/faculty/FacultyThesisReviewPage';
import { FacultyDefensesPage } from '../pages/faculty/FacultyDefensesPage';
import { FacultySimilarityPage } from '../pages/faculty/FacultySimilarityPage';
import { TrainingSimilarityPage } from '../features/similarity/RoleSimilarity';
import { AdminSimilarityPage } from '../pages/admin/AdminSimilarityPage';
import { FacultyInternshipGradesPage } from '../pages/faculty/FacultyInternshipGradesPage';
import { TrainingOfferingsPage } from '../pages/training/TrainingOfferingsPage';
import { TrainingImportPage } from '../pages/training/TrainingImportPage';
import { TrainingPoliciesPage } from '../pages/training/TrainingPoliciesPage';
import { TrainingGradesPage } from '../pages/training/TrainingGradesPage';
import { TrainingAppealsPage } from '../pages/training/TrainingAppealsPage';
import { CouncilSchedulesPage } from '../pages/council/CouncilSchedulesPage';
import { CouncilScoringPage } from '../pages/council/CouncilScoringPage';
import { CouncilMinutesPage } from '../pages/council/CouncilMinutesPage';
import { ReviewerAssignmentsPage } from '../pages/council/ReviewerAssignmentsPage';
import { AdminUsersPage } from '../pages/admin/AdminUsersPage';
import { AdminSettingsPage } from '../pages/admin/AdminSettingsPage';
import { AdminAuditLogsPage } from '../pages/admin/AdminAuditLogsPage';
import { AdminSystemPage } from '../pages/admin/AdminSystemPage';
import { CloPloReportPage } from '../pages/reports/CloPloReportPage';
import { useAuth } from '../features/auth/auth-context';
import { getDefaultPathForRole } from '../lib/permissions';

function HomeRedirect() {
  const { isAuthenticated, activeRole, me } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  const role = activeRole ?? me?.roles[0]?.role_code ?? 'STUDENT';
  return <Navigate to={getDefaultPathForRole(role)} replace />;
}

export const router = createBrowserRouter([
  { path: '/', element: <HomeRedirect /> },
  { path: '/login', element: <LoginPage /> },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  { path: '/reset-password', element: <ResetPasswordPage /> },
  { path: '/account/activate', element: <ActivateAccountPage /> },
  {
    element: <ProtectedRoute />,
    children: [
      { path: '/select-role', element: <SelectRolePage /> },
      {
        element: <AppShell />,
        children: [
          { path: '/me', element: <ProfilePage /> },
          { path: '/me/security', element: <SecurityPage /> },
          { path: '/me/settings', element: <SettingsPage /> },
          {
            element: <RoleGuard allowedRoles={['STUDENT']} />,
            children: [
              { path: '/student/dashboard', element: <StudentDashboardPage /> },
              { path: '/student/opportunities', element: <OpportunitiesPage /> },
              { path: '/student/cvs', element: <CvsPage /> },
              { path: '/student/applications', element: <ApplicationsPage /> },
              { path: '/student/external-company', element: <ExternalCompanyPage /> },
              { path: '/student/internship', element: <InternshipProfilePage /> },
              { path: '/student/thesis', element: <ThesisPage /> },
              { path: '/student/weekly-reports', element: <WeeklyReportsPage /> },
              { path: '/student/defense', element: <DefensePage /> },
              { path: '/student/grades', element: <StudentGradesPage /> },
            ],
          },
          {
            element: <RoleGuard allowedRoles={['ENTERPRISE']} />,
            children: [
              { path: '/enterprise/dashboard', element: <EnterpriseDashboardPage /> },
              { path: '/enterprise/profile', element: <EnterpriseProfilePage /> },
              { path: '/enterprise/postings', element: <EnterprisePostingsPage /> },
              { path: '/enterprise/applicants', element: <EnterpriseApplicantsPage /> },
              { path: '/enterprise/interns', element: <EnterpriseInternsPage /> },
            ],
          },
          {
            element: <RoleGuard allowedRoles={['ADVISOR']} />,
            children: [
              { path: '/advisor/dashboard', element: <AdvisorDashboardPage /> },
              { path: '/advisor/students', element: <AdvisorStudentsPage /> },
              { path: '/advisor/proposals', element: <AdvisorProposalsPage /> },
              { path: '/advisor/weekly-reports', element: <AdvisorWeeklyReportsPage /> },
              { path: '/advisor/evaluations', element: <AdvisorEvaluationsPage /> },
            ],
          },
          {
            element: <RoleGuard allowedRoles={['REVIEWER']} />,
            children: [
              { path: '/reviewer/assignments', element: <ReviewerAssignmentsPage /> },
            ],
          },
          {
            element: <RoleGuard allowedRoles={['FACULTY']} />,
            children: [
              { path: '/faculty/dashboard', element: <FacultyDashboardPage /> },
              { path: '/faculty/external-requests', element: <FacultyExternalRequestsPage /> },
              { path: '/faculty/partnerships', element: <FacultyPartnershipsPage /> },
              { path: '/faculty/postings', element: <FacultyPostingsPage /> },
              { path: '/faculty/placements', element: <FacultyPlacementsPage /> },
              { path: '/faculty/advisors', element: <FacultyAdvisorsPage /> },
              { path: '/faculty/proposals', element: <FacultyProposalsPage /> },
              { path: '/faculty/thesis-review', element: <FacultyThesisReviewPage /> },
              { path: '/faculty/defenses', element: <FacultyDefensesPage /> },
              { path: '/faculty/similarity', element: <FacultySimilarityPage /> },
              { path: '/faculty/internship-grades', element: <FacultyInternshipGradesPage /> },
              { path: '/faculty/clo-report', element: <CloPloReportPage /> },
            ],
          },
          {
            element: <RoleGuard allowedRoles={['TRAINING']} />,
            children: [
              { path: '/training/offerings', element: <TrainingOfferingsPage /> },
              { path: '/training/partnerships', element: <FacultyPartnershipsPage /> },
              { path: '/training/import', element: <TrainingImportPage /> },
              { path: '/training/policies', element: <TrainingPoliciesPage /> },
              { path: '/training/grades', element: <TrainingGradesPage /> },
              { path: '/training/appeals', element: <TrainingAppealsPage /> },
              { path: '/training/clo-report', element: <CloPloReportPage /> },
              { path: '/training/similarity', element: <TrainingSimilarityPage /> },
            ],
          },
          {
            element: <RoleGuard allowedRoles={['PANEL']} />,
            children: [
              { path: '/council/schedules', element: <CouncilSchedulesPage /> },
              { path: '/council/scoring', element: <CouncilScoringPage /> },
              { path: '/council/minutes', element: <CouncilMinutesPage /> },
            ],
          },
          {
            element: <RoleGuard allowedRoles={['ADMIN']} />,
            children: [
              { path: '/admin/users', element: <AdminUsersPage /> },
              { path: '/admin/similarity', element: <AdminSimilarityPage /> },
              { path: '/admin/settings', element: <AdminSettingsPage /> },
              { path: '/admin/audit-logs', element: <AdminAuditLogsPage /> },
              { path: '/admin/system', element: <AdminSystemPage /> },
            ],
          },
        ],
      },
    ],
  },
  { path: '*', element: <HomeRedirect /> },
]);
