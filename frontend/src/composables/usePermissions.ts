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

export function firstAccessibleProductionView(user: AccountUser | null): 'inventory' | 'bom' | 'samples' | 'movements' | 'finishedGoods' | 'counts' {
  if (canAccess(user, 'nav_production_inventory')) return 'inventory';
  if (canAccess(user, 'nav_production_bom')) return 'bom';
  if (canAccess(user, 'nav_production_samples')) return 'samples';
  if (canAccess(user, 'nav_production_movements')) return 'movements';
  if (canAccess(user, 'nav_production_finished_goods')) return 'finishedGoods';
  return 'counts';
}

export function firstAccessiblePurchaseView(user: AccountUser | null): 'orders' | 'suppliers' {
  return canAccess(user, 'nav_purchase_orders') ? 'orders' : 'suppliers';
}
