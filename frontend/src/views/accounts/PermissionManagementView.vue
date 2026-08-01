<template>
  <div class="page-shell">
    <div class="permission-grid">
      <el-card shadow="never">
        <template #header>角色</template>
        <div class="role-list">
          <el-button v-for="role in roles" :key="role.id" :type="selectedId === role.id ? 'primary' : 'default'" @click="selectRole(role.id)">
            <span>{{ role.name }}</span><el-tag size="small">{{ role.permissions.length }}</el-tag>
          </el-button>
        </div>
      </el-card>
      <el-card shadow="never">
        <template #header>
          <div class="history-toolbar">
            <div><strong>{{ selectedRole?.name || '请选择角色' }}</strong><div class="muted">菜单权限决定可见页面；操作权限决定可修改范围。</div></div>
            <el-button type="primary" :loading="saving" :disabled="!selectedRole" @click="save">保存权限</el-button>
          </div>
        </template>
        <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
        <div class="permission-groups">
          <section v-for="group in groups" :key="group.name" class="permission-group">
            <h3>{{ group.name }}</h3>
            <el-checkbox-group v-model="selectedPermissions">
              <el-checkbox v-for="item in group.items" :key="item.codename" :label="item.codename">
                {{ item.name }} <el-tag size="small" :type="item.kind === 'menu' ? 'primary' : 'info'">{{ item.kind === 'menu' ? '菜单' : '操作' }}</el-tag>
              </el-checkbox>
            </el-checkbox-group>
          </section>
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, onMounted, ref } from 'vue';
import { accountsApi, type AccountRole, type PermissionItem } from '../../api/accounts';
const roles = ref<AccountRole[]>([]);
const permissions = ref<PermissionItem[]>([]);
const selectedId = ref(0);
const selectedPermissions = ref<string[]>([]);
const saving = ref(false);
const error = ref('');
const selectedRole = computed(() => roles.value.find((role) => role.id === selectedId.value));
const groups = computed(() => {
  const map = new Map<string, PermissionItem[]>();
  permissions.value.forEach((item) => map.set(item.group, [...(map.get(item.group) || []), item]));
  return [...map].map(([name, items]) => ({ name, items }));
});
async function load(): Promise<void> {
  try {
    error.value = '';
    const [rolesResult, permissionsResult] = await Promise.all([accountsApi.roles({ all: true }), accountsApi.permissions()]);
    roles.value = rolesResult.items;
    permissions.value = permissionsResult.items;
    selectRole(selectedId.value || roles.value[0]?.id || 0);
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '权限加载失败';
  }
}
function selectRole(id: number): void {
  selectedId.value = id;
  selectedPermissions.value = [...(roles.value.find((role) => role.id === id)?.permissions || [])];
}
async function save(): Promise<void> {
  if (!selectedRole.value) return;
  saving.value = true;
  try {
    error.value = '';
    const updated = await accountsApi.savePermissions(selectedRole.value.id, selectedPermissions.value);
    roles.value = roles.value.map((role) => role.id === updated.role.id ? updated.role : role);
    selectRole(updated.role.id);
    ElMessage.success('权限已保存。');
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '权限保存失败', '保存失败', { type: 'error' });
  } finally {
    saving.value = false;
  }
}
onMounted(load);
</script>
