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
| defenses.listPanels | GET `/defense/panels` | TODO — chưa có API |
| defenses.createPanel | POST `/defense/panels` | TODO — chưa có API |
| defenses.listSchedules | GET `/defense/schedules` | TODO — chưa có API |
| defenses.createSchedule | POST `/defense/schedules` | TODO — chưa có API |
| defenses.reschedule | PATCH `/defense/schedules/${scheduleId}/reschedule` | TODO — chưa có API |
| defenses.submitCouncilScore | POST `/defense/schedules/${scheduleId}/scores` | TODO — chưa có API |
| defenses.saveMinutes | POST `/defense/schedules/${scheduleId}/minutes` | TODO — chưa có API |
| defenses.closeSession | PATCH `/defense/schedules/${scheduleId}/close` | TODO — chưa có API |
| files.upload | POST `/files/upload` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| files.scan | POST `/files/${id}/scan` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| files.ticket | GET `/files/${id}/download` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.getAcademicCatalog | GET `/academic/catalog` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.transitionOffering | PATCH `/academic/offerings/${id}/status` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.getMyGrades | GET `/grades/me` | BACKEND_PARTIAL — chỉ trả current/history PUBLISHED và appeals của enrollment mới nhất có final-grade record; chưa hỗ trợ chọn enrollment |
| grades.listGrades | GET `/grades` | TODO — chưa có API |
| grades.recalculateAll | POST `/grades/recalculate` | TODO — chưa có API |
| grades.transitionGrade | POST `/grades/${id}/${action}` | TODO — chưa có API |
| grades.submitAppeal | POST `/grades/${gradeId}/appeals` | BACKEND_PARTIAL — submit có test; list/resolve và version change chưa triển khai |
| grades.listAppeals | GET `/grade-appeals` | TODO — chưa có API |
| grades.resolveAppeal | PATCH `/grade-appeals/${id}/resolve` | TODO — chưa có API |
| grades.listChangeRequests | GET `/grade-change-requests` | TODO — chưa có API |
| grades.applyChangeRequest | POST `/grade-change-requests/${id}/apply` | TODO — chưa có API |
| grades.getAcademicOfferings | GET `/academic/offerings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.createOffering | POST `/academic/offerings` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.createPolicy | POST `/academic/policies` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.listEnrollments | GET `/academic/enrollments` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| grades.importEnrollmentCsv | POST `/academic/enrollments/import-file` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.approveInternshipGrade | POST `/internship-placements/${id}/grade` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.internshipGradeHistory | GET `/internship-placements/${id}/grades` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.placementPage | GET `/internship-placements` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.submissionHistory | GET `/internship-placements/${id}/submissions` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listPostings | GET `/internship-postings` | TODO — chưa có API |
| internships.createPosting | POST `/internship-postings` | TODO — chưa có API |
| internships.submitPosting | POST `/internship-postings/${id}/submit` | TODO — chưa có API |
| internships.moderatePosting | PATCH `/internship-postings/${id}/moderate` | TODO — chưa có API |
| internships.applyToPosting | POST `/internship-postings/${postingId}/apply` | TODO — chưa có API |
| internships.listCVs | GET `/student-cvs` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.uploadCV | POST `/student-cvs` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.setDefaultCV | PATCH `/student-cvs/${cvId}/default` | TODO — chưa có API |
| internships.listApplications | GET `/internship-applications` | TODO — chưa có API |
| internships.decideApplication | PATCH `/internship-applications/${id}/decision` | TODO — chưa có API |
| internships.confirmOffer | POST `/internship-applications/${id}/confirm` | TODO — chưa có API |
| internships.listExternalRequests | GET `/external-company-requests` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.externalEnrollments | GET `/external-company-requests/enrollments` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.createExternalRequest | POST `/external-company-requests` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.reviewExternalRequest | PATCH `/external-company-requests/${id}/review` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listPlacements | GET `/internship-placements` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.submitFinalInternship | POST `/internship-placements/${placementId}/final-submission` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.submitCompanyEvaluation | POST `/internship-placements/${placementId}/evaluation` | TODO — chưa có API |
| internships.verifySubmission | PATCH `/internship-submissions/${submissionId}/verify` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.verifyCompanyEvaluation | PATCH `/company-evaluations/${evaluationId}/verify` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| internships.listPartnerships | GET `/enterprise-partnerships` | TODO — chưa có API |
| internships.createPartnership | POST `/enterprise-partnerships` | TODO — chưa có API |
| internships.approvePartnership | PATCH `/enterprise-partnerships/${id}/approve` | TODO — chưa có API |
| internships.inviteEnterpriseMember | POST `/enterprise-partnerships/${id}/invite-member` | TODO — chưa có API |
| notifications.list | GET `/notifications` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| notifications.markAsRead | PATCH `/notifications/${id}/read` | DECLARED — xem test-results để biết phạm vi đã kiểm thử |
| notifications.getDashboard<T = Record<string, unknown>> | GET `/dashboard/${role.toLowerCase()}` | TODO — chưa có API |
| theses.listTopics | GET `/thesis/topics` | TODO — chưa có API |
| theses.listAdvisors | GET `/thesis/advisors` | TODO — chưa có API |
| theses.listProposals | GET `/thesis/proposals` | TODO — chưa có API |
| theses.createProposal | POST `/thesis/proposals` | TODO — chưa có API |
| theses.advisorReviewProposal | PATCH `/thesis/proposals/${id}/advisor-review` | TODO — chưa có API |
| theses.facultyApproveProposal | PATCH `/thesis/proposals/${id}/faculty-approve` | TODO — chưa có API |
| theses.listAssignments | GET `/thesis/assignments` | TODO — chưa có API |
| theses.reassignAdvisor | PATCH `/thesis/assignments/${assignmentId}/advisor` | TODO — chưa có API |
| theses.setDefenseEligibility | PATCH `/thesis/assignments/${assignmentId}/defense-eligibility` | TODO — chưa có API |
| theses.getWeeklyCalendar | GET `/thesis/assignments/${assignmentId}/weekly-calendar` | TODO — chưa có API |
| theses.listWeeklyReports | GET `/weekly-reports` | TODO — chưa có API |
| theses.createWeeklyReportVersion | POST `/thesis/assignments/${assignmentId}/weekly-reports/${weekNo}/versions` | TODO — chưa có API |
| theses.reviewWeeklyVersion | POST `/weekly-report-versions/${versionId}/review` | TODO — chưa có API |
| theses.getThesisSubmission | GET `/thesis/assignments/${assignmentId}/submissions` | TODO — chưa có API |
| theses.submitThesisFinal | POST `/thesis/assignments/${assignmentId}/submissions` | TODO — chưa có API |
| theses.listAdvisorEvaluations | GET `/advisor-evaluations` | TODO — chưa có API |
| theses.submitAdvisorEvaluation | POST `/thesis/assignments/${assignmentId}/advisor-evaluation` | TODO — chưa có API |
| theses.listReviewerAssignments | GET `/reviewer-assignments` | TODO — chưa có API |
| theses.assignReviewer | POST `/reviewer-assignments` | TODO — chưa có API |
| theses.submitReviewerEvaluation | POST `/reviewer-assignments/${reviewerAssignmentId}/evaluation` | TODO — chưa có API |

Tổng: 75/126 request frontend có backend method/path khai báo; 51 còn thiếu. Không phải tỷ lệ nghiệm thu V1.

## API backend bổ sung

Xem openapi.json cho API danh mục/hồ sơ/eligibility/import và file metadata/list/content. Phase3A file/CV; Phase3B external request/placement; Phase3C placement page và hồ sơ TT EXTERNAL cuối kỳ/file_id/history/review với ACL FACULTY đúng entity đã có test API/Edge. Phase4B có POST `/internship-placements/{id}/grade-corrections` để đính chính điểm TT APPROVED trước khi final grade được tính; giữ history/snapshot, CAS/audit và chặn khi final grade đã ở CALCULATED/APPROVED/LOCKED/PUBLISHED. Đây là API backend, không thêm request frontend. GET `/grades/me` được khai báo cho request FE hiện có và chỉ partial theo enrollment; tổng hiện tại 75/126. Scope enterprise của placements vẫn bị từ chối tới khi có quyền DN thật; DECLARED không khẳng định tất cả scope hoạt động. Xác minh phiếu/điểm TT đầy đủ, tuyển dụng/quota, ĐATN, hội đồng/điểm và dashboard còn thiếu. Không dùng DECLARED làm nghiệm thu.
