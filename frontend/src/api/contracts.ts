export interface OrderHeader {
  contract_title: string;
  order_number: string;
  order_date: string;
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
  editable?: boolean;
}

export interface ParseResponse {
  draft: OrderDraft;
}

export interface GenerateResponse {
  generated_files: GeneratedFiles;
}

export interface HistoryResponse {
  orders: OrderRecord[];
}

export interface OrderDetailResponse {
  record: OrderRecord;
  draft: OrderDraft | null;
  editable: boolean;
  message: string | null;
}

async function readJson<T>(response: Response): Promise<T> {
  const payload = await response.json();
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('auth-expired'));
    throw new Error(payload.error || '请求失败');
  }
  return payload as T;
}

// Keep every contract-related HTTP call behind this small API boundary so the
// Vue components can stay focused on interaction state and form editing.
export async function parseContractPdf(file: File): Promise<ParseResponse> {
  const form = new FormData();
  form.append('file', file);
  return readJson<ParseResponse>(await fetch('/api/contracts/parse', { method: 'POST', body: form }));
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

export async function loadContractHistory(): Promise<HistoryResponse> {
  return readJson<HistoryResponse>(await fetch('/api/contracts/orders'));
}

export async function loadOrderDetail(orderId: number): Promise<OrderDetailResponse> {
  return readJson<OrderDetailResponse>(await fetch(`/api/contracts/orders/${orderId}`));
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
