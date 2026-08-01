<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="management-toolbar">
        <div class="toolbar-left"><el-button type="primary" :icon="Plus" @click="openCreate">新增角色</el-button><el-button :icon="Refresh" @click="load">刷新</el-button></div>
        <el-input v-model.trim="query" clearable placeholder="搜索角色名称" style="width: 260px" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      <el-table :data="pageItems" border stripe style="margin-top: 12px">
        <el-table-column prop="name" label="角色名称" show-overflow-tooltip />
        <el-table-column label="状态" width="120" align="center" show-overflow-tooltip><template #default="{ row }"><el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag></template></el-table-column>
        <el-table-column label="权限数量" width="120" align="right" show-overflow-tooltip><template #default="{ row }">{{ row.permissions.length }}</template></el-table-column>
        <el-table-column label="操作" width="170" align="center"><template #default="{ row }"><el-button size="small" @click="openEdit(row)">编辑</el-button><el-button size="small" type="danger" @click="remove(row)">删除</el-button></template></el-table-column>
      </el-table>
      <el-pagination style="margin-top: 14px; justify-content: flex-end" layout="prev, pager, next, total" :page-size="pageSize" :total="totalRoles" v-model:current-page="page" @current-change="load" />
    </el-card>

    <el-dialog v-model="editing" :title="form.id ? '编辑角色' : '新增角色'" width="420px">
      <el-form label-position="top">
        <el-form-item label="角色名称" required><el-input v-model.trim="form.name" /></el-form-item>
        <el-form-item label="状态"><el-switch v-model="form.is_active" active-text="启用角色" /></el-form-item>
      </el-form>
      <template #footer><div class="dialog-footer"><el-button @click="editing = false">取消</el-button><el-button type="primary" @click="save">保存</el-button></div></template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus, Refresh } from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { accountsApi, type AccountRole } from '../../api/accounts';
const roles = ref<AccountRole[]>([]);
const query = ref('');
const page = ref(1);
const pageSize = 15;
const totalRoles = ref(0);
const error = ref('');
const editing = ref(false);
const form = reactive({ id: 0, name: '', is_active: true });
const pageItems = computed(() => roles.value);
let queryTimer = 0;
watch(query, () => {
  page.value = 1;
  window.clearTimeout(queryTimer);
  queryTimer = window.setTimeout(() => { void load(); }, 250);
});
async function load(): Promise<void> {
  try {
    error.value = '';
    const response = await accountsApi.roles({ page: page.value, pageSize, query: query.value });
    roles.value = response.items;
    totalRoles.value = 'total' in response ? response.total : response.items.length;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '角色加载失败';
  }
}
function openCreate(): void { Object.assign(form, { id: 0, name: '', is_active: true }); editing.value = true; }
function openEdit(role: AccountRole): void { Object.assign(form, { id: role.id, name: role.name, is_active: role.is_active }); editing.value = true; }
async function save(): Promise<void> {
  try {
    error.value = '';
    if (form.id) await accountsApi.updateRole(form.id, { name: form.name, is_active: form.is_active });
    else await accountsApi.createRole({ name: form.name, is_active: form.is_active });
    editing.value = false;
    ElMessage.success('角色已保存。');
    await load();
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '保存失败', '保存失败', { type: 'error' });
  }
}
async function remove(role: AccountRole): Promise<void> { try { await ElMessageBox.confirm(`确认删除角色“${role.name}”？`, '删除确认', { type: 'warning' }); await accountsApi.deleteRole(role.id); await load(); } catch (exception) { if (exception instanceof Error) error.value = exception.message; } }
onMounted(load);
</script>
