<template>
  <section class="management-page permission-page">
    <div class="management-toolbar"><button type="button" @click="load">刷新</button><span class="muted">选择角色后勾选其可访问的菜单和操作。</span></div>
    <p v-if="error" class="form-error">{{ error }}</p>
    <div class="permission-grid"><aside class="role-picker"><h3>角色</h3><button v-for="role in roles" :key="role.id" :class="{ active: selectedId === role.id }" type="button" @click="selectRole(role.id)"><span>{{ role.name }}</span><span>{{ role.permissions.length }}</span></button></aside><section class="permission-list"><div class="permission-heading"><div><h3>{{ selectedRole?.name || '请选择角色' }}</h3><p>菜单权限决定可见页面；操作权限决定可修改范围。</p></div><button class="primary" type="button" :disabled="!selectedRole || saving" @click="save">{{ saving ? '正在保存...' : '保存权限' }}</button></div><template v-for="group in groups" :key="group.name"><div class="permission-group"><h4>{{ group.name }}</h4><label v-for="item in group.items" :key="item.codename" class="permission-item"><input v-model="selectedPermissions" type="checkbox" :value="item.codename" /><span>{{ item.name }}</span><small>{{ item.kind === 'menu' ? '菜单' : '操作' }}</small></label></div></template></section></div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { accountsApi, type AccountRole, type PermissionItem } from '../api/accounts';
const roles = ref<AccountRole[]>([]); const permissions = ref<PermissionItem[]>([]); const selectedId = ref(0); const selectedPermissions = ref<string[]>([]); const saving = ref(false); const error = ref('');
const selectedRole = computed(() => roles.value.find((role) => role.id === selectedId.value)); const groups = computed(() => { const map = new Map<string, PermissionItem[]>(); permissions.value.forEach((item) => map.set(item.group, [...(map.get(item.group) || []), item])); return [...map].map(([name, items]) => ({ name, items })); });
async function load(): Promise<void> { try { error.value = ''; const [rolesResult, permissionsResult] = await Promise.all([accountsApi.roles(), accountsApi.permissions()]); roles.value = rolesResult.items; permissions.value = permissionsResult.items; selectRole(selectedId.value || roles.value[0]?.id || 0); } catch (exception) { error.value = exception instanceof Error ? exception.message : '权限加载失败'; } }
function selectRole(id: number): void { selectedId.value = id; selectedPermissions.value = [...(roles.value.find((role) => role.id === id)?.permissions || [])]; }
async function save(): Promise<void> { if (!selectedRole.value) return; saving.value = true; try { const updated = await accountsApi.savePermissions(selectedRole.value.id, selectedPermissions.value); roles.value = roles.value.map((role) => role.id === updated.role.id ? updated.role : role); selectRole(updated.role.id); } catch (exception) { error.value = exception instanceof Error ? exception.message : '权限保存失败'; } finally { saving.value = false; } }
onMounted(load);
</script>
