<template>
  <el-dialog v-model="visible" :title="dialogTitle" width="min(1280px, 96vw)" :close-on-click-modal="false" @closed="reset">
    <div v-loading="loading">
      <template v-if="createMode">
        <el-form label-position="top">
          <el-row :gutter="12">
            <el-col :xs="24" :sm="12"><el-form-item label="盘点主题" required><el-input v-model.trim="createForm.title" /></el-form-item></el-col>
            <el-col :xs="24" :sm="6"><el-form-item label="盘点模式" required><el-select v-model="createForm.mode" style="width:100%"><el-option label="明盘" value="明盘" /><el-option label="盲盘" value="盲盘" /></el-select></el-form-item></el-col>
            <el-col :xs="24" :sm="6"><el-form-item label="盘点负责人" required><el-select v-model="createForm.assignee_user_id" filterable style="width:100%"><el-option v-for="item in assignees" :key="item.id" :label="`${item.name}（${item.username}）`" :value="item.id" /></el-select></el-form-item></el-col>
            <el-col :xs="24" :sm="8"><el-form-item label="物料类别"><el-select v-model="createForm.categories" multiple collapse-tags clearable style="width:100%"><el-option v-for="name in inventoryNames" :key="name" :label="name" :value="name" /></el-select></el-form-item></el-col>
            <el-col :xs="24" :sm="8"><el-form-item label="供应商"><el-select v-model="createForm.supplier_ids" multiple collapse-tags clearable filterable style="width:100%"><el-option v-for="item in suppliers" :key="item.id" :label="item.company_name" :value="item.id" /></el-select></el-form-item></el-col>
            <el-col :xs="24" :sm="8"><el-form-item label="库存范围"><el-select v-model="createForm.stock_status" style="width:100%"><el-option label="全部物料" value="all" /><el-option label="仅有库存" value="positive" /><el-option label="仅零库存" value="zero" /></el-select></el-form-item></el-col>
          </el-row>
          <el-form-item label="备注"><el-input v-model.trim="createForm.remark" type="textarea" :rows="3" /></el-form-item>
        </el-form>
      </template>

      <template v-else-if="count">
        <div class="detail-head">
          <div><strong>{{ count.count_no }}</strong><span>{{ count.title }}</span></div>
          <div class="head-tags"><el-tag effect="plain">{{ count.mode }}</el-tag><el-tag :type="statusType(count.status)">{{ count.status }}</el-tag></div>
        </div>
        <el-descriptions :column="4" border class="detail-descriptions">
          <el-descriptions-item label="创建人">{{ count.creator_name }}</el-descriptions-item>
          <el-descriptions-item label="负责人">{{ count.assignee_name }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ count.created_at }}</el-descriptions-item>
          <el-descriptions-item label="审核人">{{ count.reviewer_name || '-' }}</el-descriptions-item>
        </el-descriptions>
        <el-alert v-if="count.mode === '盲盘' && editable" title="当前为盲盘，提交审核前不会显示账面数量和差异。" type="info" show-icon :closable="false" class="detail-alert" />

        <div v-if="count.items.length" class="item-toolbar">
          <el-input v-model.trim="itemKeyword" clearable placeholder="搜索编码、类别或规格" style="width:280px" />
          <el-select v-model="itemFilter" style="width:130px"><el-option label="全部明细" value="all" /><el-option label="未录入" value="empty" /><el-option label="差异项" value="difference" /><el-option label="盘盈项" value="gain" /><el-option label="盘亏项" value="loss" /></el-select>
          <el-button v-if="editable && canExport" @click="downloadTemplate">导出盘点模板</el-button>
          <el-button v-if="editable && canEntry" @click="fileInput?.click()">导入 Excel</el-button>
          <input ref="fileInput" type="file" accept=".xlsx" class="hidden-input" @change="importExcel" />
        </div>
        <div v-if="count.items.length && !editable" class="difference-summary" aria-label="盘点差异汇总">
          <el-tag type="success" effect="plain">盘盈 {{ adjustmentSummary.gainCount }} 项 · {{ adjustmentSummary.gainText }}</el-tag>
          <el-tag type="danger" effect="plain">盘亏 {{ adjustmentSummary.lossCount }} 项 · {{ adjustmentSummary.lossText }}</el-tag>
          <el-tag effect="plain">零差异 {{ adjustmentSummary.equalCount }} 项</el-tag>
        </div>
        <el-table v-if="count.items.length" :data="filteredItems" border stripe max-height="480">
          <el-table-column prop="item_name" label="类别" width="82" />
          <el-table-column prop="item_code" label="物料编码" min-width="155" show-overflow-tooltip />
          <el-table-column prop="item_specification" label="规格" min-width="140" show-overflow-tooltip />
          <el-table-column prop="supplier_name" label="供应商" min-width="150" show-overflow-tooltip />
          <el-table-column prop="item_unit" label="单位" width="66" />
          <el-table-column v-if="showBookColumns" prop="book_quantity_at_count" label="账面数" width="92" align="right"><template #default="{ row }">{{ row.book_quantity_at_count || row.snapshot_quantity || '-' }}</template></el-table-column>
          <el-table-column label="实盘数" width="130" align="right">
            <template #default="{ row }"><el-input v-if="editable && canEntry && !row.is_uncounted" v-model.trim="row.actual_quantity" inputmode="decimal" /><span v-else>{{ row.actual_quantity || '-' }}</span></template>
          </el-table-column>
          <el-table-column v-if="showBookColumns" prop="difference_quantity" label="差异" width="92" align="right"><template #default="{ row }"><span :class="differenceClass(row.difference_quantity)">{{ row.difference_quantity || '-' }}</span></template></el-table-column>
          <el-table-column v-if="editable" label="未盘" width="76" align="center"><template #default="{ row }"><el-switch v-model="row.is_uncounted" :disabled="!canEntry" /></template></el-table-column>
          <el-table-column label="原因/备注" min-width="180"><template #default="{ row }"><el-input v-if="editable && canEntry && row.is_uncounted" v-model.trim="row.uncounted_reason" placeholder="必填未盘原因" /><el-input v-else-if="editable && canEntry" v-model.trim="row.count_note" placeholder="盘点备注" /><span v-else>{{ row.uncounted_reason || row.count_note || '-' }}</span></template></el-table-column>
          <el-table-column prop="counted_by_name" label="录入人" width="92"><template #default="{ row }">{{ row.counted_by_name || '-' }}</template></el-table-column>
        </el-table>
        <el-empty v-else description="盘点单尚未开始，开始后生成物料快照" />

        <el-collapse v-if="count.events.length" class="event-panel"><el-collapse-item title="操作记录" name="events"><el-timeline><el-timeline-item v-for="event in count.events" :key="event.id" :timestamp="event.created_at"><strong>{{ event.event_type }}</strong> · {{ event.operator_name }}<div v-if="event.note" class="event-note">{{ event.note }}</div></el-timeline-item></el-timeline></el-collapse-item></el-collapse>
      </template>
    </div>

    <template #footer>
      <div class="dialog-footer">
        <el-button @click="visible = false">关闭</el-button>
        <template v-if="createMode"><el-button type="primary" :loading="saving" @click="createCount">创建盘点单</el-button></template>
        <template v-else-if="count">
          <el-button v-if="count.status === '草稿' && canCreate" type="primary" :loading="saving" @click="startCount">开始盘点</el-button>
          <el-button v-if="editable && canEntry" :loading="saving" @click="saveEntries">保存录入</el-button>
          <el-button v-if="editable && canSubmit" type="primary" :loading="saving" @click="submitCount">提交审核</el-button>
          <el-button v-if="count.status === '待审核' && canReview" type="warning" @click="returnCount">退回重盘</el-button>
          <el-button v-if="count.status === '待审核' && canReview" type="success" :loading="saving" @click="approveCount">审核通过</el-button>
          <el-button v-if="['待审核','已完成'].includes(count.status) && canExport" @click="downloadResult">导出结果</el-button>
          <el-button v-if="['草稿','盘点中','已退回'].includes(count.status) && canCreate" type="danger" plain @click="voidCount">作废</el-button>
        </template>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, reactive, ref } from 'vue';
import type { AccountUser } from '../../api/accounts';
import { inventoryCountApi, type CountAssignee, type InventoryCount, type InventoryCountCreatePayload, type InventoryCountItem, type InventoryCountStatus, type InventoryCountSupplierOption, type InventoryDashboardFilters } from '../../api/inventoryCounts';
import { canAccess } from '../../composables/usePermissions';

const props = defineProps<{ user: AccountUser }>();
const emit = defineEmits<{ changed: [] }>();
const visible = ref(false); const createMode = ref(false); const loading = ref(false); const saving = ref(false);
const count = ref<InventoryCount | null>(null); const assignees = ref<CountAssignee[]>([]); const inventoryNames = ref<string[]>([]); const suppliers = ref<InventoryCountSupplierOption[]>([]);
const itemKeyword = ref(''); const itemFilter = ref<'all' | 'empty' | 'difference' | 'gain' | 'loss'>('all'); const fileInput = ref<HTMLInputElement>();
const createForm = reactive<InventoryCountCreatePayload>({ title: '', mode: '明盘', categories: [], supplier_ids: [], stock_status: 'all', keyword: '', assignee_user_id: 0, remark: '' });
const canCreate = computed(() => canAccess(props.user, 'action_inventory_count_create')); const canEntry = computed(() => canAccess(props.user, 'action_inventory_count_entry'));
const canSubmit = computed(() => canAccess(props.user, 'action_inventory_count_submit')); const canReview = computed(() => canAccess(props.user, 'action_inventory_count_review')); const canExport = computed(() => canAccess(props.user, 'action_inventory_count_export'));
const editable = computed(() => Boolean(count.value && ['盘点中', '已退回'].includes(count.value.status)));
const showBookColumns = computed(() => Boolean(count.value && (count.value.mode === '明盘' || !editable.value)));
const dialogTitle = computed(() => createMode.value ? '新建盘点单' : count.value ? `盘点单 · ${count.value.count_no}` : '盘点单');
const filteredItems = computed(() => (count.value?.items || []).filter((row) => {
  const keyword = itemKeyword.value.toLowerCase(); if (keyword && !`${row.item_name} ${row.item_code} ${row.item_specification}`.toLowerCase().includes(keyword)) return false;
  if (itemFilter.value === 'empty') return !row.actual_quantity;
  if (itemFilter.value === 'difference') return Boolean(row.difference_quantity && Number(row.difference_quantity) !== 0);
  if (itemFilter.value === 'gain') return Number(row.difference_quantity || 0) > 0;
  if (itemFilter.value === 'loss') return Number(row.difference_quantity || 0) < 0;
  return true;
}));
const adjustmentSummary = computed(() => {
  const gains: Record<string, number> = {}; const losses: Record<string, number> = {}; let gainCount = 0; let lossCount = 0; let equalCount = 0;
  for (const row of count.value?.items || []) { const value = Number(row.difference_quantity || 0); if (value > 0) { gainCount += 1; gains[row.item_unit] = (gains[row.item_unit] || 0) + value; } else if (value < 0) { lossCount += 1; losses[row.item_unit] = (losses[row.item_unit] || 0) + Math.abs(value); } else equalCount += 1; }
  const text = (values: Record<string, number>) => Object.entries(values).map(([unit, value]) => `${Number(value.toFixed(4))} ${unit}`).join(' / ') || '0';
  return { gainCount, lossCount, equalCount, gainText: text(gains), lossText: text(losses) };
});

function statusType(status: InventoryCountStatus): 'success' | 'warning' | 'info' | 'primary' { if (status === '已完成') return 'success'; if (status === '待审核' || status === '已退回') return 'warning'; if (status === '已作废') return 'info'; return 'primary'; }
function differenceClass(value?: string): string { const number = Number(value || 0); return number > 0 ? 'gain' : number < 0 ? 'loss' : ''; }
async function loadOptions(): Promise<void> { const [options, assigneeResponse] = await Promise.all([inventoryCountApi.options(), canCreate.value ? inventoryCountApi.assignees() : Promise.resolve({ items: [] as CountAssignee[] })]); inventoryNames.value = options.categories; suppliers.value = options.suppliers; assignees.value = assigneeResponse.items; }
async function openCreate(filters?: InventoryDashboardFilters): Promise<void> { createMode.value = true; visible.value = true; loading.value = true; Object.assign(createForm, { title: '', mode: '明盘', categories: filters?.categories || [], supplier_ids: filters?.supplier_ids || [], stock_status: filters?.stock_status || 'all', keyword: filters?.keyword || '', assignee_user_id: props.user.id, remark: '' }); try { await loadOptions(); if (!assignees.value.some((row) => row.id === createForm.assignee_user_id)) createForm.assignee_user_id = assignees.value[0]?.id || 0; } catch (error) { await showError(error); } finally { loading.value = false; } }
async function openDetail(id: number): Promise<void> { createMode.value = false; visible.value = true; loading.value = true; try { count.value = (await inventoryCountApi.get(id)).count; } catch (error) { await showError(error); visible.value = false; } finally { loading.value = false; } }
async function createCount(): Promise<void> { await run(async () => { count.value = (await inventoryCountApi.create({ ...createForm })).count; createMode.value = false; emit('changed'); ElMessage.success('盘点单已创建。'); }); }
async function startCount(): Promise<void> { if (!count.value) return; await run(async () => { count.value = (await inventoryCountApi.start(count.value!.id, count.value!.version)).count; emit('changed'); ElMessage.success('盘点已开始。'); }); }
function entryPayload(row: InventoryCountItem) { return { item_id: row.item_id, actual_quantity: row.actual_quantity || '', is_uncounted: Boolean(row.is_uncounted), uncounted_reason: row.uncounted_reason || '', count_note: row.count_note || '' }; }
async function saveEntries(): Promise<void> { if (!count.value) return; await run(async () => { count.value = (await inventoryCountApi.saveEntries(count.value!.id, count.value!.version, count.value!.items.map(entryPayload))).count; emit('changed'); ElMessage.success('盘点录入已保存。'); }); }
async function submitCount(): Promise<void> { if (!count.value) return; await ElMessageBox.confirm('提交后盘点明细将锁定并进入审核，确认继续？', '提交审核', { type: 'warning' }); await run(async () => { if (canEntry.value) count.value = (await inventoryCountApi.saveEntries(count.value!.id, count.value!.version, count.value!.items.map(entryPayload))).count; count.value = (await inventoryCountApi.submit(count.value!.id, count.value!.version)).count; emit('changed'); ElMessage.success('已提交审核。'); }); }
async function returnCount(): Promise<void> { if (!count.value) return; const result = await ElMessageBox.prompt('请填写需要重新盘点的原因', '退回重盘', { inputType: 'textarea', inputValidator: (value) => Boolean(value.trim()) || '退回原因不能为空' }); await run(async () => { count.value = (await inventoryCountApi.returnForRecount(count.value!.id, count.value!.version, result.value)).count; emit('changed'); ElMessage.success('已退回重盘。'); }); }
async function approveCount(): Promise<void> { if (!count.value) return; const summary = adjustmentSummary.value; await ElMessageBox.confirm(`将生成 ${summary.gainCount} 条盘盈、${summary.lossCount} 条盘亏流水并更新库存。此操作不可反审核。`, '审核确认', { type: 'warning', confirmButtonText: '确认审核通过' }); await run(async () => { count.value = (await inventoryCountApi.approve(count.value!.id, count.value!.version, '审核确认')).count; emit('changed'); ElMessage.success('盘点审核已完成。'); }); }
async function voidCount(): Promise<void> { if (!count.value) return; const result = await ElMessageBox.prompt('请填写作废原因', '作废盘点单', { inputType: 'textarea', inputValidator: (value) => Boolean(value.trim()) || '作废原因不能为空', type: 'warning' }); await run(async () => { count.value = (await inventoryCountApi.void(count.value!.id, count.value!.version, result.value)).count; emit('changed'); ElMessage.success('盘点单已作废。'); }); }
function downloadTemplate(): void { if (count.value) window.location.href = inventoryCountApi.templateUrl(count.value.id); }
function downloadResult(): void { if (count.value) window.location.href = inventoryCountApi.exportUrl(count.value.id); }
async function importExcel(event: Event): Promise<void> { const input = event.target as HTMLInputElement; const file = input.files?.[0]; if (!file || !count.value) return; await run(async () => { count.value = (await inventoryCountApi.import(count.value!.id, count.value!.version, file)).count; emit('changed'); ElMessage.success('Excel盘点数量已导入。'); }); input.value = ''; }
async function run(action: () => Promise<void>): Promise<void> { saving.value = true; try { await action(); } catch (error) { await showError(error); } finally { saving.value = false; } }
async function showError(error: unknown): Promise<void> { await ElMessageBox.alert(error instanceof Error ? error.message : '操作失败', '操作失败', { type: 'error' }); }
function reset(): void { count.value = null; createMode.value = false; itemKeyword.value = ''; itemFilter.value = 'all'; }
defineExpose({ openCreate, openDetail });
</script>

<style scoped>
.detail-head { display:flex; justify-content:space-between; gap:12px; align-items:center; margin-bottom:14px; }
.detail-head > div:first-child { display:flex; gap:12px; align-items:baseline; } .detail-head strong { font-size:18px; } .detail-head span { color:#606266; }
.head-tags, .item-toolbar { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
.difference-summary { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px; }
.detail-descriptions, .detail-alert, .item-toolbar, .event-panel { margin-bottom:14px; }
.hidden-input { display:none; } .gain { color:#067647; font-weight:700; } .loss { color:#b42318; font-weight:700; } .event-note { color:#606266; margin-top:4px; }
.dialog-footer { display:flex; justify-content:flex-end; gap:8px; flex-wrap:wrap; }
</style>
