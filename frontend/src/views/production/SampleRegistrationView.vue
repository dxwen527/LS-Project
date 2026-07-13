<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="management-toolbar">
        <div class="toolbar-left">
          <el-button v-if="canSave" type="primary" :icon="Plus" @click="openCreate">新增样品</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
          <el-segmented v-model="statusFilter" :options="statusOptions" />
        </div>
        <el-input v-model.trim="query" clearable placeholder="搜索客户、型号、物料或供应商" style="width: 320px" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

      <el-table :data="pageItems" border stripe style="margin-top: 12px">
        <el-table-column type="expand" width="46">
          <template #default="{ row }">
            <div class="material-panel">
              <el-table :data="row.materials" border :row-class-name="materialRowClassName">
                <el-table-column prop="material_name" label="物料名称" width="92" show-overflow-tooltip />
                <el-table-column prop="material_model" label="物料型号" min-width="180" show-overflow-tooltip />
                <el-table-column prop="supplier_part_number" label="供应商料号" min-width="170" show-overflow-tooltip />
                <el-table-column prop="supplier" label="供应商" min-width="130" show-overflow-tooltip />
                <el-table-column label="物料交期" width="104" align="center" show-overflow-tooltip>
                  <template #default="{ row: material }">
                    <el-tag :type="material.delivery_status === '已完成' ? 'success' : 'danger'">{{ material.delivery_status }}</el-tag>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="model" label="型号" min-width="150" show-overflow-tooltip />
        <el-table-column prop="customer" label="客户" min-width="120" show-overflow-tooltip />
        <el-table-column prop="size" label="尺寸" width="76" show-overflow-tooltip />
        <el-table-column prop="category" label="类别" width="76" show-overflow-tooltip />
        <el-table-column prop="quantity" label="数量" width="76" align="right" show-overflow-tooltip />
        <el-table-column prop="start_date" label="开始日期" width="112" show-overflow-tooltip />
        <el-table-column prop="customer_required_date" label="交期" width="112" show-overflow-tooltip />
        <el-table-column label="样品状态" width="100" align="center" show-overflow-tooltip>
          <template #default="{ row }">
            <el-tag :type="sampleStatusTagType(row.sample_status)">{{ row.sample_status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="齐套状态" width="100" align="center" show-overflow-tooltip>
          <template #default="{ row }">
            <el-tag :type="row.completion_status === '已到齐' ? 'success' : 'danger'">{{ row.completion_status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="production_note" label="备注" min-width="130" show-overflow-tooltip />
        <el-table-column v-if="canSave || canDelete" label="操作" width="170" align="center" fixed="right">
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

    <el-dialog v-model="editing" :title="form.id ? '编辑样品登记' : '新增样品登记'" width="1120px" :close-on-click-modal="false">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="6"><el-form-item label="型号" required><el-input v-model.trim="form.model" /></el-form-item></el-col>
          <el-col :span="5"><el-form-item label="客户" required><el-input v-model.trim="form.customer" /></el-form-item></el-col>
          <el-col :span="4"><el-form-item label="尺寸"><el-input v-model.trim="form.size" /></el-form-item></el-col>
          <el-col :span="5">
            <el-form-item label="类别" required>
              <el-select v-model="form.category" filterable style="width:100%">
                <el-option v-for="name in sampleCategories" :key="name" :label="name" :value="name" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="4"><el-form-item label="数量" required><el-input v-model.trim="form.quantity" inputmode="decimal" /></el-form-item></el-col>
          <el-col :span="5"><el-form-item label="开始日期" required><el-date-picker v-model="form.start_date" value-format="YYYY-MM-DD" type="date" style="width:100%" /></el-form-item></el-col>
          <el-col :span="5"><el-form-item label="交期"><el-date-picker v-model="form.customer_required_date" value-format="YYYY-MM-DD" type="date" style="width:100%" /></el-form-item></el-col>
          <el-col :span="5">
            <el-form-item label="样品状态" required>
              <el-select v-model="form.sample_status" style="width:100%">
                <el-option v-for="status in sampleStatusOptions" :key="status" :label="status" :value="status" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="9"><el-form-item label="备注"><el-input v-model.trim="form.production_note" /></el-form-item></el-col>
        </el-row>

        <div class="section-heading">
          <div>
            <h4>物料明细</h4>
            <span>未到齐物料会在列表中红色标记</span>
          </div>
          <el-button size="small" :icon="Plus" @click="addMaterial">新增物料</el-button>
        </div>
        <el-table :data="form.materials" border :row-class-name="materialRowClassName">
          <el-table-column label="物料名称" width="130" show-overflow-tooltip>
            <template #default="{ row }">
              <el-select v-model="row.material_name" filterable placeholder="物料" style="width:100%">
                <el-option v-for="name in materialNames" :key="name" :label="name" :value="name" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="物料型号" min-width="220" show-overflow-tooltip>
            <template #default="{ row }"><el-input v-model.trim="row.material_model" /></template>
          </el-table-column>
          <el-table-column label="供应商料号" min-width="200" show-overflow-tooltip>
            <template #default="{ row }"><el-input v-model.trim="row.supplier_part_number" /></template>
          </el-table-column>
          <el-table-column label="供应商" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">
              <el-select v-model="row.supplier_id" clearable filterable placeholder="供应商" style="width:100%">
                <el-option v-for="supplier in suppliers" :key="supplier.id" :label="supplier.company_name" :value="supplier.id" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="物料交期" width="130" show-overflow-tooltip>
            <template #default="{ row }">
              <el-select v-model="row.delivery_status" style="width:100%">
                <el-option v-for="status in deliveryStatuses" :key="status" :label="status" :value="status" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90" align="center">
            <template #default="{ $index }"><el-button text type="danger" @click="form.materials.splice($index, 1)">删除</el-button></template>
          </el-table-column>
        </el-table>
      </el-form>

      <template #footer>
        <div class="dialog-footer">
          <el-button @click="editing = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="save">保存</el-button>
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
import { productionApi, type SampleDeliveryStatus, type SampleMaterial, type SamplePayload, type SampleRecord, type SampleStatus } from '../../api/production';
import { suppliersApi, type Supplier } from '../../api/suppliers';
import { canAccess } from '../../composables/usePermissions';

const props = defineProps<{ user: AccountUser }>();

const samples = ref<SampleRecord[]>([]);
const materialNames = ref<string[]>([]);
const sampleCategories = ref<string[]>([]);
const deliveryStatuses = ref<SampleDeliveryStatus[]>(['已完成', '跟进中']);
const sampleStatusOptions = ref<SampleStatus[]>(['跟进中', '已出样', '已量产']);
const suppliers = ref<Supplier[]>([]);
const query = ref('');
const statusFilter = ref('全部');
const page = ref(1);
const pageSize = 12;
const error = ref('');
const editing = ref(false);
const saving = ref(false);
const form = reactive<Omit<SamplePayload, 'materials'> & { id: number; materials: SampleMaterial[] }>({
  id: 0,
  start_date: '',
  customer: '',
  size: '',
  model: '',
  category: 'LCM',
  quantity: '1',
  customer_required_date: '',
  sample_status: '跟进中',
  production_note: '',
  materials: []
});

const statusOptions = ['全部', '未到齐', '已到齐', '跟进中物料'];
const canSave = computed(() => canAccess(props.user, 'action_sample_save'));
const canDelete = computed(() => canAccess(props.user, 'action_sample_delete'));
const filtered = computed(() => {
  const keyword = query.value.toLowerCase();
  return samples.value.filter((sample) => {
    if (statusFilter.value === '未到齐' && sample.completion_status !== '未到齐') return false;
    if (statusFilter.value === '已到齐' && sample.completion_status !== '已到齐') return false;
    if (statusFilter.value === '跟进中物料' && !sample.materials.some((item) => item.delivery_status === '跟进中')) return false;
    if (!keyword) return true;
    const materialText = sample.materials.map((item) => `${item.material_name} ${item.material_model} ${item.supplier_part_number} ${item.supplier_name}`).join(' ');
    return `${sample.customer} ${sample.model} ${sample.category} ${sample.production_note} ${materialText}`.toLowerCase().includes(keyword);
  });
});
const pageItems = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize));

watch([query, statusFilter], () => { page.value = 1; });

function emptyMaterial(): SampleMaterial {
  return {
    material_name: materialNames.value[0] || 'LCD',
    material_model: '',
    supplier_part_number: '',
    supplier_id: null,
    supplier_name: '',
    delivery_status: '跟进中'
  };
}

function resetForm(): void {
  Object.assign(form, {
    id: 0,
    start_date: '',
    customer: '',
    size: '',
    model: '',
    category: sampleCategories.value.includes('LCM') ? 'LCM' : sampleCategories.value[0] || 'LCM',
    quantity: '1',
    customer_required_date: '',
    sample_status: '跟进中',
    production_note: '',
    materials: [emptyMaterial()]
  });
}

function payloadFromForm(): SamplePayload {
  return {
    start_date: form.start_date,
    customer: form.customer,
    size: form.size,
    model: form.model,
    category: form.category,
    quantity: form.quantity,
    customer_required_date: form.customer_required_date,
    sample_status: form.sample_status,
    production_note: form.production_note,
    materials: form.materials.map((item) => ({
      material_name: item.material_name,
      material_model: item.material_model,
      supplier_part_number: item.supplier_part_number,
      supplier_id: item.supplier_id,
      delivery_status: item.delivery_status
    }))
  };
}

function materialRowClassName({ row }: { row: SampleMaterial }): string {
  return row.delivery_status === '跟进中' ? 'pending-material-row' : '';
}

function sampleStatusTagType(status: SampleStatus): 'info' | 'primary' | 'success' {
  if (status === '已量产') return 'success';
  if (status === '已出样') return 'primary';
  return 'info';
}

function addMaterial(): void {
  form.materials.push(emptyMaterial());
}

async function load(): Promise<void> {
  try {
    error.value = '';
    const [nameResponse, categoryResponse, statusResponse, sampleStatusResponse, sampleResponse, supplierResponse] = await Promise.all([
      productionApi.sampleMaterialNames(),
      productionApi.sampleCategories(),
      productionApi.sampleStatuses(),
      productionApi.sampleProductionStatuses(),
      productionApi.listSamples(),
      suppliersApi.list().catch(() => ({ items: [] as Supplier[] }))
    ]);
    materialNames.value = nameResponse.items;
    sampleCategories.value = categoryResponse.items;
    deliveryStatuses.value = statusResponse.items;
    sampleStatusOptions.value = sampleStatusResponse.items;
    samples.value = sampleResponse.items;
    suppliers.value = supplierResponse.items;
    if ((page.value - 1) * pageSize >= samples.value.length) page.value = 1;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '样品登记加载失败';
  }
}

function openCreate(): void {
  resetForm();
  editing.value = true;
}

function openEdit(sample: SampleRecord): void {
  Object.assign(form, {
    id: sample.id,
    start_date: sample.start_date,
    customer: sample.customer,
    size: sample.size,
    model: sample.model,
    category: sample.category,
    quantity: sample.quantity,
    customer_required_date: sample.customer_required_date,
    sample_status: sample.sample_status,
    production_note: sample.production_note,
    materials: sample.materials.map((item) => ({ ...item }))
  });
  editing.value = true;
}

async function save(): Promise<void> {
  saving.value = true;
  try {
    error.value = '';
    if (form.id) await productionApi.updateSample(form.id, payloadFromForm());
    else await productionApi.createSample(payloadFromForm());
    editing.value = false;
    ElMessage.success('样品登记已保存。');
    await load();
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '样品登记保存失败', '保存失败', { type: 'error' });
  } finally {
    saving.value = false;
  }
}

async function remove(sample: SampleRecord): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除样品“${sample.model}”？`, '删除确认', { type: 'warning' });
    await productionApi.deleteSample(sample.id);
    ElMessage.success('样品登记已删除。');
    await load();
  } catch (exception) {
    if (exception instanceof Error) error.value = exception.message;
  }
}

onMounted(load);
</script>

<style scoped>
.material-panel {
  padding: 12px 18px;
  background: #f8fafc;
}

.section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 8px 0 10px;
}

.section-heading h4 {
  margin: 0;
  color: #1f2937;
}

.section-heading span {
  color: #6b7280;
  font-size: 13px;
}

:deep(.pending-material-row) {
  --el-table-tr-bg-color: #fff1f2;
  color: #991b1b;
}
</style>
