<template>
  <UserManagementView v-if="view === 'users'" />
  <RoleManagementView v-else-if="view === 'roles'" />
  <PermissionManagementView v-else />
</template>

<script setup lang="ts">
import PermissionManagementView from '../views/accounts/PermissionManagementView.vue';
import RoleManagementView from '../views/accounts/RoleManagementView.vue';
import UserManagementView from '../views/accounts/UserManagementView.vue';

defineProps<{ view: 'users' | 'roles' | 'permissions' }>();
</script>
