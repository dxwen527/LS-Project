export interface OrderHeader {
  contract_title: string;
  order_number: string;
  order_date: string;
  customer_name: string;
  product_size: string;
  product_model: string;
  order_type: string;
  order_quantity: string;
  delivery_date: string;
  buyer_signature_date: string;
  supplier_signature_date: string;
  buyer_name: string;
  buyer_contact: string;
  buyer_tel: string;
  buyer_address: string;
  supplier_name: string;
  supplier_contact: string;
  supplier_tel: string;
  supplier_address: string;
  payment_terms: string;
  delivery_address: string;
}

export interface LineItem {
  index: string;
  product_name: string;
  description: string;
  unit: string;
  quantity: string;
  unit_price: string;
  amount: string;
  delivery_date: string;
  remark: string;
}

export interface GeneratedFiles {
  docx: string | null;
}

export interface OrderDraft {
  header: OrderHeader;
  line_items: LineItem[];
  remark: string;
  package_remark: string;
  total_amount: string;
  total_amount_upper?: string;
  output_filename: string;
  explanation_lines: string[];
  source_pdf: string;
  generated_files: GeneratedFiles;
  field_confidence: Record<string, string>;
  warnings: string[];
}

export interface OrderRecord {
  id: number | null;
  created_at: string;
  order_number: string;
  total_amount: string;
  source_pdf: string;
  generated_files: GeneratedFiles;
  customer_name: string;
  product_size: string;
  product_model: string;
  order_type: string;
  order_quantity: string;
  delivery_date: string;
  bom_id: number | null;
  editable?: boolean;
}

export interface OrderAttachment {
  id: number;
  order_id: number;
  kind: 'bom' | 'file';
  filename: string;
  created_at: string;
}

export interface OrderMaterialTrackingItem {
  id?: number;
  order_id?: number;
  level: number;
  material_name: string;
  material_model: string;
  supplier_part_number: string;
  supplier_id: number | null;
  supplier_name: string;
  unit: string;
  quantity: string;
  loss_rate: string;
  gross_quantity: string;
  remark: string;
}

export interface OrderMaterialTracking {
  order_id: number;
  product_model: string;
  quantity: string;
  bom: {
    id: number;
    product_model: string;
    parent_item?: { name: string; code: string; specification: string; unit: string } | null;
  } | null;
  items: OrderMaterialTrackingItem[];
  message: string;
}

export interface OrderBomOption {
  id: number;
  parent_item_id: number;
  parent_item: { id: number; name: string; code: string; specification: string; unit: string } | null;
  product_model: string;
  remark: string;
  component_count: number;
  updated_at: string;
}

export interface OrderBomDetail extends OrderBomOption {
  components: Array<{
    id?: number;
    parent_item_id: number;
    parent_item?: { id: number; name: string; code: string; specification: string; unit: string } | null;
    section: string;
    component_item_id: number;
    component_item: { id: number; name: string; code: string; specification: string; unit: string } | null;
    quantity: string;
    loss_rate: string;
    remark: string;
  }>;
  sections: Array<{
    section: string;
    parent_item_id: number;
    parent_item: { id: number; name: string; code: string; specification: string; unit: string } | null;
    components: OrderBomDetail['components'];
  }>;
}

export interface GenerateResponse {
  generated_files: GeneratedFiles;
}

export interface HistoryResponse {
  orders: OrderRecord[];
  items: OrderRecord[];
  total: number;
  page: number;
  page_size: number;
  restricted_fields: Array<'customer_name' | 'total_amount'>;
}

export interface OrderDetailResponse {
  record: OrderRecord;
  draft: OrderDraft | null;
  editable: boolean;
  message: string | null;
}

export interface ListParams {
  page?: number;
  pageSize?: number;
  query?: string;
}

function listQuery(params: ListParams = {}): string {
  const search = new URLSearchParams();
  if (params.page) search.set('page', String(params.page));
  if (params.pageSize) search.set('page_size', String(params.pageSize));
  if (params.query) search.set('q', params.query);
  const value = search.toString();
  return value ? `?${value}` : '';
}

async function readJson<T>(response: Response): Promise<T> {
  const payload = await response.json();
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('auth-expired'));
    throw new Error(payload.error || '请求失败');
  }
  return payload as T;
}

export async function generateContract(draft: OrderDraft): Promise<GenerateResponse> {
  return readJson<GenerateResponse>(
    await fetch('/api/contracts/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ draft })
    })
  );
}

export async function previewContract(draft: OrderDraft): Promise<GenerateResponse> {
  return readJson<GenerateResponse>(
    await fetch('/api/contracts/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ draft })
    })
  );
}

export async function loadContractHistory(params: ListParams = {}): Promise<HistoryResponse> {
  return readJson<HistoryResponse>(await fetch(`/api/contracts/orders${listQuery(params)}`));
}

export async function loadOrderDetail(orderId: number): Promise<OrderDetailResponse> {
  return readJson<OrderDetailResponse>(await fetch(`/api/contracts/orders/${orderId}`));
}

export async function loadOrderMaterialTracking(orderId: number): Promise<OrderMaterialTracking> {
  return readJson<OrderMaterialTracking>(await fetch(`/api/contracts/orders/${orderId}/material-tracking`));
}

export async function saveOrderMaterialTracking(orderId: number, items: OrderMaterialTrackingItem[]): Promise<{ items: OrderMaterialTrackingItem[] }> {
  return readJson<{ items: OrderMaterialTrackingItem[] }>(
    await fetch(`/api/contracts/orders/${orderId}/material-tracking`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items })
    })
  );
}

export async function loadOrderBom(orderId: number): Promise<{ bom: OrderBomDetail | null }> {
  return readJson<{ bom: OrderBomDetail | null }>(await fetch(`/api/contracts/orders/${orderId}/bom`));
}

export async function loadOrderBomOptions(orderId: number, params: ListParams = {}): Promise<{ items: OrderBomOption[]; total: number; page: number; page_size: number }> {
  return readJson<{ items: OrderBomOption[]; total: number; page: number; page_size: number }>(
    await fetch(`/api/contracts/orders/${orderId}/bom-options${listQuery(params)}`)
  );
}

export async function saveOrderBomLink(orderId: number, bomId: number | null): Promise<{ record: OrderRecord; bom: OrderBomDetail | null }> {
  return readJson<{ record: OrderRecord; bom: OrderBomDetail | null }>(
    await fetch(`/api/contracts/orders/${orderId}/bom`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bom_id: bomId })
    })
  );
}

export async function saveOrderWord(
  orderId: number,
  draft: OrderDraft,
  applyBuyerStamp: boolean
): Promise<OrderDetailResponse & GenerateResponse> {
  return readJson<OrderDetailResponse & GenerateResponse>(
    await fetch(`/api/contracts/orders/${orderId}/save-word`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ draft, apply_buyer_stamp: applyBuyerStamp })
    })
  );
}

export async function loadOrderAttachments(orderId: number, kind: 'bom' | 'file'): Promise<{ items: OrderAttachment[] }> {
  return readJson<{ items: OrderAttachment[] }>(await fetch(`/api/contracts/orders/${orderId}/attachments?kind=${kind}`));
}

export async function uploadOrderAttachment(orderId: number, kind: 'bom' | 'file', file: File): Promise<{ attachment: OrderAttachment }> {
  const form = new FormData();
  form.append('kind', kind);
  form.append('file', file);
  return readJson<{ attachment: OrderAttachment }>(
    await fetch(`/api/contracts/orders/${orderId}/attachments`, { method: 'POST', body: form })
  );
}

export async function deleteOrderAttachment(orderId: number, attachmentId: number): Promise<{ ok: boolean }> {
  return readJson<{ ok: boolean }>(
    await fetch(`/api/contracts/orders/${orderId}/attachments/${attachmentId}`, { method: 'DELETE' })
  );
}
