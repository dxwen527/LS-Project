<template>
  <div v-loading="loading" class="dashboard-tab">
    <el-row :gutter="12" class="summary-grid">
      <el-col :xs="24" :sm="8">
        <div class="summary-card"><span>有库存物料</span><strong>{{ dashboard.summary.positive_item_count }}</strong><small>种</small></div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="summary-card"><span>库存数量汇总</span><strong class="summary-units">{{ totalsText }}</strong><small>按单位分别统计</small></div>
      </el-col>
      <el-col :xs="24" :sm="8">
        <div class="summary-card"><span>待处理盘点单</span><strong>{{ dashboard.summary.pending_count_count }}</strong><small>单</small></div>
      </el-col>
    </el-row>

    <div class="management-toolbar dashboard-toolbar">
      <div class="toolbar-left filters">
        <el-input v-model.trim="filters.keyword" clearable placeholder="搜索名称、编码、规格或供应商" style="width: 280px" @keyup.enter="search" />
        <el-select v-model="filters.categories" multiple collapse-tags clearable placeholder="物料类别" style="width: 180px" @change="search">
          <el-option v-for="name in inventoryNames" :key="name" :label="name" :value="name" />
        </el-select>
        <el-select v-model="filters.supplier_ids" multiple collapse-tags clearable placeholder="供应商" style="width: 210px" @change="search">
          <el-option v-for="supplier in suppliers" :key="supplier.id" :label="supplier.company_name" :value="supplier.id" />
        </el-select>
        <el-select v-model="filters.stock_status" style="width: 125px" @change="search">
          <el-option label="有库存" value="positive" />
          <el-option label="零库存" value="zero" />
          <el-option label="全部" value="all" />
        </el-select>
        <el-button :icon="Search" @click="search">查询</el-button>
      </div>
      <div class="toolbar-actions">
        <el-button v-if="canExport" :icon="Download" @click="exportInventory">导出库存</el-button>
        <el-button v-if="canCreate" type="primary" :icon="Plus" @click="$emit('createCount', currentFilters())">新建盘点单</el-button>
      </div>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="page-alert" />
    <el-table :data="dashboard.items" border stripe empty-text="当前筛选条件下没有物料">
      <el-table-column prop="name" label="类别" width="92" show-overflow-tooltip />
      <el-table-column prop="code" label="物料编码" min-width="170" show-overflow-tooltip />
      <el-table-column prop="specification" label="规格" min-width="170" show-overflow-tooltip>
        <template #default="{ row }">{{ row.specification || '-' }}</template>
      </el-table-column>
      <el-table-column prop="supplier_name" label="供应商" min-width="190" show-overflow-tooltip />
      <el-table-column prop="unit" label="单位" width="74" />
      <el-table-column prop="quantity" label="当前库存" width="120" align="right">
        <template #default="{ row }"><span class="stock-number">{{ row.quantity }}</span></template>
      </el-table-column>
      <el-table-column prop="last_movement_at" label="最近变动" width="172">
        <template #default="{ row }">{{ row.last_movement_at || '-' }}</template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-if="dashboard.total"
      v-model:current-page="page"
      class="page-pagination"
      layout="prev, pager, next, total"
      :page-size="pageSize"
      :total="dashboard.total"
      @current-change="load"
    />
  </div>
</template>

<script setup lang="ts">
import { Download, Plus, Search } from '@element-plus/icons-vue';
import { ElMessage } from 'element-plus';
import { computed, onMounted, reactive, ref } from 'vue';
import type { AccountUser } from '../../api/accounts';
import { inventoryCountApi, type InventoryDashboardFilters, type InventoryDashboardResponse, type InventoryStockStatus } from '../../api/inventoryCounts';
import type { InventoryCountSupplierOption } from '../../api/inventoryCounts';
import { canAccess } from '../../composables/usePermissions';

const props = defineProps<{ user: AccountUser }>();
defineEmits<{ createCount: [filters: InventoryDashboardFilters] }>();

const emptyDashboard = (): InventoryDashboardResponse => ({
  items: [],
  total: 0,
  page: 1,
  page_size: 15,
  summary: { positive_item_count: 0, totals_by_unit: {}, pending_count_count: 0 }
});
const dashboard = ref<InventoryDashboardResponse>(emptyDashboard());
const inventoryNames = ref<string[]>([]);
const suppliers = ref<InventoryCountSupplierOption[]>([]);
const loading = ref(false);
const error = ref('');
const page = ref(1);
const pageSize = 15;
const filters = reactive({ keyword: '', stock_status: 'positive' as InventoryStockStatus, categories: [] as string[], supplier_ids: [] as number[] });

const canCreate = computed(() => canAccess(props.user, 'action_inventory_count_create'));
const canExport = computed(() => canAccess(props.user, 'action_inventory_count_export'));
const totalsText = computed(() => Object.entries(dashboard.value.summary.totals_by_unit).map(([unit, quantity]) => `${quantity} ${unit}`).join(' / ') || '0');

function currentFilters(): InventoryDashboardFilters {
  return { keyword: filters.keyword, stock_status: filters.stock_status, categories: [...filters.categories], supplier_ids: [...filters.supplier_ids] };
}

async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    dashboard.value = await inventoryCountApi.dashboard({ ...currentFilters(), page: page.value, pageSize });
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '库存看板加载失败';
  } finally {
    loading.value = false;
  }
}

async function search(): Promise<void> {
  page.value = 1;
  await load();
}

function exportInventory(): void {
  window.location.href = inventoryCountApi.dashboardExportUrl(currentFilters());
  ElMessage.success('正在导出当前筛选范围。');
}

onMounted(async () => {
  try {
    const options = await inventoryCountApi.options();
    inventoryNames.value = options.categories;
    suppliers.value = options.suppliers;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '筛选选项加载失败';
  }
  await load();
});
</script>

<style scoped>
.dashboard-tab { min-height: 440px; }
.summary-grid { margin-bottom: 18px; }
.summary-card { min-height: 98px; padding: 16px 18px; border: 1px solid #e4e7ed; border-radius: 8px; background: #f8fafc; display: flex; flex-direction: column; justify-content: center; }
.summary-card span { color: #606266; font-size: 13px; }
.summary-card strong { color: #1f2d3d; font-size: 28px; line-height: 1.35; font-variant-numeric: tabular-nums; }
.summary-card small { color: #909399; }
.summary-card .summary-units { font-size: 20px; }
.dashboard-toolbar { gap: 12px; align-items: flex-start; flex-wrap: wrap; }
.filters, .toolbar-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.toolbar-actions { margin-left: auto; }
.page-alert { margin-bottom: 12px; }
.page-pagination { margin-top: 14px; justify-content: flex-end; }
.stock-number { font-weight: 700; font-variant-numeric: tabular-nums; }
@media (max-width: 900px) { .toolbar-actions { margin-left: 0; width: 100%; } }
</style>
