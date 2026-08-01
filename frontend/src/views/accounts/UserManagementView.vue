<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="management-toolbar">
        <div class="toolbar-left">
          <el-button type="primary" :icon="Plus" @click="openCreate">新增用户</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
        </div>
        <el-input v-model.trim="query" clearable placeholder="搜索账号、姓名或角色" style="width: 300px" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
      <el-table :data="pageItems" border stripe style="margin-top: 12px">
        <el-table-column prop="username" label="账号" min-width="130" show-overflow-tooltip />
        <el-table-column prop="name" label="姓名" min-width="120" show-overflow-tooltip />
        <el-table-column prop="role_name" label="角色" min-width="140" show-overflow-tooltip />
        <el-table-column label="联系方式" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">{{ row.phone || row.email || '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100" align="center" show-overflow-tooltip>
          <template #default="{ row }"><el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '启用' : '停用' }}</el-tag></template>
        </el-table-column>
        <el-table-column label="操作" width="250" align="center">
          <template #default="{ row }">
            <el-button size="small" @click="openEdit(row)">编辑</el-button>
            <el-button size="small" @click="openPassword(row)">重置密码</el-button>
            <el-button size="small" type="danger" :disabled="row.is_superuser" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination style="margin-top: 14px; justify-content: flex-end" layout="prev, pager, next, total" :page-size="pageSize" :total="totalUsers" v-model:current-page="page" @current-change="load" />
    </el-card>

    <el-dialog v-model="editing" :title="form.id ? '编辑用户' : '新增用户'" width="520px">
      <el-form label-position="top">
        <el-form-item label="账号" required><el-input v-model.trim="form.username" /></el-form-item>
        <el-form-item label="姓名" required><el-input v-model.trim="form.name" /></el-form-item>
        <el-form-item v-if="!form.id" label="初始密码" required><el-input v-model="form.password" type="password" show-password minlength="6" /></el-form-item>
        <el-form-item label="角色" required><el-select v-model="form.role_id" style="width:100%"><el-option v-for="role in roles" :key="role.id" :label="role.name" :value="role.id" /></el-select></el-form-item>
        <el-form-item label="手机"><el-input v-model.trim="form.phone" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model.trim="form.email" type="email" /></el-form-item>
        <el-form-item label="状态"><el-switch v-model="form.is_active" active-text="启用账号" /></el-form-item>
      </el-form>
      <template #footer><div class="dialog-footer"><el-button @click="editing = false">取消</el-button><el-button type="primary" @click="save">保存</el-button></div></template>
    </el-dialog>

    <el-dialog v-model="passwordOpen" title="重置密码" width="420px">
      <p>为 {{ passwordUser?.name }} 设置新密码。</p>
      <el-input v-model="newPassword" type="password" show-password minlength="6" placeholder="至少 6 位" />
      <template #footer><div class="dialog-footer"><el-button @click="passwordOpen = false">取消</el-button><el-button type="primary" @click="savePassword">确认重置</el-button></div></template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus, Refresh } from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { accountsApi, type AccountRole, type AccountUser } from '../../api/accounts';

const users = ref<AccountUser[]>([]);
const roles = ref<AccountRole[]>([]);
const query = ref('');
const page = ref(1);
const pageSize = 15;
const totalUsers = ref(0);
const error = ref('');
const editing = ref(false);
const passwordOpen = ref(false);
const passwordUser = ref<AccountUser | null>(null);
const newPassword = ref('');
const form = reactive({ id: 0, username: '', name: '', password: '', role_id: 0, phone: '', email: '', is_active: true });
const pageItems = computed(() => users.value);
let queryTimer = 0;
watch(query, () => {
  page.value = 1;
  window.clearTimeout(queryTimer);
  queryTimer = window.setTimeout(() => { void load(); }, 250);
});

async function load(): Promise<void> {
  try {
    error.value = '';
    const [userData, roleData] = await Promise.all([
      accountsApi.users({ page: page.value, pageSize, query: query.value }),
      accountsApi.roles({ all: true })
    ]);
    users.value = userData.items;
    totalUsers.value = userData.total;
    roles.value = roleData.items;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '用户加载失败';
  }
}

function openCreate(): void {
  Object.assign(form, { id: 0, username: '', name: '', password: '', role_id: roles.value[0]?.id || 0, phone: '', email: '', is_active: true });
  editing.value = true;
}

function openEdit(user: AccountUser): void {
  Object.assign(form, { id: user.id, username: user.username, name: user.name, password: '', role_id: user.role_id, phone: user.phone, email: user.email, is_active: user.is_active });
  editing.value = true;
}

async function save(): Promise<void> {
  try {
    error.value = '';
    const payload = { username: form.username, name: form.name, role_id: form.role_id, phone: form.phone, email: form.email, is_active: form.is_active };
    if (form.id) await accountsApi.updateUser(form.id, payload);
    else await accountsApi.createUser({ ...payload, password: form.password });
    editing.value = false;
    ElMessage.success('用户已保存。');
    await load();
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '保存失败', '保存失败', { type: 'error' });
  }
}

function openPassword(user: AccountUser): void {
  passwordUser.value = user;
  newPassword.value = '';
  passwordOpen.value = true;
}

async function savePassword(): Promise<void> {
  if (!passwordUser.value) return;
  try {
    error.value = '';
    await accountsApi.resetPassword(passwordUser.value.id, newPassword.value);
    passwordOpen.value = false;
    ElMessage.success('密码已重置。');
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '重置失败', '重置失败', { type: 'error' });
  }
}

async function remove(user: AccountUser): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除用户“${user.name}”？`, '删除确认', { type: 'warning' });
    await accountsApi.deleteUser(user.id);
    await load();
  } catch (exception) {
    if (exception instanceof Error) error.value = exception.message;
  }
}

onMounted(load);
</script>
