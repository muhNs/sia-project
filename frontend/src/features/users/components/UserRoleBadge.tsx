import type { UserRole } from '../types/user.types';

interface Props {
  role: UserRole;
}

export function UserRoleBadge({ role }: Props) {
  const isAdmin = role === 'ADMIN';
  return (
    <span
      className={`inline-flex rounded-md px-2.5 py-1 text-xs font-semibold ${
        isAdmin ? 'bg-indigo-50 text-indigo-700' : 'bg-blue-50 text-blue-700'
      }`}
    >
      {isAdmin ? 'Admin' : 'Akuntan'}
    </span>
  );
}
