<template>
  <el-card shadow="never">
    <div class="management-toolbar">
      <div class="toolbar-left"><el-tag>采购单 {{ filtered.length }} / {{ orders.length }}</el-tag></div>
      <div class="toolbar-right">
        <el-input v-model.trim="query" clearable placeholder="搜索编号、供应商或产品" style="width: 280px" />
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>
    </div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
    <el-table :data="filtered" border stripe style="margin-top: 12px">
      <el-table-column prop="order_number" label="采购订单编号" min-width="160" show-overflow-tooltip />
      <el-table-column prop="supplier_name" label="供应商" min-width="190" show-overflow-tooltip />
      <el-table-column prop="total_amount" label="合计金额" width="120" align="right" />
      <el-table-column prop="created_at" label="创建时间" width="170" show-overflow-tooltip />
      <el-table-column label="Word" width="90" align="center"><template #default="{ row }"><el-link type="primary" :href="row.generated_files.docx">下载</el-link></template></el-table-column>
      <el-table-column label="操作" width="100" align="center"><template #default="{ row }"><el-button size="small" @click="$emit('edit', row.id)">编辑</el-button></template></el-table-column>
    </el-table>
  </el-card>
</template>

<script setup lang="ts">
import { Refresh } from '@element-plus/icons-vue';
import { computed, onMounted, ref, watch } from 'vue';
import { purchaseOrdersApi, type PurchaseOrderRecord } from '../../api/purchaseOrders';

const props = defineProps<{ refreshKey: number }>();
defineEmits<{ edit: [id: number] }>();

const orders = ref<PurchaseOrderRecord[]>([]);
const query = ref('');
const error = ref('');

const filtered = computed(() => {
  const keyword = query.value.toLowerCase();
  if (!keyword) return orders.value;
  return orders.value.filter((order) => `${order.order_number} ${order.supplier_name} ${order.total_amount}`.toLowerCase().includes(keyword));
});

async function load(): Promise<void> {
  try {
    error.value = '';
    orders.value = (await purchaseOrdersApi.list()).items;
  } catch (exception) {
    orders.value = [];
    error.value = exception instanceof Error ? exception.message : '历史采购单加载失败';
  }
}

watch(() => props.refreshKey, load);
onMounted(load);
</script>
