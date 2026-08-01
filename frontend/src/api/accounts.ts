export interface AccountUser {
  id: number;
  username: string;
  name: string;
  phone: string;
  email: string;
  role_id: number;
  role_name: string;
  is_active: boolean;
  is_superuser: boolean;
  permissions: string[];
  created_at: string;
}

export interface AccountRole {
  id: number;
  name: string;
  is_active: boolean;
  permissions: string[];
}

export interface PermissionItem {
  codename: string;
  name: string;
  kind: 'menu' | 'action';
  group: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface ListParams {
  page?: number;
  pageSize?: number;
  query?: string;
  all?: boolean;
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, { credentials: 'include', ...options });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('auth-expired'));
    throw new Error(payload.detail || payload.error || '请求失败');
  }
  return payload as T;
}

function json(method: string, body?: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) };
}

function listQuery(params: ListParams = {}): string {
  const search = new URLSearchParams();
  if (params.page) search.set('page', String(params.page));
  if (params.pageSize) search.set('page_size', String(params.pageSize));
  if (params.query) search.set('q', params.query);
  if (params.all) search.set('all', 'true');
  const value = search.toString();
  return value ? `?${value}` : '';
}

export const accountsApi = {
  login: (username: string, password: string) => request<{ user: AccountUser }>('/api/auth/login', json('POST', { username, password })),
  logout: () => request<{ ok: boolean }>('/api/auth/logout', json('POST')),
  me: () => request<{ user: AccountUser }>('/api/auth/me'),
  users: (params: ListParams = {}) => request<PaginatedResponse<AccountUser>>(`/api/accounts/users${listQuery(params)}`),
  createUser: (payload: Record<string, unknown>) => request<{ user: AccountUser }>('/api/accounts/users', json('POST', payload)),
  updateUser: (id: number, payload: Record<string, unknown>) => request<{ user: AccountUser }>(`/api/accounts/users/${id}`, json('PATCH', payload)),
  deleteUser: (id: number) => request<{ ok: boolean }>(`/api/accounts/users/${id}`, { method: 'DELETE' }),
  resetPassword: (id: number, password: string) => request<{ ok: boolean }>(`/api/accounts/users/${id}/reset-password`, json('POST', { password })),
  roles: (params: ListParams = {}) => request<PaginatedResponse<AccountRole> | { items: AccountRole[] }>(`/api/accounts/roles${listQuery(params)}`),
  createRole: (payload: Record<string, unknown>) => request<{ role: AccountRole }>('/api/accounts/roles', json('POST', payload)),
  updateRole: (id: number, payload: Record<string, unknown>) => request<{ role: AccountRole }>(`/api/accounts/roles/${id}`, json('PATCH', payload)),
  deleteRole: (id: number) => request<{ ok: boolean }>(`/api/accounts/roles/${id}`, { method: 'DELETE' }),
  permissions: () => request<{ items: PermissionItem[] }>('/api/accounts/permissions/catalog'),
  savePermissions: (roleId: number, permissions: string[]) => request<{ role: AccountRole }>(`/api/accounts/roles/${roleId}/permissions`, json('PUT', { permissions }))
};
