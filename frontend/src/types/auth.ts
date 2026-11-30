export type UserRole = "OPERATOR" | "SUPERVISOR";

export interface ActorProfile {
  uid: string;
  email: string | null;
  role: UserRole;
  auth_provider: string;
}
