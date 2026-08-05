export interface InventoryItem {
  id: number;
  created_at: string;
  name: string;
  code: string;
  specification: string;
  supplier_id: number;
  supplier_name: string;
  unit: string;
  quantity: string;
  remark: string;
}

export type InventoryItemCreatePayload = Omit<InventoryItem, 'id' | 'created_at' | 'supplier_name'>;
export type InventoryItemUpdatePayload = Omit<InventoryItemCreatePayload, 'quantity'>;

export interface BomItemSummary {
  id: number;
  name: string;
  code: string;
  specification: string;
  supplier_id?: number;
  unit: string;
}

export interface BomComponent {
  id?: number;
  parent_item_id: number;
  parent_item?: BomItemSummary | null;
  section: string;
  component_item_id: number;
  component_item: BomItemSummary | null;
  quantity: string;
  loss_rate: string;
  remark: string;
}

export interface BomRecord {
  id: number;
  parent_item_id: number;
  parent_item: BomItemSummary | null;
  product_model: string;
  remark: string;
  components: BomComponent[];
  sections: Array<{
    section: string;
    parent_item_id: number;
    parent_item: BomItemSummary | null;
    components: BomComponent[];
  }>;
  component_count: number;
  created_at: string;
  updated_at: string;
}

export type BomListRecord = Omit<BomRecord, 'components'>;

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

type ListQueryParams = ListParams & {
  all?: boolean;
  status?: string;
  movement_type?: string;
  business_date?: string;
  business_type?: string;
  date_from?: string;
  date_to?: string;
  product?: string;
  issue_reason?: string;
};

export interface BomPayload {
  parent_item_id: number;
  product_model: string;
  remark: string;
  components: Array<{
    parent_item_id: number;
    section: string;
    component_item_id: number;
    quantity: string;
    loss_rate: string;
    remark: string;
  }>;
}

export interface BomExpansionRow {
  level: number;
  item: BomItemSummary;
  quantity: string;
  loss_rate: string;
  gross_quantity: string;
  remark: string;
}

export type SampleDeliveryStatus = '已完成' | '跟进中';
export type SampleStatus = '跟进中' | '已出样' | '已量产';
export type InventoryMovementType = '入库' | '出库' | '调整';
export type FinishedGoodsBusinessType = '出货' | '退货' | '售后补货';
export type FinishedGoodsStatus = '草稿' | '已确认' | '已作废';

export interface SampleMaterial {
  id?: number;
  sample_id?: number;
  material_name: string;
  material_model: string;
  supplier_part_number: string;
  supplier_id: number | null;
  supplier_name: string;
  delivery_status: SampleDeliveryStatus;
}

export interface SampleRecord {
  id: number;
  sequence: string;
  start_date: string;
  customer: string;
  size: string;
  model: string;
  category: string;
  quantity: string;
  customer_required_date: string;
  sample_status: SampleStatus;
  production_note: string;
  materials: SampleMaterial[];
  completion_status: '已到齐' | '未到齐';
  created_at: string;
  updated_at: string;
}

export type SampleMaterialPayload = Omit<SampleMaterial, 'id' | 'sample_id' | 'supplier_name'>;
export type SamplePayload = Omit<SampleRecord, 'id' | 'sequence' | 'materials' | 'completion_status' | 'created_at' | 'updated_at'> & {
  materials: SampleMaterialPayload[];
};

export interface InventoryMovement {
  id: number;
  movement_no: string;
  movement_type: InventoryMovementType;
  item_id: number;
  item_name: string;
  item_code: string;
  item_specification: string;
  item_unit: string;
  quantity: string;
  change_quantity: string;
  before_quantity: string;
  after_quantity: string;
  business_date: string;
  operator: string;
  remark: string;
  created_at: string;
}

export interface InventoryMovementPayload {
  movement_type: InventoryMovementType;
  item_id: number;
  quantity: string;
  business_date: string;
  operator: string;
  remark: string;
}

export interface FinishedGoodsItem {
  id?: number;
  record_id?: number;
  inventory_item_id: number | null;
  product_name: string;
  product_model: string;
  product_category: '模组' | '总成';
  quantity: string;
  unit: string;
  remark: string;
}

export interface FinishedGoodsRecord {
  id: number;
  record_no: string;
  business_type: FinishedGoodsBusinessType;
  status: FinishedGoodsStatus;
  business_date: string;
  document_no: string;
  customer_name: string;
  contact_name: string;
  contact_phone: string;
  operator: string;
  remark: string;
  issue_reason: string;
  items: FinishedGoodsItem[];
  total_quantity: string;
  item_count: number;
  attachment_count: number;
  created_at: string;
  updated_at: string;
}

export type FinishedGoodsPayload = Omit<FinishedGoodsRecord, 'id' | 'record_no' | 'total_quantity' | 'item_count' | 'attachment_count' | 'created_at' | 'updated_at'>;

export interface FinishedGoodsAttachment {
  id: number;
  record_id: number;
  filename: string;
  stored_filename: string;
  created_at: string;
}

export interface FinishedGoodsSummary {
  month_shipment_quantity: string;
  month_return_quantity: string;
  month_after_sales_quantity: string;
  draft_count: number;
}

export type FinishedGoodsListResponse = PaginatedResponse<FinishedGoodsRecord> & {
  summary: FinishedGoodsSummary;
  customer_summary: Array<{ customer_name: string; quantity: string; record_count: number }>;
  product_summary: Array<{ product_name: string; product_model: string; quantity: string; record_count: number }>;
  reason_summary: Array<{ issue_reason: string; quantity: string; record_count: number }>;
};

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

function listQuery(params: ListQueryParams = {}): string {
  const search = new URLSearchParams();
  if (params.page) search.set('page', String(params.page));
  if (params.pageSize) search.set('page_size', String(params.pageSize));
  if (params.query) search.set('q', params.query);
  Object.entries(params).forEach(([key, value]) => {
    if (['page', 'pageSize', 'query'].includes(key) || value === undefined || value === '') return;
    search.set(key, String(value));
  });
  const suffix = search.toString();
  return suffix ? `?${suffix}` : '';
}

export const productionApi = {
  names: () => request<{ items: string[] }>('/api/production/inventory-names'),
  units: () => request<{ items: string[] }>('/api/production/inventory-units'),
  movementTypes: () => request<{ items: InventoryMovementType[] }>('/api/production/inventory-movement-types'),
  movementItems: () => request<{ items: InventoryItem[] }>('/api/production/inventory-movement-items'),
  finishedGoodsBusinessTypes: () => request<{ items: FinishedGoodsBusinessType[] }>('/api/production/finished-goods-business-types'),
  finishedGoodsStatuses: () => request<{ items: FinishedGoodsStatus[] }>('/api/production/finished-goods-statuses'),
  sampleMaterialNames: () => request<{ items: string[] }>('/api/production/sample-material-names'),
  sampleCategories: () => request<{ items: string[] }>('/api/production/sample-categories'),
  sampleStatuses: () => request<{ items: SampleDeliveryStatus[] }>('/api/production/sample-statuses'),
  sampleProductionStatuses: () => request<{ items: SampleStatus[] }>('/api/production/sample-production-statuses'),
  listInventory: (params: ListParams & { all?: boolean } = {}) => request<PaginatedResponse<InventoryItem> | { items: InventoryItem[] }>(`/api/production/inventory-items${listQuery(params)}`),
  createInventory: (payload: InventoryItemCreatePayload) => request<{ item: InventoryItem }>('/api/production/inventory-items', json('POST', payload)),
  updateInventory: (id: number, payload: InventoryItemUpdatePayload) => request<{ item: InventoryItem }>(`/api/production/inventory-items/${id}`, json('PATCH', payload)),
  deleteInventory: (id: number) => request<{ ok: boolean }>(`/api/production/inventory-items/${id}`, { method: 'DELETE' }),
  listBoms: (params: ListParams = {}) => request<PaginatedResponse<BomListRecord>>(`/api/production/boms${listQuery(params)}`),
  getBom: (id: number) => request<{ bom: BomRecord }>(`/api/production/boms/${id}`),
  createBom: (payload: BomPayload) => request<{ bom: BomRecord }>('/api/production/boms', json('POST', payload)),
  updateBom: (id: number, payload: BomPayload) => request<{ bom: BomRecord }>(`/api/production/boms/${id}`, json('PATCH', payload)),
  deleteBom: (id: number) => request<{ ok: boolean }>(`/api/production/boms/${id}`, { method: 'DELETE' }),
  expandBom: (id: number, quantity = '1') => request<{ items: BomExpansionRow[] }>(`/api/production/boms/${id}/expand?quantity=${encodeURIComponent(quantity)}`),
  downloadBomUrl: (id: number, quantity = '1') => `/api/production/boms/${id}/download?quantity=${encodeURIComponent(quantity)}`,
  listSamples: (params: ListParams & { status?: string } = {}) => request<PaginatedResponse<SampleRecord>>(`/api/production/samples${listQuery(params)}`),
  createSample: (payload: SamplePayload) => request<{ sample: SampleRecord }>('/api/production/samples', json('POST', payload)),
  updateSample: (id: number, payload: SamplePayload) => request<{ sample: SampleRecord }>(`/api/production/samples/${id}`, json('PATCH', payload)),
  deleteSample: (id: number) => request<{ ok: boolean }>(`/api/production/samples/${id}`, { method: 'DELETE' }),
  listMovements: (params: ListParams & { movement_type?: string; business_date?: string } = {}) => request<PaginatedResponse<InventoryMovement>>(`/api/production/inventory-movements${listQuery(params)}`),
  createMovement: (payload: InventoryMovementPayload) => request<{ movement: InventoryMovement }>('/api/production/inventory-movements', json('POST', payload)),
  deleteMovement: (id: number) => request<{ ok: boolean }>(`/api/production/inventory-movements/${id}`, { method: 'DELETE' }),
  listFinishedGoods: (params: ListParams & { business_type?: string; status?: string; date_from?: string; date_to?: string; product?: string; issue_reason?: string } = {}) => request<FinishedGoodsListResponse>(`/api/production/finished-goods-records${listQuery(params)}`),
  getFinishedGoods: (id: number) => request<{ record: FinishedGoodsRecord; attachments: FinishedGoodsAttachment[] }>(`/api/production/finished-goods-records/${id}`),
  createFinishedGoods: (payload: FinishedGoodsPayload) => request<{ record: FinishedGoodsRecord }>('/api/production/finished-goods-records', json('POST', payload)),
  updateFinishedGoods: (id: number, payload: FinishedGoodsPayload) => request<{ record: FinishedGoodsRecord }>(`/api/production/finished-goods-records/${id}`, json('PATCH', payload)),
  confirmFinishedGoods: (id: number) => request<{ record: FinishedGoodsRecord }>(`/api/production/finished-goods-records/${id}/confirm`, json('POST')),
  voidFinishedGoods: (id: number) => request<{ record: FinishedGoodsRecord }>(`/api/production/finished-goods-records/${id}/void`, json('POST')),
  deleteFinishedGoods: (id: number) => request<{ ok: boolean }>(`/api/production/finished-goods-records/${id}`, { method: 'DELETE' }),
  customerNames: (query = '') => request<{ items: string[] }>(`/api/production/finished-goods-records/customer-names${query ? `?q=${encodeURIComponent(query)}` : ''}`),
  listFinishedGoodsAttachments: (id: number) => request<{ items: FinishedGoodsAttachment[] }>(`/api/production/finished-goods-records/${id}/attachments`),
  uploadFinishedGoodsAttachment: (id: number, file: File) => {
    const data = new FormData();
    data.append('file', file);
    return request<{ attachment: FinishedGoodsAttachment }>(`/api/production/finished-goods-records/${id}/attachments`, { method: 'POST', body: data });
  },
  finishedGoodsAttachmentDownloadUrl: (id: number, attachmentId: number) => `/api/production/finished-goods-records/${id}/attachments/${attachmentId}/download`,
  deleteFinishedGoodsAttachment: (id: number, attachmentId: number) => request<{ ok: boolean }>(`/api/production/finished-goods-records/${id}/attachments/${attachmentId}`, { method: 'DELETE' }),
  exportFinishedGoodsUrl: (params: ListParams & { business_type?: string; status?: string; date_from?: string; date_to?: string; product?: string; issue_reason?: string } = {}) => `/api/production/finished-goods-records/export${listQuery(params)}`
};
