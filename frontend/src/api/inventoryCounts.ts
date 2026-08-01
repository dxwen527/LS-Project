export type InventoryCountMode = '明盘' | '盲盘';
export type InventoryCountStatus = '草稿' | '盘点中' | '待审核' | '已退回' | '已完成' | '已作废';
export type InventoryStockStatus = 'all' | 'positive' | 'zero';

export interface InventoryDashboardItem {
  id: number;
  name: string;
  code: string;
  specification: string;
  supplier_id: number;
  supplier_name: string;
  unit: string;
  quantity: string;
  remark: string;
  last_movement_at: string;
}

export interface InventoryDashboardResponse {
  items: InventoryDashboardItem[];
  total: number;
  page: number;
  page_size: number;
  summary: {
    positive_item_count: number;
    totals_by_unit: Record<string, string>;
    pending_count_count: number;
  };
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface CountAssignee { id: number; username: string; name: string }
export interface InventoryCountSupplierOption { id: number; company_name: string }

export interface InventoryCountItem {
  id: number;
  count_id: number;
  item_id: number;
  item_name: string;
  item_code: string;
  item_specification: string;
  supplier_id: number;
  supplier_name: string;
  item_unit: string;
  snapshot_quantity?: string;
  actual_quantity: string;
  counted_at: string;
  counted_by_user_id?: number | null;
  counted_by_name: string;
  is_uncounted: boolean | number;
  uncounted_reason: string;
  count_note: string;
  book_quantity_at_count?: string;
  difference_quantity?: string;
}

export interface InventoryCountEvent {
  id: number;
  event_type: string;
  from_status: string;
  to_status: string;
  operator_user_id: number;
  operator_name: string;
  note: string;
  created_at: string;
}

export interface InventoryCount {
  id: number;
  count_no: string;
  title: string;
  mode: InventoryCountMode;
  status: InventoryCountStatus;
  version: number;
  categories: string[];
  supplier_ids: number[];
  stock_status: InventoryStockStatus;
  keyword: string;
  remark: string;
  creator_user_id: number;
  creator_name: string;
  assignee_user_id: number;
  assignee_name: string;
  created_at: string;
  started_at: string;
  submitted_at: string;
  reviewer_user_id?: number | null;
  reviewer_name: string;
  reviewed_at: string;
  review_note: string;
  voided_at: string;
  void_reason: string;
  items: InventoryCountItem[];
  events: InventoryCountEvent[];
}

export interface InventoryDashboardFilters {
  keyword?: string;
  stock_status?: InventoryStockStatus;
  categories?: string[];
  supplier_ids?: number[];
  page?: number;
  pageSize?: number;
}

export interface InventoryCountCreatePayload {
  title: string;
  mode: InventoryCountMode;
  categories: string[];
  supplier_ids: number[];
  stock_status: InventoryStockStatus;
  keyword: string;
  assignee_user_id: number;
  remark: string;
}

export interface InventoryCountEntryPayload {
  item_id: number;
  actual_quantity: string;
  is_uncounted: boolean;
  uncounted_reason: string;
  count_note: string;
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, { credentials: 'include', ...options });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('auth-expired'));
    const detail = Array.isArray(result.detail) ? result.detail.join('\n') : result.detail;
    throw new Error(detail || result.error || '请求失败');
  }
  return result as T;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}

function queryString(filters: InventoryDashboardFilters): string {
  const query = new URLSearchParams();
  if (filters.keyword) query.set('keyword', filters.keyword);
  if (filters.stock_status) query.set('stock_status', filters.stock_status);
  if (filters.page) query.set('page', String(filters.page));
  if (filters.pageSize) query.set('page_size', String(filters.pageSize));
  filters.categories?.forEach((value) => query.append('categories', value));
  filters.supplier_ids?.forEach((value) => query.append('supplier_ids', String(value)));
  const value = query.toString();
  return value ? `?${value}` : '';
}

export const inventoryCountApi = {
  dashboard: (filters: InventoryDashboardFilters) => request<InventoryDashboardResponse>(`/api/production/inventory-dashboard${queryString(filters)}`),
  dashboardExportUrl: (filters: InventoryDashboardFilters) => `/api/production/inventory-dashboard/export${queryString(filters)}`,
  assignees: () => request<{ items: CountAssignee[] }>('/api/production/inventory-count-assignees'),
  options: () => request<{ categories: string[]; suppliers: InventoryCountSupplierOption[] }>('/api/production/inventory-count-options'),
  list: (params: { page?: number; pageSize?: number; query?: string; status?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.page) query.set('page', String(params.page));
    if (params.pageSize) query.set('page_size', String(params.pageSize));
    if (params.query) query.set('q', params.query);
    if (params.status) query.set('status', params.status);
    const suffix = query.toString();
    return request<PaginatedResponse<InventoryCount>>(`/api/production/inventory-counts${suffix ? `?${suffix}` : ''}`);
  },
  get: (id: number) => request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}`),
  create: (payload: InventoryCountCreatePayload) => request<{ count: InventoryCount }>('/api/production/inventory-counts', json('POST', payload)),
  start: (id: number, version: number) => request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}/start`, json('POST', { version })),
  saveEntries: (id: number, version: number, entries: InventoryCountEntryPayload[]) => request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}/entries`, json('PUT', { version, entries })),
  submit: (id: number, version: number) => request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}/submit`, json('POST', { version })),
  returnForRecount: (id: number, version: number, reason: string) => request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}/return`, json('POST', { version, reason })),
  approve: (id: number, version: number, note: string) => request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}/approve`, json('POST', { version, note })),
  void: (id: number, version: number, reason: string) => request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}/void`, json('POST', { version, reason })),
  templateUrl: (id: number) => `/api/production/inventory-counts/${id}/template`,
  exportUrl: (id: number) => `/api/production/inventory-counts/${id}/export`,
  import: async (id: number, version: number, file: File) => {
    const body = new FormData();
    body.append('file', file);
    return request<{ count: InventoryCount }>(`/api/production/inventory-counts/${id}/import?version=${version}`, { method: 'POST', body });
  }
};
