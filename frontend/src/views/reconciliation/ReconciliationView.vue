<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="management-toolbar">
        <div class="toolbar-left">
          <el-button type="primary" :icon="Plus" @click="openCreate">新增供应商</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
        </div>
        <el-input v-model.trim="query" clearable placeholder="搜索公司名、联系人或电话" style="width: 320px" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      <el-table :data="pageItems" border stripe style="margin-top: 12px">
        <el-table-column prop="company_name" label="公司名" min-width="190" show-overflow-tooltip />
        <el-table-column prop="contact_name" label="联系人" width="120" show-overflow-tooltip />
        <el-table-column prop="phone" label="联系电话" width="150" show-overflow-tooltip />
        <el-table-column prop="address" label="地址" min-width="220" show-overflow-tooltip />
        <el-table-column label="税号" min-width="150" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.tax_number) }}</template></el-table-column>
        <el-table-column label="公司账户号码" min-width="170" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.account_number) }}</template></el-table-column>
        <el-table-column label="开户行" min-width="190" show-overflow-tooltip><template #default="{ row }">{{ optionalText(row.bank_branch) }}</template></el-table-column>
        <el-table-column label="操作" width="170" align="center">
          <template #default="{ row }">
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" type="danger" @click="remove(row)">删除</el-button>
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

    <el-dialog v-model="editing" :title="form.id ? '编辑供应商' : '新增供应商'" width="620px">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="12"><el-form-item label="公司名" required><el-input v-model.trim="form.company_name" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="联系人" required><el-input v-model.trim="form.contact_name" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="联系电话" required><el-input v-model.trim="form.phone" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="税号"><el-input v-model.trim="form.tax_number" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="地址" required><el-input v-model.trim="form.address" /></el-form-item>
        <el-row :gutter="12">
          <el-col :span="12"><el-form-item label="公司账户号码"><el-input v-model.trim="form.account_number" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="开户行"><el-input v-model.trim="form.bank_branch" /></el-form-item></el-col>
        </el-row>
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
import { suppliersApi, type Supplier, type SupplierPayload } from '../../api/suppliers';

const suppliers = ref<Supplier[]>([]);
const query = ref('');
const page = ref(1);
const pageSize = 15;
const error = ref('');
const editing = ref(false);
const saving = ref(false);
const form = reactive<SupplierPayload & { id: number }>({
  id: 0,
  company_name: '',
  contact_name: '',
  phone: '',
  address: '',
  tax_number: '',
  account_number: '',
  bank_branch: ''
});

const filtered = computed(() => {
  const keyword = query.value.toLowerCase();
  if (!keyword) return suppliers.value;
  return suppliers.value.filter((supplier) =>
    `${supplier.company_name} ${supplier.contact_name} ${supplier.phone}`.toLowerCase().includes(keyword)
  );
});
const pageItems = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize));

watch(query, () => { page.value = 1; });

function optionalText(value: string): string {
  return value || '-';
}

function resetForm(): void {
  Object.assign(form, {
    id: 0,
    company_name: '',
    contact_name: '',
    phone: '',
    address: '',
    tax_number: '',
    account_number: '',
    bank_branch: ''
  });
}

function payloadFromForm(): SupplierPayload {
  return {
    company_name: form.company_name,
    contact_name: form.contact_name,
    phone: form.phone,
    address: form.address,
    tax_number: form.tax_number,
    account_number: form.account_number,
    bank_branch: form.bank_branch
  };
}

async function load(): Promise<void> {
  try {
    error.value = '';
    suppliers.value = (await suppliersApi.list()).items;
    if ((page.value - 1) * pageSize >= suppliers.value.length) page.value = 1;
  } catch (exception) {
    suppliers.value = [];
    error.value = exception instanceof Error ? exception.message : '供应商加载失败';
  }
}

function openCreate(): void {
  resetForm();
  editing.value = true;
}

function openEdit(supplier: Supplier): void {
  Object.assign(form, supplier);
  editing.value = true;
}

async function save(): Promise<void> {
  saving.value = true;
  try {
    error.value = '';
    if (form.id) await suppliersApi.update(form.id, payloadFromForm());
    else await suppliersApi.create(payloadFromForm());
    editing.value = false;
    ElMessage.success('供应商已保存。');
    await load();
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '供应商保存失败', '保存失败', { type: 'error' });
  } finally {
    saving.value = false;
  }
}

async function remove(supplier: Supplier): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除供应商“${supplier.company_name}”？`, '删除确认', { type: 'warning' });
    await suppliersApi.delete(supplier.id);
    ElMessage.success('供应商已删除。');
    await load();
  } catch (exception) {
    if (exception instanceof Error) error.value = exception.message;
  }
}

onMounted(load);
</script>
