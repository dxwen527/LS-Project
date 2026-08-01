export interface Supplier {
  id: number;
  created_at: string;
  company_name: string;
  contact_name: string;
  phone: string;
  address: string;
  tax_number: string;
  account_number: string;
  bank_branch: string;
}

export type SupplierPayload = Omit<Supplier, 'id' | 'created_at'>;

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
  const suffix = search.toString();
  return suffix ? `?${suffix}` : '';
}

export const suppliersApi = {
  list: (params: ListParams = {}) => request<PaginatedResponse<Supplier> | { items: Supplier[] }>(`/api/reconciliation/suppliers${listQuery(params)}`),
  create: (payload: SupplierPayload) => request<{ supplier: Supplier }>('/api/reconciliation/suppliers', json('POST', payload)),
  update: (id: number, payload: SupplierPayload) => request<{ supplier: Supplier }>(`/api/reconciliation/suppliers/${id}`, json('PATCH', payload)),
  delete: (id: number) => request<{ ok: boolean }>(`/api/reconciliation/suppliers/${id}`, { method: 'DELETE' })
};
