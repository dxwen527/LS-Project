<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="history-toolbar">
        <div class="toolbar-left">
          <el-tag>订单 {{ filteredOrders.length }} / {{ orders.length }}</el-tag>
          <span class="muted">最近创建：{{ latestCreated || '暂无' }}</span>
        </div>
        <div class="toolbar-right">
          <el-input v-model.trim="query" clearable placeholder="搜索Word文档名称或订单编号" style="width: 280px" />
          <el-button :icon="Refresh" @click="loadOrders">刷新</el-button>
        </div>
      </div>
      <el-alert v-if="message" :title="message.text" :type="message.kind === 'ok' ? 'success' : 'warning'" show-icon :closable="false" />
      <el-table :data="paginatedOrders" border stripe style="margin-top: 12px">
        <el-table-column prop="order_number" label="订单编号" min-width="150" show-overflow-tooltip />
        <el-table-column label="尺寸" min-width="100" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.product_size) }}</template></el-table-column>
        <el-table-column label="型号" min-width="150" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.product_model) }}</template></el-table-column>
        <el-table-column label="类型" width="100" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.order_type) }}</template></el-table-column>
        <el-table-column label="订单数量" width="120" align="right" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.order_quantity) }}</template></el-table-column>
        <el-table-column label="交期" width="130" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.delivery_date) }}</template></el-table-column>
        <el-table-column label="BOM" width="120" align="center" show-overflow-tooltip>
          <template #default="{ row }"><el-button text type="primary" @click="openBomDialog(row)">关联BOM</el-button></template>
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
        v-if="filteredOrders.length"
        style="margin-top: 14px; justify-content: flex-end"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="filteredOrders.length"
        v-model:current-page="currentPage"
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

    <el-dialog v-model="bomDialogOpen" title="关联BOM" width="460px">
      <template v-if="bomOrder">
        <p class="muted">{{ bomOrder.order_number }}</p>
        <el-empty description="BOM明细表功能建设后在这里选择关联BOM" />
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
  loadOrderDetail,
  saveOrderWord,
  uploadOrderAttachment,
  type OrderAttachment,
  type OrderDraft,
  type OrderRecord
} from '../../api/contracts';
import { createBlankItem, fromDateInput, recalculateDraft, toDateInput, validateOrderDraft } from '../../composables/useOrderDraft';

const orders = ref<OrderRecord[]>([]);
const query = ref('');
const message = ref<{ text: string; kind: 'ok' | 'warn' } | null>(null);
const editingOrder = ref<OrderRecord | null>(null);
const editingDraft = ref<OrderDraft | null>(null);
const editorOpen = ref(false);
const applyBuyerStamp = ref(true);
const isFinalizing = ref(false);
const currentPage = ref(1);
const pageSize = 10;
const bomDialogOpen = ref(false);
const bomOrder = ref<OrderRecord | null>(null);
const attachmentDialogOpen = ref(false);
const attachmentOrder = ref<OrderRecord | null>(null);
const attachments = ref<OrderAttachment[]>([]);
const isUploading = ref(false);
const fileInput = ref<HTMLInputElement | null>(null);

const filteredOrders = computed(() => {
  const keyword = query.value.toLowerCase();
  if (!keyword) return orders.value;
  return orders.value.filter((order) =>
    `${displayOrderName(order)} ${order.source_pdf} ${order.order_number} ${order.product_model} ${order.customer_name}`.toLowerCase().includes(keyword)
  );
});
const latestCreated = computed(() => orders.value[0]?.created_at || '');
const paginatedOrders = computed(() => filteredOrders.value.slice((currentPage.value - 1) * pageSize, currentPage.value * pageSize));

watch(query, () => { currentPage.value = 1; });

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
    const response = await loadContractHistory();
    orders.value = response.orders;
    currentPage.value = 1;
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

function openBomDialog(order: OrderRecord): void {
  bomOrder.value = order;
  bomDialogOpen.value = true;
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
