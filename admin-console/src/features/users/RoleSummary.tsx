import type { UserResponse } from "../../api/types";
import { StatStrip } from "../../components/screen/StatStrip";
import { formatNumber } from "../../lib/utils";

const ROLES: { role: UserResponse["role"]; label: string; can: string }[] = [
  { role: "admin", label: "Admins", can: "Change settings and policy" },
  { role: "developer", label: "Developers", can: "Create keys and send requests" },
  { role: "viewer", label: "Viewers", can: "Read only" },
];

export function RoleSummary({ users }: { users: UserResponse[] | undefined }) {
  if (!users) return null;
  return <StatStrip stats={ROLES.map(({ role, label, can }) => ({ label, value: formatNumber(users.filter((u) => u.role === role).length), note: can }))} />;
}
