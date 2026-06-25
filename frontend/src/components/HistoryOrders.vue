<template>
  <section class="history-page">
    <div class="history-toolbar">
      <div class="history-stats">
        <span>订单 {{ filteredOrders.length }} / {{ orders.length }}</span>
        <span>最近创建：{{ latestCreated || '暂无' }}</span>
      </div>
      <div class="history-tools">
        <input v-model.trim="query" type="search" placeholder="搜索原始订单文件或订单编号" />
        <button type="button" @click="loadOrders">刷新</button>
      </div>
    </div>

    <div v-if="message" class="notice" :class="message.kind" v-html="message.text"></div>

    <section class="panel history-panel">
      <div v-if="!orders.length" class="empty">暂无历史订单。</div>
      <div v-else class="table-wrap">
        <table class="history-table">
          <thead>
            <tr>
              <th>原始订单文件</th>
              <th>订单编号</th>
              <th>创建时间</th>
              <th>合计金额</th>
              <th>下载</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="order in paginatedOrders" :key="`${order.id}-${order.source_pdf}`">
              <td>{{ order.source_pdf || '-' }}</td>
              <td>{{ order.order_number || '-' }}</td>
              <td>{{ order.created_at || '-' }}</td>
              <td>{{ order.total_amount || '-' }}</td>
              <td class="links">
                <a v-if="order.generated_files.docx" :href="order.generated_files.docx">Word</a>
              </td>
              <td>
                <button type="button" :disabled="order.id === null || order.editable === false" @click="openEditor(order)">
                  {{ order.editable === false ? '旧记录不可编辑' : '编辑/盖章并保存 Word' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <footer v-if="filteredOrders.length" class="history-pagination" aria-label="历史订单分页">
        <span>显示 {{ pageStart }}-{{ pageEnd }} 条，共 {{ filteredOrders.length }} 条</span>
        <div class="pagination-actions">
          <button type="button" aria-label="上一页" :disabled="currentPage === 1" @click="goToPage(currentPage - 1)">上一页</button>
          <span>第 {{ currentPage }} / {{ totalPages }} 页</span>
          <button type="button" aria-label="下一页" :disabled="currentPage === totalPages" @click="goToPage(currentPage + 1)">下一页</button>
        </div>
      </footer>
    </section>

    <div v-if="editingDraft && editingOrder" class="modal-backdrop" role="dialog" aria-modal="true">
      <section class="preview-modal">
        <header>
          <div>
            <p class="eyebrow">历史订单编辑</p>
            <h2>编辑合同并保存 Word</h2>
          </div>
          <button class="icon-button" type="button" aria-label="关闭编辑" @click="closeEditor">×</button>
        </header>
        <p class="preview-copy">保存会覆盖当前 Word。采购方盖章默认开启。</p>

        <div class="stamp-control">
          <label class="toggle-row">
            <input v-model="applyBuyerStamp" type="checkbox" />
            采购方盖章
          </label>
          <div class="stamp-preview" :class="{ disabled: !applyBuyerStamp }">隆深合同专用章</div>
        </div>

        <div class="word-preview">
          <div class="preview-title">委外加工订单</div>
          <div class="preview-meta">
            <label>订单编号<input v-model.trim="editingDraft.header.order_number" /></label>
            <label>生成的 Word 文档名称<input v-model.trim="editingDraft.output_filename" /></label>
            <label>订单日期<input :value="toDateInput(editingDraft.header.order_date)" type="date" @input="updateHeaderDate('order_date', $event)" /></label>
          </div>

          <div class="table-wrap preview-table-wrap">
            <table class="preview-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>物料名称</th>
                  <th>规格</th>
                  <th>单位</th>
                  <th>数量</th>
                  <th>单价/含税</th>
                  <th>金额/元</th>
                  <th>交期</th>
                  <th>备注</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(item, index) in editingDraft.line_items" :key="`history-edit-${index}`">
                  <td><input v-model.trim="item.index" /></td>
                  <td><input v-model.trim="item.product_name" /></td>
                  <td><textarea v-model.trim="item.description" rows="2"></textarea></td>
                  <td><input v-model.trim="item.unit" /></td>
                  <td><input v-model.trim="item.quantity" /></td>
                  <td><input v-model.trim="item.unit_price" /></td>
                  <td><input v-model.trim="item.amount" /></td>
                  <td><input :value="toDateInput(item.delivery_date)" type="date" @input="updateDeliveryDate(item, $event)" /></td>
                  <td><textarea v-model.trim="item.remark" rows="2"></textarea></td>
                </tr>
                <tr class="attention-row">
                  <td colspan="2">注意事项</td>
                  <td colspan="7"><textarea v-model.trim="editingDraft.remark" rows="2"></textarea></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="preview-notes">
            <label>包装备注<textarea v-model.trim="editingDraft.package_remark" rows="2"></textarea></label>
            <label>合计金额<input v-model.trim="editingDraft.total_amount" /></label>
          </div>

          <section class="preview-section">
            <h3>说明</h3>
            <div v-if="editingDraft.explanation_lines.length" class="explanation-list">
              <label v-for="(_, index) in editingDraft.explanation_lines" :key="`history-explanation-${index}`">
                第 {{ index + 1 }} 条
                <textarea v-model.trim="editingDraft.explanation_lines[index]" rows="2"></textarea>
              </label>
            </div>
            <p v-else class="empty">未识别到说明内容。</p>
          </section>

          <section class="preview-section">
            <h3>签章</h3>
            <div class="signature-grid">
              <div>
                <b>采购方签章</b>
                <span>签名：袁叶</span>
                <label>日期<input :value="toDateInput(editingDraft.header.buyer_signature_date)" type="date" @input="updateHeaderDate('buyer_signature_date', $event)" /></label>
              </div>
              <div>
                <b>供货方签章</b>
                <span>签名：</span>
                <label>日期<input :value="toDateInput(editingDraft.header.supplier_signature_date)" type="date" @input="updateHeaderDate('supplier_signature_date', $event)" /></label>
              </div>
            </div>
          </section>
        </div>

        <div class="actions">
          <button type="button" @click="closeEditor" :disabled="isFinalizing">取消</button>
          <button class="primary" type="button" @click="finalize" :disabled="isFinalizing">
            {{ isFinalizing ? '正在保存 Word...' : '保存 Word' }}
          </button>
        </div>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import {
  loadContractHistory,
  loadOrderDetail,
  saveOrderWord,
  type LineItem,
  type OrderDraft,
  type OrderRecord
} from '../api/contracts';

const orders = ref<OrderRecord[]>([]);
const query = ref('');
const message = ref<{ text: string; kind: 'ok' | 'warn' } | null>(null);
const editingOrder = ref<OrderRecord | null>(null);
const editingDraft = ref<OrderDraft | null>(null);
const applyBuyerStamp = ref(true);
const isFinalizing = ref(false);
const currentPage = ref(1);
const pageSize = 10;

const filteredOrders = computed(() => {
  const keyword = query.value.toLowerCase();
  if (!keyword) return orders.value;
  return orders.value.filter((order) =>
    `${order.source_pdf} ${order.order_number}`.toLowerCase().includes(keyword)
  );
});

const latestCreated = computed(() => orders.value[0]?.created_at || '');
const totalPages = computed(() => Math.max(1, Math.ceil(filteredOrders.value.length / pageSize)));
const paginatedOrders = computed(() => {
  const start = (currentPage.value - 1) * pageSize;
  return filteredOrders.value.slice(start, start + pageSize);
});
const pageStart = computed(() => (filteredOrders.value.length ? (currentPage.value - 1) * pageSize + 1 : 0));
const pageEnd = computed(() => Math.min(currentPage.value * pageSize, filteredOrders.value.length));

watch(query, () => {
  currentPage.value = 1;
});

watch(totalPages, (pages) => {
  if (currentPage.value > pages) currentPage.value = pages;
});

function goToPage(page: number): void {
  currentPage.value = Math.min(Math.max(page, 1), totalPages.value);
}

function normalizeDraftDates(current: OrderDraft): OrderDraft {
  current.header.contract_title ||= '委外加工订单';
  current.output_filename ||= current.source_pdf?.replace(/\.[^.]+$/, '') || current.header.order_number;
  current.header.buyer_signature_date ||= current.header.order_date;
  current.header.supplier_signature_date ||= '';
  return current;
}

function toDateInput(value: string): string {
  return value ? value.replaceAll('/', '-') : '';
}

function fromDateInput(value: string): string {
  return value ? value.replaceAll('-', '/') : '';
}

function updateHeaderDate(field: 'order_date' | 'buyer_signature_date' | 'supplier_signature_date', event: Event): void {
  if (!editingDraft.value) return;
  editingDraft.value.header[field] = fromDateInput((event.target as HTMLInputElement).value);
}

function updateDeliveryDate(item: LineItem, event: Event): void {
  item.delivery_date = fromDateInput((event.target as HTMLInputElement).value);
}

async function loadOrders(): Promise<void> {
  try {
    const response = await loadContractHistory();
    orders.value = response.orders;
    currentPage.value = 1;
  } catch (error) {
    orders.value = [];
    message.value = { text: error instanceof Error ? error.message : '历史订单加载失败', kind: 'warn' };
  }
}

async function openEditor(order: OrderRecord): Promise<void> {
  if (order.id === null) return;
  message.value = null;
  try {
    const response = await loadOrderDetail(order.id);
    if (!response.editable || !response.draft) {
      message.value = { text: response.message || '旧记录缺少可编辑草稿，请重新上传生成后再编辑。', kind: 'warn' };
      return;
    }
    editingOrder.value = response.record;
    editingDraft.value = normalizeDraftDates(response.draft);
    applyBuyerStamp.value = true;
  } catch (error) {
    message.value = { text: error instanceof Error ? error.message : '订单详情加载失败', kind: 'warn' };
  }
}

function closeEditor(): void {
  editingOrder.value = null;
  editingDraft.value = null;
}

async function finalize(): Promise<void> {
  if (!editingOrder.value?.id || !editingDraft.value) return;
  isFinalizing.value = true;
  message.value = { text: '正在保存 Word...', kind: 'warn' };
  try {
    await saveOrderWord(editingOrder.value.id, editingDraft.value, applyBuyerStamp.value);
    message.value = { text: '保存完成，Word 已更新。', kind: 'ok' };
    closeEditor();
    await loadOrders();
  } catch (error) {
    message.value = { text: error instanceof Error ? error.message : '保存 Word 失败', kind: 'warn' };
  } finally {
    isFinalizing.value = false;
  }
}

onMounted(() => {
  void loadOrders();
});
</script>
