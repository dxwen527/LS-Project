<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="management-toolbar">
        <div class="toolbar-left">
          <el-button v-if="canSave" type="primary" :icon="Plus" @click="openCreate">新增存货</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
        </div>
        <el-input v-model.trim="query" clearable placeholder="搜索名称、编码、规格或供应商" style="width: 320px" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      <el-table :data="pageItems" border stripe style="margin-top: 12px">
        <el-table-column prop="name" label="存货名称" width="110" show-overflow-tooltip />
        <el-table-column prop="code" label="存货编码" min-width="190" show-overflow-tooltip />
        <el-table-column label="存货规格" min-width="210" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.specification) }}</template></el-table-column>
        <el-table-column prop="supplier_name" label="供应商" min-width="220" show-overflow-tooltip />
        <el-table-column prop="unit" label="单位" width="72" show-overflow-tooltip />
        <el-table-column prop="quantity" label="存货数量" width="96" align="right" show-overflow-tooltip />
        <el-table-column label="备注" min-width="200" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.remark) }}</template></el-table-column>
        <el-table-column v-if="canSave || canDelete" label="操作" width="170" align="center">
          <template #default="{ row }">
            <el-button v-if="canSave" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button v-if="canDelete" size="small" type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-if="filtered.length"
        style="margin-top: 14px; justify-content: flex-end"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="filtered.length"
        v-model:current-page="page"
      />
    </el-card>

    <el-dialog v-model="editing" :title="form.id ? '编辑存货' : '新增存货'" width="720px">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="12">
            <el-form-item label="存货名称" required>
              <el-select v-model="form.name" placeholder="请选择存货名称" style="width:100%">
                <el-option v-for="name in inventoryNames" :key="name" :label="name" :value="name" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12"><el-form-item label="存货编码" required><el-input v-model.trim="form.code" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="存货规格"><el-input v-model.trim="form.specification" /></el-form-item></el-col>
          <el-col :span="12">
            <el-form-item label="供应商" required>
              <el-select v-model="form.supplier_id" :disabled="isSupplierLocked" filterable placeholder="请选择供应商" style="width:100%">
                <el-option v-for="supplier in suppliers" :key="supplier.id" :label="supplier.company_name" :value="supplier.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="单位" required>
              <el-select v-model="form.unit" placeholder="请选择单位" style="width:100%">
                <el-option v-for="unit in units" :key="unit" :label="unit" :value="unit" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item :label="form.id ? '当前库存' : '期初数量'" required>
              <el-input v-if="!form.id" v-model.trim="form.quantity" inputmode="decimal" />
              <div v-else class="readonly-stock"><strong>{{ form.quantity }}</strong><small>库存数量请通过出入库或盘点调整</small></div>
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="备注"><el-input v-model.trim="form.remark" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <el-alert v-if="!suppliers.length" title="请先在供应商管理中维护供应商资料。" type="warning" :closable="false" />
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="editing = false">取消</el-button>
          <el-button type="primary" :loading="saving" :disabled="!suppliers.length" @click="save">保存</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus, Refresh } from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, onMounted, reactive, ref, watch } from 'vue';
import type { AccountUser } from '../../api/accounts';
import { productionApi, type InventoryItem, type InventoryItemCreatePayload, type InventoryItemUpdatePayload } from '../../api/production';
import { suppliersApi, type Supplier } from '../../api/suppliers';
import { canAccess } from '../../composables/usePermissions';

const props = defineProps<{ user: AccountUser }>();

const SELF_MADE_SUPPLIER_ID = 12;
const XIN_HAO_RAN_SUPPLIER_ID = 8;
const selfMadeInventoryNames = new Set(['ZC', 'LCM', 'FOG', 'COG', 'POG']);
const xinHaoRanInventoryNames = new Set(['上POL', '下POL']);

const items = ref<InventoryItem[]>([]);
const inventoryNames = ref<string[]>([]);
const units = ref<string[]>([]);
const suppliers = ref<Supplier[]>([]);
const query = ref('');
const page = ref(1);
const pageSize = 15;
const error = ref('');
const editing = ref(false);
const saving = ref(false);
const form = reactive<InventoryItemCreatePayload & { id: number }>({
  id: 0,
  name: '',
  code: '',
  specification: '',
  supplier_id: 0,
  unit: 'PCS',
  quantity: '0',
  remark: ''
});

const canSave = computed(() => canAccess(props.user, 'action_inventory_save'));
const canDelete = computed(() => canAccess(props.user, 'action_inventory_delete'));
const lockedSupplierId = computed(() => {
  if (selfMadeInventoryNames.has(form.name)) return SELF_MADE_SUPPLIER_ID;
  if (xinHaoRanInventoryNames.has(form.name)) return XIN_HAO_RAN_SUPPLIER_ID;
  return 0;
});
const isSupplierLocked = computed(() => lockedSupplierId.value > 0);
const filtered = computed(() => {
  const keyword = query.value.toLowerCase();
  if (!keyword) return items.value;
  return items.value.filter((item) =>
    `${item.name} ${item.code} ${item.specification} ${item.supplier_name}`.toLowerCase().includes(keyword)
  );
});
const pageItems = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize));

watch(query, () => { page.value = 1; });
watch(() => form.name, applySupplierRule);

function optionalText(value: string): string {
  return value || '-';
}

function resetForm(): void {
  Object.assign(form, {
    id: 0,
    name: inventoryNames.value[0] || '',
    code: '',
    specification: '',
    supplier_id: suppliers.value[0]?.id || 0,
    unit: 'PCS',
    quantity: '0',
    remark: ''
  });
  applySupplierRule();
}

function applySupplierRule(): void {
  if (lockedSupplierId.value) form.supplier_id = lockedSupplierId.value;
}

function createPayloadFromForm(): InventoryItemCreatePayload {
  return {
    name: form.name,
    code: form.code,
    specification: form.specification,
    supplier_id: form.supplier_id,
    unit: form.unit,
    quantity: form.quantity,
    remark: form.remark
  };
}

function updatePayloadFromForm(): InventoryItemUpdatePayload {
  const { quantity: _quantity, ...payload } = createPayloadFromForm();
  return payload;
}

async function load(): Promise<void> {
  try {
    error.value = '';
    const [nameResponse, unitResponse, itemResponse, supplierResponse] = await Promise.all([
      productionApi.names(),
      productionApi.units(),
      productionApi.listInventory(),
      suppliersApi.list()
    ]);
    inventoryNames.value = nameResponse.items;
    units.value = unitResponse.items;
    items.value = itemResponse.items;
    suppliers.value = supplierResponse.items;
    if ((page.value - 1) * pageSize >= items.value.length) page.value = 1;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '存货明细加载失败';
  }
}

function openCreate(): void {
  resetForm();
  editing.value = true;
}

function openEdit(item: InventoryItem): void {
  Object.assign(form, {
    id: item.id,
    name: item.name,
    code: item.code,
    specification: item.specification,
    supplier_id: item.supplier_id,
    unit: item.unit,
    quantity: item.quantity,
    remark: item.remark
  });
  applySupplierRule();
  editing.value = true;
}

async function save(): Promise<void> {
  saving.value = true;
  try {
    error.value = '';
    if (form.id) await productionApi.updateInventory(form.id, updatePayloadFromForm());
    else await productionApi.createInventory(createPayloadFromForm());
    editing.value = false;
    ElMessage.success('存货已保存。');
    await load();
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '存货保存失败', '保存失败', { type: 'error' });
  } finally {
    saving.value = false;
  }
}

async function remove(item: InventoryItem): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除存货“${item.name}”？`, '删除确认', { type: 'warning' });
    await productionApi.deleteInventory(item.id);
    ElMessage.success('存货已删除。');
    await load();
  } catch (exception) {
    if (exception instanceof Error) error.value = exception.message;
  }
}

onMounted(load);
</script>

<style scoped>
.readonly-stock { min-height: 40px; display: flex; flex-direction: column; justify-content: center; }
.readonly-stock strong { font-size: 16px; font-variant-numeric: tabular-nums; color: #303133; }
.readonly-stock small { color: #909399; line-height: 1.4; }
</style>
