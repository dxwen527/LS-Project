export interface PurchaseOrderLine {
  product_name: string;
  description: string;
  unit: string;
  quantity: string;
  unit_price: string;
  amount: string;
  delivery_date: string;
}

export interface PurchaseOrderDraft {
  order_number: string;
  supplier_id: number;
  buyer_signature: string;
  buyer_signature_date: string;
  supplier_signature_date: string;
  remark: string;
  attention: string;
  line_items: PurchaseOrderLine[];
  total_amount: string;
}

export interface PurchaseBuyer {
  company_name: string;
  contact_name: string;
  phone: string;
  address: string;
}

export interface PurchaseSupplier {
  id: number;
  company_name: string;
  contact_name: string;
  phone: string;
  address: string;
}

export interface PurchaseOrderRecord {
  id: number;
  created_at: string;
  updated_at: string;
  order_number: string;
  supplier_id: number;
  supplier_name: string;
  total_amount: string;
  word_filename: string;
  generated_files: { docx: string };
}

export interface PurchaseOrderDetail {
  record: PurchaseOrderRecord;
  draft: PurchaseOrderDraft;
  supplier: PurchaseSupplier;
  buyer: PurchaseBuyer;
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
  const value = search.toString();
  return value ? `?${value}` : '';
}

export const purchaseOrdersApi = {
  defaults: (businessDate?: string) => request<{ buyer: PurchaseBuyer; draft: PurchaseOrderDraft }>(`/api/purchase-orders/defaults${businessDate ? `?business_date=${businessDate}` : ''}`),
  suppliers: () => request<{ items: PurchaseSupplier[] }>('/api/purchase-orders/suppliers'),
  list: (params: ListParams = {}) => request<PaginatedResponse<PurchaseOrderRecord>>(`/api/purchase-orders${listQuery(params)}`),
  detail: (id: number) => request<PurchaseOrderDetail>(`/api/purchase-orders/${id}`),
  preview: (draft: PurchaseOrderDraft) => request<{ generated_files: { docx: string }; draft: PurchaseOrderDraft }>('/api/purchase-orders/preview', json('POST', { draft })),
  generate: (draft: PurchaseOrderDraft) => request<PurchaseOrderDetail>('/api/purchase-orders/generate', json('POST', { draft })),
  saveWord: (id: number, draft: PurchaseOrderDraft) => request<PurchaseOrderDetail>(`/api/purchase-orders/${id}/save-word`, json('POST', { draft }))
};
