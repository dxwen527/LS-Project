<template>
  <div v-if="checking" class="app-loading">
    <el-icon class="is-loading"><Loading /></el-icon>
    <span>正在验证登录状态...</span>
  </div>
  <LoginView v-else-if="!user" @logged-in="handleLogin" />
  <AppShell
    v-else
    :user="user"
    :active-module="activeModule"
    :contract-view="contractView"
    :account-view="accountView"
    @navigate-contract="openContract"
    @navigate-reconciliation="activeModule = 'reconciliation'"
    @navigate-account="openAccount"
    @logout="logout"
  >
    <ContractLayout v-if="activeModule === 'contract'" :view="contractView" @view-change="openContract" />
    <ReconciliationView v-else-if="activeModule === 'reconciliation'" />
    <AccountLayout v-else :view="accountView" />
  </AppShell>
</template>

<script setup lang="ts">
import { Loading } from '@element-plus/icons-vue';
import { ref, watch } from 'vue';
import type { AccountUser } from './api/accounts';
import { useAuth } from './composables/useAuth';
import { canAccess, firstAccessibleAccountView, firstAccessibleContractView } from './composables/usePermissions';
import AppShell from './layouts/AppShell.vue';
import AccountLayout from './components/AccountLayout.vue';
import ContractLayout from './components/ContractLayout.vue';
import LoginView from './views/auth/LoginView.vue';
import ReconciliationView from './views/reconciliation/ReconciliationView.vue';

const { user, checking, setUser, logout } = useAuth();
const activeModule = ref<'contract' | 'reconciliation' | 'accounts'>('contract');
const contractView = ref<'new' | 'history'>('new');
const accountView = ref<'users' | 'roles' | 'permissions'>('users');

function can(permission: string): boolean {
  return canAccess(user.value, permission);
}

function openContract(view: 'new' | 'history'): void {
  if (!can(view === 'new' ? 'nav_contract_new' : 'nav_contract_history')) return;
  activeModule.value = 'contract';
  contractView.value = view;
}

function openAccount(view: 'users' | 'roles' | 'permissions'): void {
  const permission = { users: 'nav_accounts_users', roles: 'nav_accounts_roles', permissions: 'nav_accounts_permissions' }[view];
  if (!can(permission)) return;
  activeModule.value = 'accounts';
  accountView.value = view;
}

function selectLanding(): void {
  if (can('nav_contract_new') || can('nav_contract_history')) openContract(firstAccessibleContractView(user.value));
  else if (can('nav_reconciliation')) activeModule.value = 'reconciliation';
  else openAccount(firstAccessibleAccountView(user.value));
}

function handleLogin(currentUser: AccountUser): void {
  setUser(currentUser);
  selectLanding();
}

watch(user, (currentUser) => {
  if (currentUser) selectLanding();
}, { immediate: false });
</script>
