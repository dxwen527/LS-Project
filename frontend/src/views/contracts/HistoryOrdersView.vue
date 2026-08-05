<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="history-toolbar">
        <div class="toolbar-left">
          <el-tag>订单 {{ orders.length }} / {{ totalOrders }}</el-tag>
          <span class="muted">最近创建：{{ latestCreated || '暂无' }}</span>
        </div>
        <div class="toolbar-right">
          <el-input v-model.trim="query" clearable placeholder="搜索Word文档名称或订单编号" style="width: 280px" />
          <el-button :icon="Refresh" @click="loadOrders">刷新</el-button>
        </div>
      </div>
      <el-alert v-if="message" :title="message.text" :type="message.kind === 'ok' ? 'success' : 'warning'" show-icon :closable="false" />
      <el-table :data="paginatedOrders" border stripe style="margin-top: 12px" @expand-change="handleExpandChange">
        <el-table-column type="expand" width="48">
          <template #default="{ row: order }">
            <div class="material-tracking-panel">
              <div class="material-tracking-header">
                <strong>物料追踪情况</strong>
                <div class="table-actions">
                  <el-button size="small" @click="addTrackingItem(order)">新增物料</el-button>
                  <el-button size="small" type="primary" :loading="isTrackingSaving(order)" @click="saveTrackingItems(order)">保存追踪</el-button>
                </div>
              </div>
              <el-skeleton v-if="isTrackingLoading(order)" :rows="3" animated />
              <el-table v-else :data="trackingFor(order)?.items || []" border :row-class-name="trackingRowClassName">
                <el-table-column label="物料名称" width="130">
                  <template #default="{ row: material }">
                    <el-input v-model.trim="material.material_name" placeholder="如 LCD" />
                  </template>
                </el-table-column>
                <el-table-column label="物料型号" min-width="220">
                  <template #default="{ row: material }"><el-input v-model.trim="material.material_model" /></template>
                </el-table-column>
                <el-table-column label="供应商料号" min-width="190">
                  <template #default="{ row: material }"><el-input v-model.trim="material.supplier_part_number" /></template>
                </el-table-column>
                <el-table-column label="供应商" min-width="180">
                  <template #default="{ row: material }"><el-input v-model.trim="material.supplier_name" /></template>
                </el-table-column>
                <el-table-column label="数量" width="120">
                  <template #default="{ row: material }"><el-input v-model.trim="material.quantity" inputmode="decimal" /></template>
                </el-table-column>
                <el-table-column label="单位" width="90">
                  <template #default="{ row: material }"><el-input v-model.trim="material.unit" /></template>
                </el-table-column>
                <el-table-column label="备注" min-width="160">
                  <template #default="{ row: material }"><el-input v-model.trim="material.remark" /></template>
                </el-table-column>
                <el-table-column label="操作" width="80" align="center">
                  <template #default="{ $index }"><el-button text type="danger" @click="removeTrackingItem(order, $index)">删除</el-button></template>
                </el-table-column>
              </el-table>
              <el-empty v-if="!isTrackingLoading(order) && !trackingFor(order)?.items.length" :description="trackingFor(order)?.message || '请手动填写需要追踪的物料和数量。'" />
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="order_number" label="订单编号" min-width="150" show-overflow-tooltip />
        <el-table-column label="尺寸" min-width="100" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.product_size) }}</template></el-table-column>
        <el-table-column label="型号" min-width="150" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.product_model) }}</template></el-table-column>
        <el-table-column label="类型" width="100" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.order_type) }}</template></el-table-column>
        <el-table-column label="订单数量" width="120" align="right" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.order_quantity) }}</template></el-table-column>
        <el-table-column label="交期" width="130" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.delivery_date) }}</template></el-table-column>
        <el-table-column label="BOM" width="120" align="center" show-overflow-tooltip>
          <template #default="{ row }">
            <el-button text :type="row.bom_id ? 'success' : 'primary'" @click="openBomDialog(row)">
              {{ row.bom_id ? '已关联BOM' : '关联BOM' }}
            </el-button>
          </template>
        </el-table-column>
        <el-table-column label="文件管理" width="120" align="center" show-overflow-tooltip>
          <template #default="{ row }"><el-button text type="primary" @click="openAttachmentDialog(row)">文件管理</el-button></template>
        </el-table-column>
        <el-table-column label="Word" width="90" align="center" show-overflow-tooltip>
          <template #default="{ row }"><el-link v-if="row.generated_files.docx" type="primary" :href="row.generated_files.docx">下载</el-link></template>
        </el-table-column>
        <el-table-column label="操作" width="190" align="center">
          <template #default="{ row }">
            <el-button size="small" :disabled="row.id === null || row.editable === false" @click="openEditor(row)">
              {{ row.editable === false ? '旧记录不可编辑' : '编辑/盖章' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-if="totalOrders"
        style="margin-top: 14px; justify-content: flex-end"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="totalOrders"
        v-model:current-page="currentPage"
        @current-change="loadOrders"
      />
    </el-card>

    <el-dialog v-model="editorOpen" title="编辑加工单并保存 Word" width="88%" top="5vh">
      <template v-if="editingDraft">
        <div class="stamp-row">
          <el-switch v-model="applyBuyerStamp" active-text="采购方盖章" inactive-text="不盖章" />
          <div class="stamp-preview" :class="{ disabled: !applyBuyerStamp }">隆深合同专用章</div>
        </div>
        <el-form label-position="top">
          <el-row :gutter="12">
            <el-col :span="8"><el-form-item label="订单编号" required><el-input v-model.trim="editingDraft.header.order_number" /></el-form-item></el-col>
            <el-col :span="8"><el-form-item label="生成的 Word 文档名称" required><el-input v-model.trim="editingDraft.output_filename" /></el-form-item></el-col>
            <el-col :span="8"><el-form-item label="订单日期" required><el-date-picker :model-value="toDateInput(editingDraft.header.order_date)" value-format="YYYY-MM-DD" type="date" style="width:100%" @update:model-value="updateHeaderDate('order_date', $event || '')" /></el-form-item></el-col>
          </el-row>
          <el-row :gutter="12">
            <el-col :span="8"><el-form-item label="客户" required><el-input v-model.trim="editingDraft.header.customer_name" /></el-form-item></el-col>
            <el-col :span="8"><el-form-item label="尺寸" required><el-input v-model.trim="editingDraft.header.product_size" /></el-form-item></el-col>
            <el-col :span="8"><el-form-item label="型号" required><el-input v-model.trim="editingDraft.header.product_model" /></el-form-item></el-col>
          </el-row>
          <el-row :gutter="12">
            <el-col :span="8">
              <el-form-item label="类型" required>
                <el-select v-model="editingDraft.header.order_type" clearable placeholder="请选择类型" style="width:100%">
                  <el-option label="模组" value="模组" />
                  <el-option label="总成" value="总成" />
                </el-select>
              </el-form-item>
            </el-col>
            <el-col :span="8"><el-form-item label="订单数量" required><el-input v-model.trim="editingDraft.header.order_quantity" inputmode="decimal" /></el-form-item></el-col>
            <el-col :span="8"><el-form-item label="交期" required><el-date-picker :model-value="toDateInput(editingDraft.header.delivery_date)" value-format="YYYY-MM-DD" type="date" style="width:100%" @update:model-value="updateHeaderDate('delivery_date', $event || '')" /></el-form-item></el-col>
          </el-row>
        </el-form>
        <LineItemsEditor :items="editingDraft.line_items" @add="editingDraft.line_items.push(createBlankItem(editingDraft.line_items.length + 1))" @remove="removeItem" @recalculate="recalculateEditingDraft" />
        <el-form label-position="top" style="margin-top: 14px">
          <el-form-item label="注意事项"><el-input v-model.trim="editingDraft.remark" type="textarea" :rows="3" /></el-form-item>
          <el-form-item label="包装备注"><el-input v-model.trim="editingDraft.package_remark" type="textarea" :rows="2" /></el-form-item>
        </el-form>
        <el-row :gutter="12">
          <el-col :span="12"><el-form-item label="采购方签章日期"><el-date-picker :model-value="toDateInput(editingDraft.header.buyer_signature_date)" value-format="YYYY-MM-DD" type="date" style="width:100%" @update:model-value="updateHeaderDate('buyer_signature_date', $event || '')" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="供货方签章日期"><el-date-picker :model-value="toDateInput(editingDraft.header.supplier_signature_date)" value-format="YYYY-MM-DD" type="date" style="width:100%" @update:model-value="updateHeaderDate('supplier_signature_date', $event || '')" /></el-form-item></el-col>
        </el-row>
      </template>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="editorOpen = false">取消</el-button>
          <el-button type="primary" :loading="isFinalizing" @click="finalize">保存 Word</el-button>
        </div>
      </template>
    </el-dialog>

    <el-dialog v-model="bomDialogOpen" title="关联BOM" width="1180px" class="bom-dialog">
      <template v-if="bomOrder">
        <div class="bom-link-toolbar">
          <div>
            <strong>{{ bomOrder.order_number }}</strong>
            <p class="muted">当前产品型号：{{ optionalText(bomOrder.product_model) }}，订单数量：{{ optionalText(bomOrder.order_quantity) }}</p>
          </div>
        </div>
        <el-tabs v-model="bomDialogTab" style="margin-top: 12px">
          <el-tab-pane v-if="linkedBom" label="BOM明细" name="detail">
            <div class="preview-toolbar">
              <el-button @click="downloadLinkedBom">下载Excel</el-button>
              <el-button @click="loadLinkedBom">刷新预览</el-button>
            </div>
            <el-table :data="bomPreviewRows" border stripe>
              <el-table-column prop="level" label="层级" width="80" align="right" show-overflow-tooltip />
              <el-table-column label="物料编码" min-width="260" show-overflow-tooltip>
                <template #default="{ row }">
                  <span :style="{ paddingLeft: `${Math.max(0, row.level - 1) * 14}px` }">{{ row.item_code }}</span>
                </template>
              </el-table-column>
              <el-table-column prop="specification" label="物料规格" min-width="260" show-overflow-tooltip />
              <el-table-column prop="quantity" label="单位用量" width="120" align="right" show-overflow-tooltip />
              <el-table-column prop="loss_rate" label="损耗率%" width="120" align="right" show-overflow-tooltip />
              <el-table-column prop="gross_quantity" label="毛需求" width="130" align="right" show-overflow-tooltip />
              <el-table-column prop="remark" label="备注" min-width="160" show-overflow-tooltip />
            </el-table>
          </el-tab-pane>
          <el-tab-pane label="更换关联" name="link">
            <div class="bom-search-row">
              <el-input v-model.trim="bomQuery" clearable placeholder="搜索BOM型号、父项编码或备注" style="width: 320px" @input="searchBomOptions" />
            </div>
            <el-table
              v-loading="isLoadingBomOptions"
              :data="bomOptions"
              border
              highlight-current-row
              style="margin-top: 12px"
              @current-change="selectBomOption"
            >
              <el-table-column label="选择" width="70" align="center">
                <template #default="{ row }">
                  <el-radio :model-value="selectedBomId" :label="row.id" @change="selectedBomId = row.id">&nbsp;</el-radio>
                </template>
              </el-table-column>
              <el-table-column label="产品型号" min-width="160" show-overflow-tooltip>
                <template #default="{ row }">{{ row.parent_item?.code || row.product_model }}</template>
              </el-table-column>
              <el-table-column label="产品规格" min-width="180" show-overflow-tooltip>
                <template #default="{ row }">{{ optionalText(row.parent_item?.specification || '') }}</template>
              </el-table-column>
              <el-table-column prop="product_model" label="BOM型号" min-width="150" show-overflow-tooltip />
              <el-table-column prop="component_count" label="一级子件数" width="100" align="right" />
              <el-table-column prop="updated_at" label="更新时间" width="170" show-overflow-tooltip />
            </el-table>
            <el-empty v-if="!isLoadingBomOptions && !bomOptions.length" description="暂无可关联BOM" />
          </el-tab-pane>
        </el-tabs>
      </template>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="bomDialogOpen = false">关闭</el-button>
          <el-button v-if="bomOrder?.bom_id" type="warning" plain :loading="isSavingBomLink" @click="saveBomLink(null)">取消关联</el-button>
          <el-button type="primary" :disabled="selectedBomId === null" :loading="isSavingBomLink" @click="saveBomLink(selectedBomId)">保存关联</el-button>
        </div>
      </template>
    </el-dialog>

    <el-dialog v-model="attachmentDialogOpen" title="文件管理" width="560px">
      <template v-if="attachmentOrder">
        <div class="table-actions">
          <el-button type="primary" :icon="Upload" :loading="isUploading" @click="fileInput?.click()">上传文件</el-button>
          <input ref="fileInput" type="file" style="display:none" @change="uploadSelectedAttachment" />
          <span class="muted">{{ attachmentOrder.order_number }}</span>
        </div>
        <el-table :data="attachments" border stripe style="margin-top: 12px">
          <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip />
          <el-table-column prop="created_at" label="上传时间" width="170" show-overflow-tooltip />
          <el-table-column label="操作" width="110" align="center">
            <template #default="{ row }">
              <el-button text type="danger" :icon="Delete" @click="removeAttachment(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!attachments.length" description="暂无文件" />
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Delete, Refresh, Upload } from '@element-plus/icons-vue';
import { ElMessage } from 'element-plus';
import { computed, onMounted, ref, watch } from 'vue';
import LineItemsEditor from '../../components/contracts/LineItemsEditor.vue';
import {
  deleteOrderAttachment,
  loadContractHistory,
  loadOrderAttachments,
  loadOrderBom,
  loadOrderBomOptions,
  loadOrderDetail,
  loadOrderMaterialTracking,
  saveOrderBomLink,
  saveOrderMaterialTracking,
  saveOrderWord,
  uploadOrderAttachment,
  type OrderAttachment,
  type OrderBomDetail,
  type OrderBomOption,
  type OrderDraft,
  type OrderMaterialTracking,
  type OrderMaterialTrackingItem,
  type OrderRecord
} from '../../api/contracts';
import { productionApi } from '../../api/production';
import { createBlankItem, fromDateInput, recalculateDraft, toDateInput, validateOrderDraft } from '../../composables/useOrderDraft';

type BomComponentRow = OrderBomDetail['components'][number];
type BomPreviewRow = {
  level: number;
  item_code: string;
  specification: string;
  quantity: string;
  loss_rate: string;
  gross_quantity: string;
  remark: string;
};

const orders = ref<OrderRecord[]>([]);
const query = ref('');
const message = ref<{ text: string; kind: 'ok' | 'warn' } | null>(null);
const editingOrder = ref<OrderRecord | null>(null);
const editingDraft = ref<OrderDraft | null>(null);
const editorOpen = ref(false);
const applyBuyerStamp = ref(true);
const isFinalizing = ref(false);
const currentPage = ref(1);
const pageSize = 15;
const totalOrders = ref(0);
const bomDialogOpen = ref(false);
const bomOrder = ref<OrderRecord | null>(null);
const linkedBom = ref<OrderBomDetail | null>(null);
const bomDialogTab = ref('link');
const bomOptions = ref<OrderBomOption[]>([]);
const bomQuery = ref('');
const selectedBomId = ref<number | null>(null);
const isLoadingBomOptions = ref(false);
const isSavingBomLink = ref(false);
const attachmentDialogOpen = ref(false);
const attachmentOrder = ref<OrderRecord | null>(null);
const attachments = ref<OrderAttachment[]>([]);
const isUploading = ref(false);
const fileInput = ref<HTMLInputElement | null>(null);
const trackingByOrder = ref<Record<number, OrderMaterialTracking>>({});
const trackingLoadingByOrder = ref<Record<number, boolean>>({});
const trackingSavingByOrder = ref<Record<number, boolean>>({});

const latestCreated = computed(() => orders.value[0]?.created_at || '');
const paginatedOrders = computed(() => orders.value);
const bomPreviewRows = computed(() => buildBomPreviewRows(linkedBom.value));

let queryTimer = 0;
watch(query, () => {
  currentPage.value = 1;
  window.clearTimeout(queryTimer);
  queryTimer = window.setTimeout(() => { void loadOrders(); }, 250);
});

function normalizeDraftDates(current: OrderDraft): OrderDraft {
  current.header.contract_title ||= '委外加工订单';
  current.output_filename ||= current.source_pdf?.replace(/\.[^.]+$/, '') || current.generated_files.docx?.split('/').pop()?.replace(/\.docx$/, '') || current.header.order_number;
  current.header.customer_name ||= '';
  current.header.product_size ||= '';
  current.header.product_model ||= '';
  current.header.order_type ||= '';
  current.header.order_quantity ||= '';
  current.header.delivery_date ||= '';
  current.header.buyer_signature_date ||= current.header.order_date;
  current.header.supplier_signature_date ||= '';
  return current;
}

function displayOrderName(order: OrderRecord): string {
  const docxName = order.generated_files.docx?.split('/').pop()?.replace(/\.docx$/, '');
  return docxName || order.source_pdf?.replace(/\.[^.]+$/, '') || order.order_number || '-';
}

function optionalText(value: string): string {
  return value || '-';
}

function itemLabel(item: { name: string; code: string; specification: string } | null | undefined): string {
  if (!item) return '-';
  return `${item.name} · ${item.code}`;
}

function buildBomPreviewRows(bom: OrderBomDetail | null): BomPreviewRow[] {
  if (!bom) return [];
  const components = bom.sections.flatMap((section) => section.components);
  const childrenByParent = new Map<number, BomComponentRow[]>();
  components.forEach((component) => {
    const children = childrenByParent.get(component.parent_item_id) || [];
    children.push(component);
    childrenByParent.set(component.parent_item_id, children);
  });
  const rows: BomPreviewRow[] = [];
  const visit = (parentItemId: number, level: number, parentGross: number, visiting: Set<number>) => {
    if (visiting.has(parentItemId)) return;
    visiting.add(parentItemId);
    (childrenByParent.get(parentItemId) || []).forEach((component) => {
      const quantity = Number(component.quantity || 0);
      const lossRate = Number(component.loss_rate || 0);
      const gross = parentGross * quantity * (1 + lossRate / 100);
      rows.push({
        level,
        item_code: itemLabel(component.component_item),
        specification: component.component_item?.specification || '-',
        quantity: component.quantity,
        loss_rate: component.loss_rate,
        gross_quantity: formatBomNumber(gross),
        remark: component.remark
      });
      visit(component.component_item_id, level + 1, gross, new Set(visiting));
    });
  };
  visit(bom.parent_item_id, 1, 1, new Set());
  return rows;
}

function formatBomNumber(value: number): string {
  if (!Number.isFinite(value)) return '0';
  return Number(value.toFixed(6)).toString();
}

function trackingFor(order: OrderRecord): OrderMaterialTracking | undefined {
  if (order.id === null) return undefined;
  return trackingByOrder.value[order.id];
}

function isTrackingLoading(order: OrderRecord): boolean {
  return order.id !== null && Boolean(trackingLoadingByOrder.value[order.id]);
}

function isTrackingSaving(order: OrderRecord): boolean {
  return order.id !== null && Boolean(trackingSavingByOrder.value[order.id]);
}

function trackingRowClassName({ row }: { row: OrderMaterialTrackingItem }): string {
  return row.material_name && row.quantity ? '' : 'missing-supplier-row';
}

async function handleExpandChange(order: OrderRecord): Promise<void> {
  if (order.id === null || trackingByOrder.value[order.id] || trackingLoadingByOrder.value[order.id]) return;
  trackingLoadingByOrder.value = { ...trackingLoadingByOrder.value, [order.id]: true };
  try {
    const tracking = await loadOrderMaterialTracking(order.id);
    trackingByOrder.value = { ...trackingByOrder.value, [order.id]: tracking };
  } catch (error) {
    trackingByOrder.value = {
      ...trackingByOrder.value,
      [order.id]: {
        order_id: order.id,
        product_model: order.product_model,
        quantity: order.order_quantity || '1',
        bom: null,
        items: [],
        message: error instanceof Error ? error.message : '物料追踪加载失败'
      }
    };
  } finally {
    trackingLoadingByOrder.value = { ...trackingLoadingByOrder.value, [order.id]: false };
  }
}

function emptyTrackingItem(): OrderMaterialTrackingItem {
  return {
    level: 1,
    material_name: '',
    material_model: '',
    supplier_part_number: '',
    supplier_id: null,
    supplier_name: '',
    unit: 'PCS',
    quantity: '',
    loss_rate: '',
    gross_quantity: '',
    remark: ''
  };
}

function ensureTracking(order: OrderRecord): OrderMaterialTracking {
  if (order.id === null) {
    return { order_id: 0, product_model: order.product_model, quantity: order.order_quantity || '', bom: null, items: [], message: '' };
  }
  if (!trackingByOrder.value[order.id]) {
    trackingByOrder.value = {
      ...trackingByOrder.value,
      [order.id]: { order_id: order.id, product_model: order.product_model, quantity: order.order_quantity || '', bom: null, items: [], message: '' }
    };
  }
  return trackingByOrder.value[order.id];
}

function addTrackingItem(order: OrderRecord): void {
  ensureTracking(order).items.push(emptyTrackingItem());
}

function removeTrackingItem(order: OrderRecord, index: number): void {
  ensureTracking(order).items.splice(index, 1);
}

async function saveTrackingItems(order: OrderRecord): Promise<void> {
  if (order.id === null) return;
  const tracking = ensureTracking(order);
  trackingSavingByOrder.value = { ...trackingSavingByOrder.value, [order.id]: true };
  try {
    const response = await saveOrderMaterialTracking(order.id, tracking.items);
    trackingByOrder.value = {
      ...trackingByOrder.value,
      [order.id]: { ...tracking, items: response.items, message: response.items.length ? '' : '请手动填写需要追踪的物料和数量。' }
    };
    ElMessage.success('物料追踪已保存。');
  } catch (error) {
    ElMessage.warning(error instanceof Error ? error.message : '物料追踪保存失败');
  } finally {
    trackingSavingByOrder.value = { ...trackingSavingByOrder.value, [order.id]: false };
  }
}

function updateHeaderDate(field: 'order_date' | 'buyer_signature_date' | 'supplier_signature_date' | 'delivery_date', value: string): void {
  if (!editingDraft.value) return;
  editingDraft.value.header[field] = fromDateInput(value);
}

function removeItem(index: number): void {
  editingDraft.value?.line_items.splice(index, 1);
  recalculateEditingDraft();
}

function recalculateEditingDraft(): void {
  if (editingDraft.value) recalculateDraft(editingDraft.value);
}

async function loadOrders(): Promise<void> {
  try {
    const response = await loadContractHistory({ page: currentPage.value, pageSize, query: query.value });
    orders.value = response.items || response.orders;
    totalOrders.value = response.total;
  } catch (error) {
    orders.value = [];
    message.value = { text: error instanceof Error ? error.message : '历史加工单加载失败', kind: 'warn' };
  }
}

async function openEditor(order: OrderRecord): Promise<void> {
  if (order.id === null) return;
  message.value = null;
  try {
    const response = await loadOrderDetail(order.id);
    if (!response.editable || !response.draft) {
      message.value = { text: response.message || '旧记录缺少可编辑草稿，请重新生成后再编辑。', kind: 'warn' };
      return;
    }
    editingOrder.value = response.record;
    editingDraft.value = normalizeDraftDates(response.draft);
    applyBuyerStamp.value = true;
    editorOpen.value = true;
  } catch (error) {
    message.value = { text: error instanceof Error ? error.message : '加工单详情加载失败', kind: 'warn' };
  }
}

async function finalize(): Promise<void> {
  if (!editingOrder.value?.id || !editingDraft.value) return;
  const validationError = validateOrderDraft(editingDraft.value);
  if (validationError) {
    ElMessage.warning(validationError);
    return;
  }
  isFinalizing.value = true;
  try {
    recalculateEditingDraft();
    await saveOrderWord(editingOrder.value.id, editingDraft.value, applyBuyerStamp.value);
    ElMessage.success('保存完成，Word 已更新。');
    editorOpen.value = false;
    await loadOrders();
  } catch (error) {
    ElMessage.warning(error instanceof Error ? error.message : '保存 Word 失败');
  } finally {
    isFinalizing.value = false;
  }
}

async function openBomDialog(order: OrderRecord): Promise<void> {
  bomOrder.value = order;
  linkedBom.value = null;
  bomDialogTab.value = order.bom_id ? 'detail' : 'link';
  bomQuery.value = order.product_model || '';
  selectedBomId.value = order.bom_id;
  bomOptions.value = [];
  bomDialogOpen.value = true;
  if (order.bom_id) await loadLinkedBom();
  await loadBomOptions();
}

async function loadLinkedBom(): Promise<void> {
  if (!bomOrder.value?.id) return;
  try {
    linkedBom.value = (await loadOrderBom(bomOrder.value.id)).bom;
    if (!linkedBom.value) bomDialogTab.value = 'link';
  } catch (error) {
    linkedBom.value = null;
    bomDialogTab.value = 'link';
    ElMessage.warning(error instanceof Error ? error.message : 'BOM详情加载失败');
  }
}

function downloadLinkedBom(): void {
  if (!linkedBom.value) return;
  triggerDownload(productionApi.downloadBomUrl(linkedBom.value.id, bomOrder.value?.order_quantity || '1'));
}

function triggerDownload(url: string): void {
  const link = document.createElement('a');
  link.href = url;
  link.download = '';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

function searchBomOptions(): void {
  void loadBomOptions();
}

async function loadBomOptions(): Promise<void> {
  if (!bomOrder.value?.id) return;
  isLoadingBomOptions.value = true;
  try {
    const response = await loadOrderBomOptions(bomOrder.value.id, { page: 1, pageSize: 20, query: bomQuery.value });
    bomOptions.value = response.items;
  } catch (error) {
    bomOptions.value = [];
    ElMessage.warning(error instanceof Error ? error.message : 'BOM列表加载失败');
  } finally {
    isLoadingBomOptions.value = false;
  }
}

function selectBomOption(row: OrderBomOption | null): void {
  if (row) selectedBomId.value = row.id;
}

async function saveBomLink(bomId: number | null): Promise<void> {
  if (!bomOrder.value?.id) return;
  isSavingBomLink.value = true;
  try {
    const response = await saveOrderBomLink(bomOrder.value.id, bomId);
    const index = orders.value.findIndex((order) => order.id === response.record.id);
    if (index >= 0) orders.value[index] = response.record;
    linkedBom.value = response.bom;
    selectedBomId.value = response.record.bom_id;
    bomDialogTab.value = response.record.bom_id ? 'detail' : 'link';
    ElMessage.success(bomId ? 'BOM已关联。' : 'BOM关联已取消。');
  } catch (error) {
    ElMessage.warning(error instanceof Error ? error.message : 'BOM关联保存失败');
  } finally {
    isSavingBomLink.value = false;
  }
}

async function openAttachmentDialog(order: OrderRecord): Promise<void> {
  if (!order.id) return;
  attachmentOrder.value = order;
  attachmentDialogOpen.value = true;
  await loadAttachments();
}

async function loadAttachments(): Promise<void> {
  if (!attachmentOrder.value?.id) return;
  try {
    attachments.value = (await loadOrderAttachments(attachmentOrder.value.id, 'file')).items;
  } catch (error) {
    attachments.value = [];
    ElMessage.warning(error instanceof Error ? error.message : '文件加载失败');
  }
}

async function uploadSelectedAttachment(event: Event): Promise<void> {
  if (!attachmentOrder.value?.id) return;
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  isUploading.value = true;
  try {
    await uploadOrderAttachment(attachmentOrder.value.id, 'file', file);
    input.value = '';
    ElMessage.success('文件已上传。');
    await loadAttachments();
  } catch (error) {
    ElMessage.warning(error instanceof Error ? error.message : '文件上传失败');
  } finally {
    isUploading.value = false;
  }
}

async function removeAttachment(attachment: OrderAttachment): Promise<void> {
  if (!attachmentOrder.value?.id) return;
  try {
    await deleteOrderAttachment(attachmentOrder.value.id, attachment.id);
    ElMessage.success('文件已删除。');
    await loadAttachments();
  } catch (error) {
    ElMessage.warning(error instanceof Error ? error.message : '文件删除失败');
  }
}

onMounted(() => { void loadOrders(); });
</script>

<style scoped>
.material-tracking-panel {
  background: #f8fafc;
  padding: 16px 20px;
}

.material-tracking-header {
  align-items: center;
  display: flex;
  justify-content: flex-start;
  margin-bottom: 10px;
}

.material-tracking-header strong {
  color: #1f2937;
  font-size: 15px;
  line-height: 32px;
  margin-right: 12px;
}

.material-tracking-header .table-actions {
  align-items: center;
  display: flex;
  gap: 8px;
}

.material-tracking-header :deep(.el-button) {
  margin-left: 0;
}

.bom-link-toolbar {
  align-items: flex-start;
  display: flex;
  gap: 16px;
  justify-content: space-between;
}

.bom-link-toolbar p {
  margin: 4px 0 0;
}

.preview-toolbar {
  align-items: center;
  display: flex;
  justify-content: flex-end;
  margin-bottom: 10px;
}

:deep(.missing-supplier-row) {
  background: #fef2f2;
  color: #b91c1c;
}
</style>
