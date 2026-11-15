# Coverage contract hiện tại

DECLARED chỉ là tồn tại method/path trong OpenAPI; không khẳng định DTO, permission hay workflow đã nghiệm thu. TODO là request FE chưa có backend, hiện lỗi thật và không fallback mock. Baseline ban đầu 89 calls; bảng này phản ánh source sau kết nối.

| Module/function | Method/path FE | Backend |
|---|---|---|
| academic.staffProfiles | GET `/academic/staff` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.staffCandidates | GET `/academic/staff/candidates` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.createStaff | POST `/academic/staff` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.editStaff | PATCH `/academic/staff/${userId}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.studentProfiles | GET `/academic/students` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.correctStudentName | PATCH `/academic/students/${userId}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.editFaculty | PATCH `/academic/faculties/${id}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.editProgram | PATCH `/academic/programs/${id}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.editClass | PATCH `/academic/classes/${id}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.editTerm | PATCH `/academic/terms/${id}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.deleteCatalog | DELETE `/academic/catalog/${kind}/${id}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.createFaculty | POST `/academic/faculties` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.createProgram | POST `/academic/programs` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.createClass | POST `/academic/classes` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.createTerm | POST `/academic/terms` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.eligibility | GET `/academic/eligibility` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.importEligibility | POST `/academic/eligibility/import-file` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.reviewEligibility | PATCH `/academic/eligibility/${id}/review` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.catalog | GET `/academic/catalog` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.importStudentAccounts | POST `/academic/student-accounts/import-file` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| academic.sendStudentInvitation | POST `/academic/student-accounts/${userId}/send-invite` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.roleCatalog | GET `/admin/role-catalog` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.userRoles | GET `/admin/users/${userId}/roles` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.assignRole | POST `/admin/users/${userId}/roles` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.changeRolePeriod | PATCH `/admin/users/${userId}/roles/${assignmentId}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.revokeRole | DELETE `/admin/users/${userId}/roles/${assignmentId}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.inviteUser | POST `/admin/users/invite` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.listUsers | GET `/admin/users` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.changeUserStatus | PATCH `/admin/users/${userId}/status` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.resendInvite | POST `/admin/users/${userId}/resend-invite` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.listAuditLogs | GET `/admin/audit-logs` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| admin.getSystemHealth | GET `/admin/system-health` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.confirmEmailChange | POST `/auth/confirm-email-change` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.login | POST `/auth/login` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.refresh | POST `/auth/refresh` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.logout | POST `/auth/logout` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.logoutAll | POST `/auth/logout-all` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.forgotPassword | POST `/auth/forgot-password` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.resetPassword | POST `/auth/reset-password` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.acceptInvitation | POST `/auth/accept-invitation` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.getMe | GET `/me` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.updateMe | PATCH `/me` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.requestEmailChange | POST `/me/request-email-change` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.changePassword | POST `/me/change-password` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.getSessions | GET `/me/sessions` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.revokeSession | DELETE `/me/sessions/${sessionId}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.getSettings | GET `/me/settings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| auth.updateSettings | PATCH `/me/settings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.listPanels | GET `/defense/panels` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.createPanel | POST `/defense/panels` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.listSchedules | GET `/defense/schedules` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.createSchedule | POST `/defense/schedules` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.reschedule | PATCH `/defense/schedules/${scheduleId}/reschedule` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.submitCouncilScore | POST `/defense/schedules/${scheduleId}/scores` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.saveMinutes | POST `/defense/schedules/${scheduleId}/minutes` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| defenses.closeSession | PATCH `/defense/schedules/${scheduleId}/close` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| files.upload | POST `/files/upload` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| files.scan | POST `/files/${id}/scan` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| files.ticket | GET `/files/${id}/download` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.getAcademicCatalog | GET `/academic/catalog` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.transitionOffering | PATCH `/academic/offerings/${id}/status` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.getMyGrades | GET `/grades/me` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.listGrades | GET `/grades` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.recalculateAll | POST `/grades/recalculate` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.transitionGrade | POST `/grades/${id}/${action}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.submitAppeal | POST `/grades/${gradeId}/appeals` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.listAppeals | GET `/grade-appeals` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.resolveAppeal | PATCH `/grade-appeals/${id}/resolve` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.listChangeRequests | GET `/grade-change-requests` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.applyChangeRequest | POST `/grade-change-requests/${id}/apply` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.getAcademicOfferings | GET `/academic/offerings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.createOffering | POST `/academic/offerings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.createPolicy | POST `/academic/policies` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.listEnrollments | GET `/academic/enrollments` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.importEnrollmentCsv | POST `/academic/enrollments/import-file` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.approveInternshipGrade | POST `/internship-placements/${id}/grade` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.internshipGradeHistory | GET `/internship-placements/${id}/grades` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.placementPage | GET `/internship-placements` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.submissionHistory | GET `/internship-placements/${id}/submissions` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listPostings | GET `/internship-postings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.createPosting | POST `/internship-postings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.submitPosting | POST `/internship-postings/${id}/submit` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.moderatePosting | PATCH `/internship-postings/${id}/moderate` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.applyToPosting | POST `/internship-postings/${postingId}/apply` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listCVs | GET `/student-cvs` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.uploadCV | POST `/student-cvs` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.setDefaultCV | PATCH `/student-cvs/${cvId}/default` | TODO — chưa có API |
| internships.listApplications | GET `/internship-applications` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.decideApplication | PATCH `/internship-applications/${id}/decision` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.confirmOffer | POST `/internship-applications/${id}/confirm` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listExternalRequests | GET `/external-company-requests` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.externalEnrollments | GET `/external-company-requests/enrollments` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.createExternalRequest | POST `/external-company-requests` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.reviewExternalRequest | PATCH `/external-company-requests/${id}/review` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listPlacements | GET `/internship-placements` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.submitFinalInternship | POST `/internship-placements/${placementId}/final-submission` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.submitCompanyEvaluation | POST `/internship-placements/${placementId}/evaluation` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.verifySubmission | PATCH `/internship-submissions/${submissionId}/verify` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.verifyCompanyEvaluation | PATCH `/company-evaluations/${evaluationId}/verify` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listPartnerships | GET `/enterprise-partnerships` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.createPartnership | POST `/enterprise-partnerships` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.approvePartnership | PATCH `/enterprise-partnerships/${id}/approve` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.inviteEnterpriseMember | POST `/enterprise-partnerships/${id}/invite-member` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| notifications.list | GET `/notifications` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| notifications.markAsRead | PATCH `/notifications/${id}/read` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| notifications.getDashboard<T = Record<string, unknown>> | GET `/dashboard/${role.toLowerCase()}` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.listTopics | GET `/thesis/topics` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.listAdvisors | GET `/thesis/advisors` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.listProposals | GET `/thesis/proposals` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.createProposal | POST `/thesis/proposals` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.advisorReviewProposal | PATCH `/thesis/proposals/${id}/advisor-review` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.facultyApproveProposal | PATCH `/thesis/proposals/${id}/faculty-approve` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.listAssignments | GET `/thesis/assignments` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.reassignAdvisor | PATCH `/thesis/assignments/${assignmentId}/advisor` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.setDefenseEligibility | PATCH `/thesis/assignments/${assignmentId}/defense-eligibility` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.getWeeklyCalendar | GET `/thesis/assignments/${assignmentId}/weekly-calendar` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.listWeeklyReports | GET `/weekly-reports` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.createWeeklyReportVersion | POST `/thesis/assignments/${assignmentId}/weekly-reports/${weekNo}/versions` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.reviewWeeklyVersion | POST `/weekly-report-versions/${versionId}/review` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.getThesisSubmission | GET `/thesis/assignments/${assignmentId}/submissions` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.submitThesisFinal | POST `/thesis/assignments/${assignmentId}/submissions` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.listAdvisorEvaluations | GET `/advisor-evaluations` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.submitAdvisorEvaluation | POST `/thesis/assignments/${assignmentId}/advisor-evaluation` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.listReviewerAssignments | GET `/reviewer-assignments` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.assignReviewer | POST `/reviewer-assignments` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| theses.submitReviewerEvaluation | POST `/reviewer-assignments/${reviewerAssignmentId}/evaluation` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |

Tổng: 125/126 request frontend có method/path khai báo; 1 còn thiếu. Không phải tỷ lệ nghiệm thu V1.

## API backend bổ sung

Xem openapi.json cho API danh mục/hồ sơ/eligibility/import và file metadata/list/content. Phase3A file/CV; Phase3B external request/placement; Phase3C placement page và hồ sơ TT EXTERNAL cuối kỳ/file_id/history/review với ACL FACULTY đúng entity đã có test API/Edge. Scope enterprise của placements vẫn bị từ chối tới khi có quyền DN thật; DECLARED không khẳng định tất cả scope hoạt động. Xác minh phiếu/điểm TT, tuyển dụng/quota, ĐATN, hội đồng/điểm và dashboard còn thiếu. Không dùng DECLARED làm nghiệm thu.
