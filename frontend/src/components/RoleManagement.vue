<template>
  <section class="management-page">
    <div class="management-toolbar"><button class="primary" type="button" @click="openCreate">新增角色</button><button type="button" @click="load">刷新</button><input v-model.trim="query" type="search" placeholder="搜索角色名称" /></div>
    <p v-if="error" class="form-error">{{ error }}</p>
    <div class="table-wrap management-table"><table><thead><tr><th>角色名称</th><th>状态</th><th>权限数量</th><th>操作</th></tr></thead><tbody><tr v-for="role in pageItems" :key="role.id"><td>{{ role.name }}</td><td><span :class="['status-tag', role.is_active ? 'active' : 'inactive']">{{ role.is_active ? '启用' : '停用' }}</span></td><td>{{ role.permissions.length }}</td><td class="row-actions"><button type="button" @click="openEdit(role)">编辑</button><button class="danger-link" type="button" @click="remove(role)">删除</button></td></tr></tbody></table></div>
    <div class="list-pagination"><span>共 {{ filtered.length }} 条</span><button type="button" :disabled="page === 1" @click="page--">上一页</button><span>{{ page }} / {{ pages }}</span><button type="button" :disabled="page === pages" @click="page++">下一页</button></div>
    <div v-if="editing" class="modal-backdrop"><form class="modal-card form-dialog" @submit.prevent="save"><header><h2>{{ form.id ? '编辑角色' : '新增角色' }}</h2></header><label>角色名称<input v-model.trim="form.name" required /></label><label class="toggle-row"><input v-model="form.is_active" type="checkbox" /> 启用角色</label><div class="modal-actions"><button type="button" @click="editing = false">取消</button><button class="primary" type="submit">保存</button></div></form></div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue';
import { accountsApi, type AccountRole } from '../api/accounts';
const roles = ref<AccountRole[]>([]); const query = ref(''); const page = ref(1); const error = ref(''); const editing = ref(false); const form = reactive({ id: 0, name: '', is_active: true });
const filtered = computed(() => roles.value.filter((role) => role.name.includes(query.value))); const pages = computed(() => Math.max(1, Math.ceil(filtered.value.length / 10))); const pageItems = computed(() => filtered.value.slice((page.value - 1) * 10, page.value * 10)); watch([query, pages], () => { if (page.value > pages.value) page.value = 1; });
async function load(): Promise<void> { try { error.value = ''; roles.value = (await accountsApi.roles()).items; } catch (exception) { error.value = exception instanceof Error ? exception.message : '角色加载失败'; } }
function openCreate(): void { Object.assign(form, { id: 0, name: '', is_active: true }); editing.value = true; } function openEdit(role: AccountRole): void { Object.assign(form, { id: role.id, name: role.name, is_active: role.is_active }); editing.value = true; }
async function save(): Promise<void> { try { if (form.id) await accountsApi.updateRole(form.id, { name: form.name, is_active: form.is_active }); else await accountsApi.createRole({ name: form.name, is_active: form.is_active }); editing.value = false; await load(); } catch (exception) { error.value = exception instanceof Error ? exception.message : '保存失败'; } }
async function remove(role: AccountRole): Promise<void> { if (!window.confirm(`确认删除角色“${role.name}”？`)) return; try { await accountsApi.deleteRole(role.id); await load(); } catch (exception) { error.value = exception instanceof Error ? exception.message : '删除失败'; } }
onMounted(load);
</script>
