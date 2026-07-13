<template>
  <div class="count-list-tab">
    <div class="management-toolbar list-toolbar">
      <div class="toolbar-left">
        <el-button v-if="canCreate" type="primary" :icon="Plus" @click="detailRef?.openCreate()">新建盘点单</el-button>
        <el-button :icon="Refresh" @click="load">刷新</el-button>
        <el-select v-model="statusFilter" clearable placeholder="状态" style="width: 130px">
          <el-option v-for="status in statuses" :key="status" :label="status" :value="status" />
        </el-select>
      </div>
      <el-input v-model.trim="keyword" clearable placeholder="搜索盘点单号、主题、创建人或负责人" style="width: 330px" />
    </div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" class="page-alert" />
    <el-table v-loading="loading" :data="pageItems" border stripe empty-text="暂无盘点单">
      <el-table-column prop="count_no" label="盘点单号" min-width="160" show-overflow-tooltip />
      <el-table-column prop="title" label="盘点主题" min-width="180" show-overflow-tooltip />
      <el-table-column prop="mode" label="模式" width="78"><template #default="{ row }"><el-tag effect="plain">{{ row.mode }}</el-tag></template></el-table-column>
      <el-table-column prop="status" label="状态" width="100"><template #default="{ row }"><el-tag :type="statusType(row.status)">{{ row.status }}</el-tag></template></el-table-column>
      <el-table-column label="盘点范围" min-width="180" show-overflow-tooltip><template #default="{ row }">{{ scopeText(row) }}</template></el-table-column>
      <el-table-column prop="creator_name" label="创建人" width="100" />
      <el-table-column prop="assignee_name" label="负责人" width="100" />
      <el-table-column prop="created_at" label="创建时间" width="170" />
      <el-table-column label="操作" width="110" fixed="right" align="center">
        <template #default="{ row }"><el-button size="small" @click="detailRef?.openDetail(row.id)">查看/处理</el-button></template>
      </el-table-column>
    </el-table>
    <el-pagination v-if="filtered.length" v-model:current-page="page" class="page-pagination" layout="prev, pager, next, total" :page-size="pageSize" :total="filtered.length" />
    <InventoryCountDetailDialog ref="detailRef" :user="user" @changed="load" />
  </div>
</template>

<script setup lang="ts">
import { Plus, Refresh } from '@element-plus/icons-vue';
import { computed, onMounted, ref, watch } from 'vue';
import type { AccountUser } from '../../api/accounts';
import { inventoryCountApi, type InventoryCount, type InventoryCountStatus } from '../../api/inventoryCounts';
import { canAccess } from '../../composables/usePermissions';
import InventoryCountDetailDialog from './InventoryCountDetailDialog.vue';

const props = defineProps<{ user: AccountUser }>();
const counts = ref<InventoryCount[]>([]);
const loading = ref(false);
const error = ref('');
const keyword = ref('');
const statusFilter = ref<InventoryCountStatus | ''>('');
const page = ref(1);
const pageSize = 15;
const detailRef = ref<InstanceType<typeof InventoryCountDetailDialog>>();
const statuses: InventoryCountStatus[] = ['草稿', '盘点中', '待审核', '已退回', '已完成', '已作废'];
const canCreate = computed(() => canAccess(props.user, 'action_inventory_count_create'));
const filtered = computed(() => counts.value.filter((row) => {
  if (statusFilter.value && row.status !== statusFilter.value) return false;
  const value = keyword.value.toLowerCase();
  return !value || `${row.count_no} ${row.title} ${row.creator_name} ${row.assignee_name}`.toLowerCase().includes(value);
}));
const pageItems = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize));
watch([keyword, statusFilter], () => { page.value = 1; });

function statusType(status: InventoryCountStatus): 'success' | 'warning' | 'danger' | 'info' | 'primary' {
  if (status === '已完成') return 'success';
  if (status === '待审核' || status === '已退回') return 'warning';
  if (status === '已作废') return 'info';
  return 'primary';
}
function scopeText(row: InventoryCount): string {
  const parts = [row.categories.length ? row.categories.join('、') : '全部类别', row.supplier_ids.length ? `${row.supplier_ids.length}个供应商` : '全部供应商'];
  if (row.keyword) parts.push(`关键词：${row.keyword}`);
  if (row.stock_status === 'positive') parts.push('有库存');
  if (row.stock_status === 'zero') parts.push('零库存');
  return parts.join(' / ');
}
async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try { counts.value = (await inventoryCountApi.list()).items; }
  catch (exception) { error.value = exception instanceof Error ? exception.message : '盘点单加载失败'; }
  finally { loading.value = false; }
}
function openCreate(filters?: Parameters<InstanceType<typeof InventoryCountDetailDialog>['openCreate']>[0]): void { detailRef.value?.openCreate(filters); }
defineExpose({ openCreate });
onMounted(load);
</script>

<style scoped>
.list-toolbar { gap: 12px; flex-wrap: wrap; }
.page-alert { margin-bottom: 12px; }
.page-pagination { margin-top: 14px; justify-content: flex-end; }
</style>
