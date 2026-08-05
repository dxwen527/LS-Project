<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="finished-summary">
        <div><span>本月出货</span><strong>{{ responseSummary.month_shipment_quantity }}</strong></div>
        <div><span>本月退货</span><strong>{{ responseSummary.month_return_quantity }}</strong></div>
        <div><span>本月售后补货</span><strong>{{ responseSummary.month_after_sales_quantity }}</strong></div>
        <div><span>待确认草稿</span><strong>{{ responseSummary.draft_count }}</strong></div>
      </div>

      <div class="management-toolbar finished-toolbar">
        <div class="toolbar-left">
          <el-button v-if="canSave" type="primary" :icon="Plus" @click="openCreate">新增记录</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
          <el-button v-if="canExport" :icon="Download" @click="exportRows">导出Excel</el-button>
        </div>
      </div>
      <div class="finished-filters">
        <el-input v-model.trim="query" clearable placeholder="客户、单号、经办人、备注" />
        <el-input v-model.trim="productFilter" clearable placeholder="产品名称或型号" />
        <el-select v-model="businessTypeFilter" clearable placeholder="业务类型">
          <el-option v-for="type in businessTypes" :key="type" :label="type" :value="type" />
        </el-select>
        <el-select v-model="statusFilter" clearable placeholder="状态">
          <el-option v-for="status in statuses" :key="status" :label="status" :value="status" />
        </el-select>
        <el-date-picker v-model="dateRange" type="daterange" value-format="YYYY-MM-DD" start-placeholder="开始日期" end-placeholder="结束日期" />
        <el-input v-model.trim="reasonFilter" clearable placeholder="售后原因/问题描述" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

      <el-table :data="records" border stripe style="margin-top: 12px">
        <el-table-column prop="record_no" label="流水号" width="130" show-overflow-tooltip />
        <el-table-column label="类型" width="96" align="center">
          <template #default="{ row }"><el-tag :type="businessTag(row.business_type)">{{ row.business_type }}</el-tag></template>
        </el-table-column>
        <el-table-column label="状态" width="90" align="center">
          <template #default="{ row }"><el-tag :type="statusTag(row.status)">{{ row.status }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="business_date" label="业务日期" width="112" />
        <el-table-column prop="document_no" label="单号" min-width="150" show-overflow-tooltip />
        <el-table-column prop="customer_name" label="客户" min-width="150" show-overflow-tooltip />
        <el-table-column prop="item_count" label="明细" width="70" align="right" />
        <el-table-column prop="total_quantity" label="总数量" width="90" align="right" />
        <el-table-column prop="operator" label="经办人" width="100" show-overflow-tooltip />
        <el-table-column prop="attachment_count" label="附件" width="70" align="right" />
        <el-table-column prop="created_at" label="创建时间" width="170" show-overflow-tooltip />
        <el-table-column label="操作" width="260" align="center" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="openDetail(row)">查看/编辑</el-button>
            <el-button v-if="canConfirm && row.status === '草稿'" size="small" type="success" @click="confirmRecord(row)">确认</el-button>
            <el-button v-if="canVoid && row.status !== '已作废'" size="small" type="warning" @click="voidRecord(row)">作废</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-if="total"
        style="margin-top: 14px; justify-content: flex-end"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="total"
        v-model:current-page="page"
        @current-change="load"
      />
    </el-card>

    <el-row :gutter="12" class="summary-row">
      <el-col :span="8"><SummaryTable title="按客户汇总" :rows="customerSummary" first-label="客户" first-key="customer_name" /></el-col>
      <el-col :span="8"><SummaryTable title="按产品汇总" :rows="productSummary" first-label="产品型号" first-key="product_model" /></el-col>
      <el-col :span="8"><SummaryTable title="按原因汇总" :rows="reasonSummary" first-label="原因" first-key="issue_reason" /></el-col>
    </el-row>

    <el-dialog v-model="editing" :title="form.id ? '查看/编辑成品流转记录' : '新增成品流转记录'" width="92%" top="4vh" :close-on-click-modal="false">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="6">
            <el-form-item label="业务类型" required>
              <el-select v-model="form.business_type" style="width:100%">
                <el-option v-for="type in businessTypes" :key="type" :label="type" :value="type" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="6"><el-form-item label="业务日期" required><el-date-picker v-model="form.business_date" type="date" value-format="YYYY-MM-DD" style="width:100%" /></el-form-item></el-col>
          <el-col :span="6"><el-form-item label="单号" required><el-input v-model.trim="form.document_no" /></el-form-item></el-col>
          <el-col :span="6"><el-form-item label="状态"><el-input v-model="form.status" disabled /></el-form-item></el-col>
          <el-col :span="6">
            <el-form-item label="客户名称" required>
              <el-autocomplete v-model.trim="form.customer_name" :fetch-suggestions="queryCustomerNames" value-key="value" style="width:100%" />
            </el-form-item>
          </el-col>
          <el-col :span="6"><el-form-item label="联系人"><el-input v-model.trim="form.contact_name" /></el-form-item></el-col>
          <el-col :span="6"><el-form-item label="联系电话"><el-input v-model.trim="form.contact_phone" /></el-form-item></el-col>
          <el-col :span="6"><el-form-item label="经办人"><el-input v-model.trim="form.operator" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="售后原因/问题描述"><el-input v-model.trim="form.issue_reason" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="备注"><el-input v-model.trim="form.remark" /></el-form-item></el-col>
        </el-row>
      </el-form>

      <div class="table-actions">
        <strong>成品明细</strong>
        <el-button v-if="isDraft && canSave" type="primary" link :icon="Plus" @click="addItem">新增明细</el-button>
      </div>
      <el-table :data="form.items" border style="margin-top: 8px">
        <el-table-column label="存货" min-width="220">
          <template #default="{ row }">
            <el-select v-model="row.inventory_item_id" :disabled="!isDraft || !canSave" clearable filterable placeholder="可选择存货" style="width:100%" @change="applyInventory(row)">
              <el-option v-for="item in finishedInventoryItems" :key="item.id" :label="inventoryLabel(item)" :value="item.id" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="产品名称" width="120"><template #default="{ row }"><el-input v-model.trim="row.product_name" :disabled="!isDraft || !canSave" /></template></el-table-column>
        <el-table-column label="型号/规格" min-width="180"><template #default="{ row }"><el-input v-model.trim="row.product_model" :disabled="!isDraft || !canSave" /></template></el-table-column>
        <el-table-column label="类别" width="110">
          <template #default="{ row }">
            <el-select v-model="row.product_category" :disabled="!isDraft || !canSave" style="width:100%">
              <el-option label="模组" value="模组" />
              <el-option label="总成" value="总成" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="数量" width="110"><template #default="{ row }"><el-input v-model.trim="row.quantity" :disabled="!isDraft || !canSave" inputmode="decimal" /></template></el-table-column>
        <el-table-column label="单位" width="90"><template #default="{ row }"><el-input v-model.trim="row.unit" :disabled="!isDraft || !canSave" /></template></el-table-column>
        <el-table-column label="备注" min-width="140"><template #default="{ row }"><el-input v-model.trim="row.remark" :disabled="!isDraft || !canSave" /></template></el-table-column>
        <el-table-column v-if="isDraft && canSave" label="操作" width="80" align="center"><template #default="{ $index }"><el-button link type="danger" @click="removeItem($index)">删除</el-button></template></el-table-column>
      </el-table>

      <div v-if="form.id" class="attachment-panel">
        <div class="table-actions">
          <strong>附件</strong>
          <el-button v-if="canAttachment" type="primary" link :icon="Upload" @click="fileInput?.click()">上传附件</el-button>
          <input ref="fileInput" type="file" style="display:none" @change="uploadAttachment" />
        </div>
        <el-table :data="attachments" border>
          <el-table-column prop="filename" label="文件名" min-width="220" show-overflow-tooltip />
          <el-table-column prop="created_at" label="上传时间" width="170" />
          <el-table-column label="操作" width="130" align="center">
            <template #default="{ row }">
              <el-link type="primary" :href="productionApi.finishedGoodsAttachmentDownloadUrl(form.id, row.id)">下载</el-link>
              <el-button v-if="canAttachment" link type="danger" @click="deleteAttachment(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <template #footer>
        <div class="dialog-footer">
          <el-button v-if="form.id && isDraft && canDelete" type="danger" @click="deleteDraft">删除草稿</el-button>
          <el-button @click="editing = false">关闭</el-button>
          <el-button v-if="isDraft && canSave" type="primary" :loading="saving" @click="save">保存</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Download, Plus, Refresh, Upload } from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, defineComponent, h, onMounted, reactive, ref, watch } from 'vue';
import type { AccountUser } from '../../api/accounts';
import { productionApi, type FinishedGoodsAttachment, type FinishedGoodsBusinessType, type FinishedGoodsItem, type FinishedGoodsPayload, type FinishedGoodsRecord, type FinishedGoodsStatus, type FinishedGoodsSummary, type InventoryItem } from '../../api/production';
import { canAccess } from '../../composables/usePermissions';

const props = defineProps<{ user: AccountUser }>();

const SummaryTable = defineComponent({
  props: {
    title: { type: String, required: true },
    rows: { type: Array as () => Array<Record<string, string | number>>, required: true },
    firstLabel: { type: String, required: true },
    firstKey: { type: String, required: true }
  },
  setup(componentProps) {
    return () => h('div', { class: 'summary-card' }, [
      h('strong', componentProps.title),
      h('table', [
        h('thead', [h('tr', [h('th', componentProps.firstLabel), h('th', '数量'), h('th', '单据')])]),
        h('tbody', componentProps.rows.length
          ? componentProps.rows.map((row) => h('tr', [h('td', String(row[componentProps.firstKey] || '-')), h('td', String(row.quantity || '0')), h('td', String(row.record_count || 0))]))
          : [h('tr', [h('td', { colspan: 3 }, '暂无数据')])])
      ])
    ]);
  }
});

const records = ref<FinishedGoodsRecord[]>([]);
const inventoryItems = ref<InventoryItem[]>([]);
const businessTypes = ref<FinishedGoodsBusinessType[]>(['出货', '退货', '售后补货']);
const statuses = ref<FinishedGoodsStatus[]>(['草稿', '已确认', '已作废']);
const responseSummary = ref<FinishedGoodsSummary>({ month_shipment_quantity: '0', month_return_quantity: '0', month_after_sales_quantity: '0', draft_count: 0 });
const customerSummary = ref<Array<{ customer_name: string; quantity: string; record_count: number }>>([]);
const productSummary = ref<Array<{ product_model: string; quantity: string; record_count: number }>>([]);
const reasonSummary = ref<Array<{ issue_reason: string; quantity: string; record_count: number }>>([]);
const attachments = ref<FinishedGoodsAttachment[]>([]);
const query = ref('');
const productFilter = ref('');
const reasonFilter = ref('');
const businessTypeFilter = ref<FinishedGoodsBusinessType | ''>('');
const statusFilter = ref<FinishedGoodsStatus | ''>('');
const dateRange = ref<[string, string] | ''>('');
const page = ref(1);
const pageSize = 15;
const total = ref(0);
const error = ref('');
const editing = ref(false);
const saving = ref(false);
const fileInput = ref<HTMLInputElement | null>(null);
const form = reactive<FinishedGoodsPayload & { id: number }>({
  id: 0,
  business_type: '出货',
  status: '草稿',
  business_date: today(),
  document_no: '',
  customer_name: '',
  contact_name: '',
  contact_phone: '',
  operator: '',
  remark: '',
  issue_reason: '',
  items: []
});

const canSave = computed(() => canAccess(props.user, 'action_finished_goods_save'));
const canConfirm = computed(() => canAccess(props.user, 'action_finished_goods_confirm'));
const canVoid = computed(() => canAccess(props.user, 'action_finished_goods_void'));
const canDelete = computed(() => canAccess(props.user, 'action_finished_goods_delete'));
const canAttachment = computed(() => canAccess(props.user, 'action_finished_goods_attachment'));
const canExport = computed(() => canAccess(props.user, 'action_finished_goods_export'));
const isDraft = computed(() => form.status === '草稿');
const finishedInventoryItems = computed(() => inventoryItems.value.filter((item) => ['LCM', 'ZC'].includes(item.name)));
const inventoryById = computed(() => new Map(inventoryItems.value.map((item) => [item.id, item])));

let filterTimer = 0;
watch([query, productFilter, businessTypeFilter, statusFilter, dateRange, reasonFilter], () => {
  page.value = 1;
  window.clearTimeout(filterTimer);
  filterTimer = window.setTimeout(() => { void load(); }, 250);
});

function today(): string {
  const now = new Date();
  return `${now.getFullYear()}-${`${now.getMonth() + 1}`.padStart(2, '0')}-${`${now.getDate()}`.padStart(2, '0')}`;
}

function queryParams() {
  return {
    page: page.value,
    pageSize,
    query: query.value,
    product: productFilter.value,
    business_type: businessTypeFilter.value || undefined,
    status: statusFilter.value || undefined,
    date_from: Array.isArray(dateRange.value) ? dateRange.value[0] : undefined,
    date_to: Array.isArray(dateRange.value) ? dateRange.value[1] : undefined,
    issue_reason: reasonFilter.value
  };
}

function businessTag(type: FinishedGoodsBusinessType): 'success' | 'warning' | 'danger' {
  if (type === '出货') return 'success';
  if (type === '退货') return 'warning';
  return 'danger';
}

function statusTag(status: FinishedGoodsStatus): 'info' | 'success' | 'warning' {
  if (status === '已确认') return 'success';
  if (status === '已作废') return 'warning';
  return 'info';
}

function inventoryLabel(item: InventoryItem): string {
  const spec = item.specification ? ` / ${item.specification}` : '';
  return `${item.name} · ${item.code}${spec}`;
}

function blankItem(): FinishedGoodsItem {
  return { inventory_item_id: null, product_name: '', product_model: '', product_category: '总成', quantity: '', unit: 'PCS', remark: '' };
}

function resetForm(): void {
  Object.assign(form, {
    id: 0,
    business_type: '出货',
    status: '草稿',
    business_date: today(),
    document_no: '',
    customer_name: '',
    contact_name: '',
    contact_phone: '',
    operator: props.user.name || '',
    remark: '',
    issue_reason: '',
    items: [blankItem()]
  });
  attachments.value = [];
}

function formPayload(): FinishedGoodsPayload {
  return {
    business_type: form.business_type,
    status: form.status,
    business_date: form.business_date,
    document_no: form.document_no,
    customer_name: form.customer_name,
    contact_name: form.contact_name,
    contact_phone: form.contact_phone,
    operator: form.operator,
    remark: form.remark,
    issue_reason: form.issue_reason,
    items: form.items
  };
}

function validateForm(): string {
  if (!form.business_type || !form.business_date || !form.document_no || !form.customer_name) return '请填写业务类型、业务日期、单号和客户名称';
  if (!form.items.length) return '请至少填写一条成品明细';
  const invalid = form.items.find((item) => !item.product_name || !item.product_model || !item.product_category || !item.quantity || !item.unit);
  return invalid ? '请补全成品明细的名称、型号、类别、数量和单位' : '';
}

async function load(): Promise<void> {
  try {
    error.value = '';
    const [typeResponse, statusResponse, inventoryResponse, recordResponse] = await Promise.all([
      productionApi.finishedGoodsBusinessTypes(),
      productionApi.finishedGoodsStatuses(),
      productionApi.listInventory({ all: true }),
      productionApi.listFinishedGoods(queryParams())
    ]);
    businessTypes.value = typeResponse.items;
    statuses.value = statusResponse.items;
    inventoryItems.value = inventoryResponse.items;
    records.value = recordResponse.items;
    total.value = recordResponse.total;
    responseSummary.value = recordResponse.summary;
    customerSummary.value = recordResponse.customer_summary;
    productSummary.value = recordResponse.product_summary;
    reasonSummary.value = recordResponse.reason_summary;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '成品流转记录加载失败';
  }
}

function openCreate(): void {
  resetForm();
  editing.value = true;
}

async function openDetail(row: FinishedGoodsRecord): Promise<void> {
  try {
    const detail = await productionApi.getFinishedGoods(row.id);
    Object.assign(form, { ...detail.record, items: detail.record.items.length ? detail.record.items : [blankItem()] });
    attachments.value = detail.attachments;
    editing.value = true;
  } catch (exception) {
    ElMessage.warning(exception instanceof Error ? exception.message : '记录详情加载失败');
  }
}

function addItem(): void {
  form.items.push(blankItem());
}

function removeItem(index: number): void {
  form.items.splice(index, 1);
  if (!form.items.length) form.items.push(blankItem());
}

function applyInventory(row: FinishedGoodsItem): void {
  if (!row.inventory_item_id) return;
  const item = inventoryById.value.get(row.inventory_item_id);
  if (!item) return;
  row.product_name = item.name;
  row.product_model = item.code || item.specification;
  row.product_category = item.name === 'LCM' ? '模组' : '总成';
  row.unit = item.unit || 'PCS';
}

async function save(): Promise<void> {
  const validation = validateForm();
  if (validation) {
    ElMessage.warning(validation);
    return;
  }
  saving.value = true;
  try {
    if (form.id) await productionApi.updateFinishedGoods(form.id, formPayload());
    else {
      const response = await productionApi.createFinishedGoods(formPayload());
      form.id = response.record.id;
    }
    ElMessage.success('成品流转记录已保存。');
    editing.value = false;
    await load();
  } catch (exception) {
    ElMessage.warning(exception instanceof Error ? exception.message : '保存失败');
  } finally {
    saving.value = false;
  }
}

async function confirmRecord(row: FinishedGoodsRecord): Promise<void> {
  await productionApi.confirmFinishedGoods(row.id);
  ElMessage.success('记录已确认。');
  await load();
}

async function voidRecord(row: FinishedGoodsRecord): Promise<void> {
  await ElMessageBox.confirm(`确认作废“${row.record_no || row.document_no}”？`, '作废确认', { type: 'warning' });
  await productionApi.voidFinishedGoods(row.id);
  ElMessage.success('记录已作废。');
  await load();
}

async function deleteDraft(): Promise<void> {
  if (!form.id) return;
  await ElMessageBox.confirm('确认删除这条草稿记录？', '删除确认', { type: 'warning' });
  await productionApi.deleteFinishedGoods(form.id);
  ElMessage.success('草稿已删除。');
  editing.value = false;
  await load();
}

async function uploadAttachment(event: Event): Promise<void> {
  if (!form.id) return;
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  await productionApi.uploadFinishedGoodsAttachment(form.id, file);
  input.value = '';
  attachments.value = (await productionApi.listFinishedGoodsAttachments(form.id)).items;
  ElMessage.success('附件已上传。');
}

async function deleteAttachment(row: FinishedGoodsAttachment): Promise<void> {
  if (!form.id) return;
  await productionApi.deleteFinishedGoodsAttachment(form.id, row.id);
  attachments.value = (await productionApi.listFinishedGoodsAttachments(form.id)).items;
  ElMessage.success('附件已删除。');
}

async function queryCustomerNames(keyword: string, callback: (items: Array<{ value: string }>) => void): Promise<void> {
  const response = await productionApi.customerNames(keyword);
  callback(response.items.map((value) => ({ value })));
}

function exportRows(): void {
  window.location.href = productionApi.exportFinishedGoodsUrl(queryParams());
}

onMounted(load);
</script>

<style scoped>
.finished-summary {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}

.finished-summary > div,
.summary-card {
  border: 1px solid #dbe3ee;
  border-radius: 8px;
  background: #fff;
  padding: 12px;
}

.finished-summary span {
  display: block;
  color: #64748b;
  font-size: 13px;
}

.finished-summary strong {
  display: block;
  margin-top: 6px;
  font-size: 22px;
}

.finished-toolbar {
  margin-bottom: 12px;
}

.finished-filters {
  display: grid;
  grid-template-columns: 1.2fr 1.1fr 130px 120px 260px 1.2fr;
  gap: 10px;
}

.summary-row {
  margin-top: 12px;
}

.summary-card table {
  width: 100%;
  margin-top: 8px;
  border-collapse: collapse;
  font-size: 13px;
}

.summary-card th,
.summary-card td {
  border-bottom: 1px solid #edf2f7;
  padding: 7px 4px;
  text-align: left;
}

.attachment-panel {
  margin-top: 16px;
}
</style>
