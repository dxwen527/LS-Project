<template>
  <el-card shadow="never">
    <div class="management-toolbar">
      <div class="toolbar-left">
        <el-tag>{{ editingId ? '覆盖保存' : '新建采购' }}</el-tag>
        <span class="muted">采购方：{{ buyer.company_name }}</span>
      </div>
      <div class="toolbar-right">
        <el-button :icon="Refresh" @click="loadDefaults">重置</el-button>
        <el-button :icon="View" :loading="previewing" @click="preview">预览Word</el-button>
        <el-button type="primary" :icon="DocumentChecked" :loading="saving" @click="save">{{ editingId ? '覆盖保存Word' : '生成采购单' }}</el-button>
      </div>
    </div>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
    <el-form label-position="top" style="margin-top: 12px">
      <el-row :gutter="12">
        <el-col :span="6"><el-form-item label="采购订单编号" required><el-input v-model.trim="draft.order_number" /></el-form-item></el-col>
        <el-col :span="6"><el-form-item label="供应商" required><el-select v-model="draft.supplier_id" filterable style="width:100%"><el-option v-for="supplier in suppliers" :key="supplier.id" :label="supplier.company_name" :value="supplier.id" /></el-select></el-form-item></el-col>
        <el-col :span="4"><el-form-item label="采购方签名" required><el-input v-model.trim="draft.buyer_signature" /></el-form-item></el-col>
        <el-col :span="4"><el-form-item label="采购方日期" required><el-date-picker v-model="draft.buyer_signature_date" value-format="YYYY-MM-DD" type="date" style="width:100%" /></el-form-item></el-col>
        <el-col :span="4"><el-form-item label="供货方日期" required><el-date-picker v-model="draft.supplier_signature_date" value-format="YYYY-MM-DD" type="date" style="width:100%" /></el-form-item></el-col>
      </el-row>
    </el-form>
    <el-descriptions v-if="selectedSupplier" :column="4" border size="small">
      <el-descriptions-item label="供应商">{{ selectedSupplier.company_name }}</el-descriptions-item>
      <el-descriptions-item label="联系人">{{ selectedSupplier.contact_name }}</el-descriptions-item>
      <el-descriptions-item label="电话">{{ selectedSupplier.phone }}</el-descriptions-item>
      <el-descriptions-item label="地址">{{ selectedSupplier.address }}</el-descriptions-item>
    </el-descriptions>

    <div class="table-actions">
      <el-button :icon="Plus" :disabled="draft.line_items.length >= 3" @click="addLine">新增明细</el-button>
      <el-tag type="info">合计 {{ totalAmount }}</el-tag>
    </div>
    <el-table :data="draft.line_items" border stripe>
      <el-table-column label="产品名称" min-width="150"><template #default="{ row }"><el-input v-model.trim="row.product_name" /></template></el-table-column>
      <el-table-column label="描述" min-width="170"><template #default="{ row }"><el-input v-model.trim="row.description" /></template></el-table-column>
      <el-table-column label="单位" width="100"><template #default="{ row }"><el-input v-model.trim="row.unit" /></template></el-table-column>
      <el-table-column label="数量" width="120"><template #default="{ row }"><el-input v-model.trim="row.quantity" inputmode="decimal" @input="recalculate" /></template></el-table-column>
      <el-table-column label="单价" width="120"><template #default="{ row }"><el-input v-model.trim="row.unit_price" inputmode="decimal" @input="recalculate" /></template></el-table-column>
      <el-table-column label="金额" width="120"><template #default="{ row }">{{ row.amount }}</template></el-table-column>
      <el-table-column label="交货日期" width="150"><template #default="{ row }"><el-date-picker v-model="row.delivery_date" value-format="YYYY-MM-DD" type="date" style="width:100%" /></template></el-table-column>
      <el-table-column label="操作" width="86" align="center"><template #default="{ $index }"><el-button text type="danger" :disabled="draft.line_items.length <= 1" @click="removeLine($index)">删除</el-button></template></el-table-column>
    </el-table>
    <el-form label-position="top" style="margin-top: 12px">
      <el-form-item label="备注"><el-input v-model.trim="draft.remark" type="textarea" :rows="2" /></el-form-item>
      <el-form-item label="注意事项"><el-input v-model.trim="draft.attention" type="textarea" :rows="2" /></el-form-item>
    </el-form>
    <el-alert title="固定条款按模板生成，采购方信息由系统写入。" type="info" show-icon :closable="false" />
  </el-card>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { DocumentChecked, Plus, Refresh, View } from '@element-plus/icons-vue';
import { ElMessage } from 'element-plus';
import { purchaseOrdersApi, type PurchaseBuyer, type PurchaseOrderDraft, type PurchaseSupplier } from '../../api/purchaseOrders';

const props = defineProps<{ editingId: number | null; editingDraft: PurchaseOrderDraft | null }>();
const emit = defineEmits<{ saved: []; cleared: [] }>();

const suppliers = ref<PurchaseSupplier[]>([]);
const buyer = reactive<PurchaseBuyer>({ company_name: '', contact_name: '', phone: '', address: '' });
const draft = reactive<PurchaseOrderDraft>(emptyDraft());
const error = ref('');
const previewing = ref(false);
const saving = ref(false);

const selectedSupplier = computed(() => suppliers.value.find((supplier) => supplier.id === draft.supplier_id));
const totalAmount = computed(() => {
  recalculate();
  return draft.total_amount;
});

watch(() => props.editingDraft, (value) => {
  if (value) Object.assign(draft, cloneDraft(value));
}, { deep: true });

function emptyLine() {
  return { product_name: '', description: '', unit: 'PCS', quantity: '', unit_price: '', amount: '0.00', delivery_date: '' };
}

function emptyDraft(): PurchaseOrderDraft {
  return { order_number: '', supplier_id: 0, buyer_signature: '', buyer_signature_date: '', supplier_signature_date: '', remark: '', attention: '', line_items: [emptyLine()], total_amount: '0.00' };
}

function cloneDraft(value: PurchaseOrderDraft): PurchaseOrderDraft {
  return { ...value, line_items: value.line_items.map((item) => ({ ...item })) };
}

async function loadDefaults(): Promise<void> {
  const response = await purchaseOrdersApi.defaults(new Date().toISOString().slice(0, 10));
  Object.assign(buyer, response.buyer);
  Object.assign(draft, response.draft);
  draft.line_items = [emptyLine()];
  emit('cleared');
}

async function loadSuppliers(): Promise<void> {
  suppliers.value = (await purchaseOrdersApi.suppliers()).items;
}

function addLine(): void {
  if (draft.line_items.length < 3) draft.line_items.push(emptyLine());
}

function removeLine(index: number): void {
  draft.line_items.splice(index, 1);
  recalculate();
}

function recalculate(): void {
  let total = 0;
  for (const item of draft.line_items) {
    const amount = Number(item.quantity || 0) * Number(item.unit_price || 0);
    item.amount = Number.isFinite(amount) ? amount.toFixed(2) : '0.00';
    total += Number.isFinite(amount) ? amount : 0;
  }
  draft.total_amount = total.toFixed(2);
}

async function preview(): Promise<void> {
  previewing.value = true;
  try {
    const response = await purchaseOrdersApi.preview(draft);
    Object.assign(draft, cloneDraft(response.draft));
    window.open(response.generated_files.docx, '_blank');
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '预览失败';
  } finally {
    previewing.value = false;
  }
}

async function save(): Promise<void> {
  saving.value = true;
  try {
    const response = props.editingId ? await purchaseOrdersApi.saveWord(props.editingId, draft) : await purchaseOrdersApi.generate(draft);
    Object.assign(draft, cloneDraft(response.draft));
    ElMessage.success(props.editingId ? '采购单Word已覆盖保存。' : '采购单已生成。');
    emit('saved');
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '保存失败';
  } finally {
    saving.value = false;
  }
}

onMounted(async () => {
  try {
    await Promise.all([loadDefaults(), loadSuppliers()]);
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '采购单加载失败';
  }
});
</script>
