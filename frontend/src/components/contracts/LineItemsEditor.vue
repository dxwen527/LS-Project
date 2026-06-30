<template>
  <div>
    <div class="table-actions">
      <el-button type="primary" :icon="Plus" @click="$emit('add')">新增明细行</el-button>
      <span class="muted">数量和单价变化后自动计算金额。</span>
    </div>
    <el-table :data="items" border stripe>
      <el-table-column label="序号" width="70" align="center" show-overflow-tooltip>
        <template #default="{ $index }">{{ $index + 1 }}</template>
      </el-table-column>
      <el-table-column min-width="130" show-overflow-tooltip>
        <template #header><span class="required-column">物料名称</span></template>
        <template #default="{ row }"><el-input v-model="row.product_name" /></template>
      </el-table-column>
      <el-table-column min-width="150" show-overflow-tooltip>
        <template #header><span class="required-column">规格</span></template>
        <template #default="{ row }"><el-input v-model="row.description" /></template>
      </el-table-column>
      <el-table-column width="100" show-overflow-tooltip>
        <template #header><span class="required-column">单位</span></template>
        <template #default="{ row }"><el-input v-model="row.unit" /></template>
      </el-table-column>
      <el-table-column width="110" show-overflow-tooltip>
        <template #header><span class="required-column">数量</span></template>
        <template #default="{ row }"><el-input v-model="row.quantity" inputmode="decimal" @input="$emit('recalculate')" /></template>
      </el-table-column>
      <el-table-column width="120" show-overflow-tooltip>
        <template #header><span class="required-column">单价/含税</span></template>
        <template #default="{ row }"><el-input v-model="row.unit_price" inputmode="decimal" @input="$emit('recalculate')" /></template>
      </el-table-column>
      <el-table-column label="金额/元" width="110" align="right" show-overflow-tooltip>
        <template #default="{ row }">{{ formatDocMoney(row.amount || '0.00') }}</template>
      </el-table-column>
      <el-table-column width="150" show-overflow-tooltip>
        <template #header><span class="required-column">交期</span></template>
        <template #default="{ row }">
          <el-date-picker
            :model-value="toDateInput(row.delivery_date)"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="选择日期"
            @update:model-value="row.delivery_date = fromDateInput($event || '')"
          />
        </template>
      </el-table-column>
      <el-table-column label="备注" min-width="130" show-overflow-tooltip>
        <template #default="{ row }"><el-input v-model="row.remark" /></template>
      </el-table-column>
      <el-table-column label="操作" width="90" align="center">
        <template #default="{ $index }">
          <el-button text type="danger" :icon="Delete" @click="$emit('remove', $index)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup lang="ts">
import { Delete, Plus } from '@element-plus/icons-vue';
import type { LineItem } from '../../api/contracts';
import { formatDocMoney, fromDateInput, toDateInput } from '../../composables/useOrderDraft';

defineProps<{ items: LineItem[] }>();
defineEmits<{
  add: [];
  remove: [index: number];
  recalculate: [];
}>();
</script>

<style scoped>
.required-column::before {
  color: var(--el-color-danger);
  content: '*';
  margin-right: 4px;
}
</style>
