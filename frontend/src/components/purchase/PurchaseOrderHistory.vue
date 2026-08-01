<template>
  <el-card shadow="never">
    <div class="management-toolbar">
      <div class="toolbar-left"><el-tag>采购单 {{ orders.length }} / {{ totalOrders }}</el-tag></div>
      <div class="toolbar-right">
        <el-input v-model.trim="query" clearable placeholder="搜索编号、供应商或产品" style="width: 280px" />
        <el-button :icon="Refresh" @click="load">刷新</el-button>
      </div>
    </div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
    <el-table :data="orders" border stripe style="margin-top: 12px">
      <el-table-column prop="order_number" label="采购订单编号" min-width="160" show-overflow-tooltip />
      <el-table-column prop="supplier_name" label="供应商" min-width="190" show-overflow-tooltip />
      <el-table-column prop="total_amount" label="合计金额" width="120" align="right" />
      <el-table-column prop="created_at" label="创建时间" width="170" show-overflow-tooltip />
      <el-table-column label="Word" width="90" align="center"><template #default="{ row }"><el-link type="primary" :href="row.generated_files.docx">下载</el-link></template></el-table-column>
      <el-table-column label="操作" width="100" align="center"><template #default="{ row }"><el-button size="small" @click="$emit('edit', row.id)">编辑</el-button></template></el-table-column>
    </el-table>
    <el-pagination
      v-if="totalOrders"
      style="margin-top: 14px; justify-content: flex-end"
      layout="prev, pager, next, total"
      :page-size="pageSize"
      :total="totalOrders"
      v-model:current-page="page"
      @current-change="load"
    />
  </el-card>
</template>

<script setup lang="ts">
import { Refresh } from '@element-plus/icons-vue';
import { onMounted, ref, watch } from 'vue';
import { purchaseOrdersApi, type PurchaseOrderRecord } from '../../api/purchaseOrders';

const props = defineProps<{ refreshKey: number }>();
defineEmits<{ edit: [id: number] }>();

const orders = ref<PurchaseOrderRecord[]>([]);
const query = ref('');
const page = ref(1);
const pageSize = 15;
const totalOrders = ref(0);
const error = ref('');

let queryTimer = 0;
watch(query, () => {
  page.value = 1;
  window.clearTimeout(queryTimer);
  queryTimer = window.setTimeout(() => { void load(); }, 250);
});

async function load(): Promise<void> {
  try {
    error.value = '';
    const response = await purchaseOrdersApi.list({ page: page.value, pageSize, query: query.value });
    orders.value = response.items;
    totalOrders.value = response.total;
  } catch (exception) {
    orders.value = [];
    error.value = exception instanceof Error ? exception.message : '历史采购单加载失败';
  }
}

watch(() => props.refreshKey, load);
onMounted(load);
</script>
