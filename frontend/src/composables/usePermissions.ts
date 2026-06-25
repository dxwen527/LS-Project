import type { AccountUser } from '../api/accounts';

export function canAccess(user: AccountUser | null, permission: string): boolean {
  return Boolean(user?.is_superuser || user?.permissions.includes(permission));
}

export function firstAccessibleContractView(user: AccountUser | null): 'new' | 'history' {
  return canAccess(user, 'nav_contract_new') ? 'new' : 'history';
}

export function firstAccessibleAccountView(user: AccountUser | null): 'users' | 'roles' | 'permissions' {
  if (canAccess(user, 'nav_accounts_users')) return 'users';
  if (canAccess(user, 'nav_accounts_roles')) return 'roles';
  return 'permissions';
}
