import type { UserRole, UserRoleAssignment, UserStatus } from '../../types';

export type ManagedRole = Exclude<UserRole, 'ENTERPRISE'>;
export interface RoleInput {
  role_code: ManagedRole; faculty_id: string | null; offering_id: string | null;
  valid_from: string | null; valid_to: string | null;
}
export interface RoleCatalog {
  roles: Array<{ code: ManagedRole; name: string }>;
  faculties: Array<{ id: string; code: string; name: string }>;
  offerings: Array<{ id: string; faculty_id: string; name: string; status: string }>;
}
export interface Assignment extends UserRoleAssignment {
  offering_name: string | null; state: 'ACTIVE' | 'SCHEDULED' | 'EXPIRED';
}
export interface UserRoles { user_id: string; account_status: UserStatus; revision: string; assignments: Assignment[] }
export interface RoleDecision { expected_revision: string; reason: string }
