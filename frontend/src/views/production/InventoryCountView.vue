<template>
  <div class="page-shell">
    <el-card shadow="never">
      <el-tabs v-model="activeTab">
        <el-tab-pane label="库存看板" name="dashboard">
          <InventoryDashboardTab :user="user" @create-count="openCreate" />
        </el-tab-pane>
        <el-tab-pane label="盘点单" name="counts">
          <InventoryCountListTab ref="countListRef" :user="user" />
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import type { AccountUser } from '../../api/accounts';
import type { InventoryDashboardFilters } from '../../api/inventoryCounts';
import InventoryDashboardTab from './InventoryDashboardTab.vue';
import InventoryCountListTab from './InventoryCountListTab.vue';

defineProps<{ user: AccountUser }>();

const activeTab = ref<'dashboard' | 'counts'>('dashboard');
const pendingCreateFilters = ref<InventoryDashboardFilters | null>(null);
const countListRef = ref<InstanceType<typeof InventoryCountListTab>>();

function openCreate(filters: InventoryDashboardFilters): void {
  pendingCreateFilters.value = filters;
  activeTab.value = 'counts';
  queueMicrotask(() => countListRef.value?.openCreate(filters));
}
</script>
