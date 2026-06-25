<template>
  <section class="management-page">
    <div class="management-toolbar">
      <button class="primary" type="button" @click="openCreate">新增用户</button>
      <button type="button" @click="load">刷新</button>
      <input v-model.trim="query" type="search" placeholder="搜索账号、姓名或角色" />
    </div>
    <p v-if="error" class="form-error">{{ error }}</p>
    <div class="table-wrap management-table"><table><thead><tr><th>账号</th><th>姓名</th><th>角色</th><th>联系方式</th><th>状态</th><th>操作</th></tr></thead>
      <tbody><tr v-for="user in pageItems" :key="user.id"><td>{{ user.username }}</td><td>{{ user.name }}</td><td>{{ user.role_name }}</td><td>{{ user.phone || user.email || '-' }}</td><td><span :class="['status-tag', user.is_active ? 'active' : 'inactive']">{{ user.is_active ? '启用' : '停用' }}</span></td><td class="row-actions"><button type="button" @click="openEdit(user)">编辑</button><button type="button" @click="openPassword(user)">重置密码</button><button class="danger-link" type="button" :disabled="user.is_superuser" @click="remove(user)">删除</button></td></tr></tbody>
    </table></div>
    <div class="list-pagination"><span>共 {{ filtered.length }} 条</span><button type="button" :disabled="page === 1" @click="page--">上一页</button><span>{{ page }} / {{ pages }}</span><button type="button" :disabled="page === pages" @click="page++">下一页</button></div>
    <div v-if="editing" class="modal-backdrop"><form class="modal-card form-dialog" @submit.prevent="save"><header><h2>{{ form.id ? '编辑用户' : '新增用户' }}</h2></header><label>账号<input v-model.trim="form.username" required /></label><label>姓名<input v-model.trim="form.name" required /></label><label v-if="!form.id">初始密码<input v-model="form.password" type="password" minlength="6" required /></label><label>角色<select v-model.number="form.role_id" required><option :value="0" disabled>请选择角色</option><option v-for="role in roles" :key="role.id" :value="role.id">{{ role.name }}</option></select></label><label>手机<input v-model.trim="form.phone" /></label><label>邮箱<input v-model.trim="form.email" type="email" /></label><label class="toggle-row"><input v-model="form.is_active" type="checkbox" /> 启用账号</label><div class="modal-actions"><button type="button" @click="editing = false">取消</button><button class="primary" type="submit">保存</button></div></form></div>
    <div v-if="passwordUser" class="modal-backdrop"><form class="modal-card confirm-dialog" @submit.prevent="savePassword"><h2>重置密码</h2><p>为 {{ passwordUser.name }} 设置新密码。</p><input v-model="newPassword" type="password" minlength="6" placeholder="至少 6 位" required /><div class="modal-actions"><button type="button" @click="passwordUser = null">取消</button><button class="primary" type="submit">确认重置</button></div></form></div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { accountsApi, type AccountRole, type AccountUser } from '../api/accounts';
const users = ref<AccountUser[]>([]); const roles = ref<AccountRole[]>([]); const query = ref(''); const page = ref(1); const error = ref(''); const editing = ref(false); const passwordUser = ref<AccountUser | null>(null); const newPassword = ref('');
const form = reactive({ id: 0, username: '', name: '', password: '', role_id: 0, phone: '', email: '', is_active: true });
const filtered = computed(() => users.value.filter((user) => `${user.username} ${user.name} ${user.role_name}`.toLowerCase().includes(query.value.toLowerCase()))); const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / 10))); const pageItems = computed(() => filtered.value.slice((page.value - 1) * 10, page.value * 10)); watch([query, pages], () => { if (page.value > pages.value) page.value = 1; });
async function load(): Promise<void> { try { error.value = ''; const [userData, roleData] = await Promise.all([accountsApi.users(), accountsApi.roles()]); users.value = userData.items; roles.value = roleData.items; } catch (exception) { error.value = exception instanceof Error ? exception.message : '用户加载失败'; } }
function openCreate(): void { Object.assign(form, { id: 0, username: '', name: '', password: '', role_id: roles.value[0]?.id || 0, phone: '', email: '', is_active: true }); editing.value = true; }
function openEdit(user: AccountUser): void { Object.assign(form, { id: user.id, username: user.username, name: user.name, password: '', role_id: user.role_id, phone: user.phone, email: user.email, is_active: user.is_active }); editing.value = true; }
async function save(): Promise<void> { try { const payload = { username: form.username, name: form.name, role_id: form.role_id, phone: form.phone, email: form.email, is_active: form.is_active }; if (form.id) await accountsApi.updateUser(form.id, payload); else await accountsApi.createUser({ ...payload, password: form.password }); editing.value = false; await load(); } catch (exception) { error.value = exception instanceof Error ? exception.message : '保存失败'; } }
function openPassword(user: AccountUser): void { passwordUser.value = user; newPassword.value = ''; }
async function savePassword(): Promise<void> { if (!passwordUser.value) return; try { await accountsApi.resetPassword(passwordUser.value.id, newPassword.value); passwordUser.value = null; } catch (exception) { error.value = exception instanceof Error ? exception.message : '重置失败'; } }
async function remove(user: AccountUser): Promise<void> { if (!window.confirm(`确认删除用户“${user.name}”？`)) return; try { await accountsApi.deleteUser(user.id); await load(); } catch (exception) { error.value = exception instanceof Error ? exception.message : '删除失败'; } }
onMounted(load);
</script>
