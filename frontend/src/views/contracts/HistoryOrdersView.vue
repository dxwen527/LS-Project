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
        <el-table-column label="Word文档名称" min-width="180">
          <template #default="{ row }">{{ displayOrderName(row) }}</template>
        </el-table-column>
        <el-table-column prop="order_number" label="订单编号" min-width="150" />
        <el-table-column prop="created_at" label="创建时间" min-width="170" />
        <el-table-column prop="total_amount" label="合计金额" width="120" align="right" />
        <el-table-column label="下载" width="100" align="center">
          <template #default="{ row }"><el-link v-if="row.generated_files.docx" type="primary" :href="row.generated_files.docx">Word</el-link></template>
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
            <el-col :span="8"><el-form-item label="订单编号"><el-input v-model.trim="editingDraft.header.order_number" /></el-form-item></el-col>
            <el-col :span="8"><el-form-item label="生成的 Word 文档名称"><el-input v-model.trim="editingDraft.output_filename" /></el-form-item></el-col>
            <el-col :span="8"><el-form-item label="订单日期"><el-date-picker :model-value="toDateInput(editingDraft.header.order_date)" value-format="YYYY-MM-DD" type="date" style="width:100%" @update:model-value="updateHeaderDate('order_date', $event || '')" /></el-form-item></el-col>
          </el-row>
        </el-form>
        <LineItemsEditor :items="editingDraft.line_items" @add="editingDraft.line_items.push(createBlankItem(editingDraft.line_items.length + 1))" @remove="removeItem" @recalculate="undefined" />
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
  </div>
</template>

<script setup lang="ts">
import { Refresh } from '@element-plus/icons-vue';
import { ElMessage } from 'element-plus';
import { computed, onMounted, ref, watch } from 'vue';
import LineItemsEditor from '../../components/contracts/LineItemsEditor.vue';
import { loadContractHistory, loadOrderDetail, saveOrderWord, type OrderDraft, type OrderRecord } from '../../api/contracts';
import { createBlankItem, fromDateInput, toDateInput } from '../../composables/useOrderDraft';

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

const filteredOrders = computed(() => {
  const keyword = query.value.toLowerCase();
  if (!keyword) return orders.value;
  return orders.value.filter((order) => `${displayOrderName(order)} ${order.source_pdf} ${order.order_number}`.toLowerCase().includes(keyword));
});
const latestCreated = computed(() => orders.value[0]?.created_at || '');
const paginatedOrders = computed(() => filteredOrders.value.slice((currentPage.value - 1) * pageSize, currentPage.value * pageSize));

watch(query, () => { currentPage.value = 1; });

function normalizeDraftDates(current: OrderDraft): OrderDraft {
  current.header.contract_title ||= '委外加工订单';
  current.output_filename ||= current.source_pdf?.replace(/\.[^.]+$/, '') || current.generated_files.docx?.split('/').pop()?.replace(/\.docx$/, '') || current.header.order_number;
  current.header.buyer_signature_date ||= current.header.order_date;
  current.header.supplier_signature_date ||= '';
  return current;
}

function displayOrderName(order: OrderRecord): string {
  const docxName = order.generated_files.docx?.split('/').pop()?.replace(/\.docx$/, '');
  return docxName || order.source_pdf?.replace(/\.[^.]+$/, '') || order.order_number || '-';
}

function updateHeaderDate(field: 'order_date' | 'buyer_signature_date' | 'supplier_signature_date', value: string): void {
  if (!editingDraft.value) return;
  editingDraft.value.header[field] = fromDateInput(value);
}

function removeItem(index: number): void {
  editingDraft.value?.line_items.splice(index, 1);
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
  isFinalizing.value = true;
  try {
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

onMounted(() => { void loadOrders(); });
</script>
