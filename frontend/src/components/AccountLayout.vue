<template>
  <section class="module-shell"><div class="module-header"><div><p class="eyebrow">账号管理</p><h1>{{ title }}</h1><p>{{ description }}</p></div></div><UserManagement v-if="view === 'users'" /><RoleManagement v-else-if="view === 'roles'" /><PermissionManagement v-else /></section>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import PermissionManagement from './PermissionManagement.vue';
import RoleManagement from './RoleManagement.vue';
import UserManagement from './UserManagement.vue';
const props = defineProps<{ view: 'users' | 'roles' | 'permissions' }>();
const title = computed(() => ({ users: '用户管理', roles: '角色管理', permissions: '权限管理' })[props.view]);
const description = computed(() => ({ users: '维护系统用户、角色和账号状态。', roles: '维护业务角色及其启用状态。', permissions: '按角色分配菜单与操作权限。' })[props.view]);
</script>
