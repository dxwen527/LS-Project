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

export type InventoryItemPayload = Omit<InventoryItem, 'id' | 'created_at' | 'supplier_name'>;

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

export const productionApi = {
  names: () => request<{ items: string[] }>('/api/production/inventory-names'),
  units: () => request<{ items: string[] }>('/api/production/inventory-units'),
  listInventory: () => request<{ items: InventoryItem[] }>('/api/production/inventory-items'),
  createInventory: (payload: InventoryItemPayload) => request<{ item: InventoryItem }>('/api/production/inventory-items', json('POST', payload)),
  updateInventory: (id: number, payload: InventoryItemPayload) => request<{ item: InventoryItem }>(`/api/production/inventory-items/${id}`, json('PATCH', payload)),
  deleteInventory: (id: number) => request<{ ok: boolean }>(`/api/production/inventory-items/${id}`, { method: 'DELETE' })
};
