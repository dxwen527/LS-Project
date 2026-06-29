<template>
  <div class="page-shell">
    <div class="workbench-grid">
      <div class="section-stack">
        <el-card shadow="never">
          <template #header>订单基础信息</template>
          <el-form label-position="top">
            <el-row :gutter="14">
              <el-col :span="8"><el-form-item label="订单编号" required><el-input v-model.trim="draft.header.order_number" /></el-form-item></el-col>
              <el-col :span="8"><el-form-item label="生成的 Word 文档名称" required><el-input v-model.trim="draft.output_filename" /></el-form-item></el-col>
              <el-col :span="8">
                <el-form-item label="下单日期" required>
                  <el-date-picker v-model="orderDateInput" type="date" value-format="YYYY-MM-DD" style="width:100%" />
                </el-form-item>
              </el-col>
            </el-row>
            <el-row :gutter="14">
              <el-col :span="8"><el-form-item label="客户" required><el-input v-model.trim="draft.header.customer_name" /></el-form-item></el-col>
              <el-col :span="8"><el-form-item label="尺寸" required><el-input v-model.trim="draft.header.product_size" /></el-form-item></el-col>
              <el-col :span="8"><el-form-item label="型号" required><el-input v-model.trim="draft.header.product_model" /></el-form-item></el-col>
            </el-row>
            <el-row :gutter="14">
              <el-col :span="8">
                <el-form-item label="类型" required>
                  <el-select v-model="draft.header.order_type" clearable placeholder="请选择类型" style="width:100%">
                    <el-option label="模组" value="模组" />
                    <el-option label="总成" value="总成" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="8"><el-form-item label="订单数量" required><el-input v-model.trim="draft.header.order_quantity" inputmode="decimal" /></el-form-item></el-col>
              <el-col :span="8">
                <el-form-item label="交期" required>
                  <el-date-picker :model-value="toDateInput(draft.header.delivery_date)" type="date" value-format="YYYY-MM-DD" style="width:100%" @update:model-value="draft.header.delivery_date = fromDateInput($event || '')" />
                </el-form-item>
              </el-col>
            </el-row>
          </el-form>
        </el-card>

        <el-card shadow="never">
          <template #header>加工明细</template>
          <LineItemsEditor :items="draft.line_items" @add="addItem" @remove="removeItem" @recalculate="recalculate" />
          <el-form label-position="top" style="margin-top: 14px">
            <el-form-item label="注意事项">
              <el-input v-model.trim="draft.remark" type="textarea" :rows="3" />
            </el-form-item>
          </el-form>
        </el-card>
      </div>

      <el-card class="status-card" shadow="never">
        <template #header>生成状态</template>
        <el-statistic title="合计金额" :value="formatDocMoney(draft.total_amount || '0.00')" suffix="元" />
        <el-alert :title="draft.total_amount_upper || '零元整'" type="info" :closable="false" />
        <el-divider />
        <el-button type="primary" size="large" style="width:100%" :loading="isGenerating" @click="submit">生成 Word</el-button>
        <el-alert v-if="message" style="margin-top:12px" :title="message.text" :type="message.kind === 'ok' ? 'success' : 'warning'" :closable="false" show-icon />
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus';
import LineItemsEditor from '../../components/contracts/LineItemsEditor.vue';
import { generateContract } from '../../api/contracts';
import { formatDocMoney, fromDateInput, toDateInput, useOrderDraft, validateOrderDraft } from '../../composables/useOrderDraft';
import { ref } from 'vue';

const emit = defineEmits<{ 'contract-created': [] }>();
const { draft, orderDateInput, addItem, removeItem, recalculate, syncDatesBeforeSubmit } = useOrderDraft();
const isGenerating = ref(false);
const message = ref<{ text: string; kind: 'ok' | 'warn' } | null>(null);

async function submit(): Promise<void> {
  syncDatesBeforeSubmit();
  const validationError = validateOrderDraft(draft.value);
  if (validationError) {
    message.value = { text: validationError, kind: 'warn' };
    return;
  }
  isGenerating.value = true;
  message.value = null;
  try {
    recalculate();
    await generateContract(draft.value);
    ElMessage.success('Word 已生成并保存到历史加工单。');
    emit('contract-created');
  } catch (error) {
    message.value = { text: error instanceof Error ? error.message : '生成失败', kind: 'warn' };
  } finally {
    isGenerating.value = false;
  }
}
</script>
