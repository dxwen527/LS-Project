<template>
  <div v-if="checking" class="app-loading">正在验证登录状态...</div>
  <LoginPage v-else-if="!user" @logged-in="handleLogin" />
  <div v-else class="app-shell">
    <aside class="sidebar" aria-label="主导航">
      <div class="brand"><span class="brand-mark" aria-hidden="true">LS</span><div><strong>隆深业务管理系统</strong><small>Business Console</small></div></div>
      <nav class="main-nav">
        <template v-if="can('nav_contract_new') || can('nav_contract_history')">
          <button class="nav-section" :class="{ active: activeModule === 'contract' }" type="button" @click="openFirstContract"><span class="nav-icon" aria-hidden="true">HT</span><span class="nav-label">合同管理</span><span class="chevron" aria-hidden="true">⌄</span></button>
          <button v-if="can('nav_contract_new')" class="nav-child" :class="{ active: activeModule === 'contract' && contractView === 'new' }" type="button" @click="openContract('new')">新建合同</button>
          <button v-if="can('nav_contract_history')" class="nav-child" :class="{ active: activeModule === 'contract' && contractView === 'history' }" type="button" @click="openContract('history')">历史订单</button>
        </template>
        <button v-if="can('nav_reconciliation')" class="nav-section" :class="{ active: activeModule === 'reconciliation' }" type="button" @click="activeModule = 'reconciliation'"><span class="nav-icon" aria-hidden="true">DZ</span><span class="nav-label">对账管理</span><span class="nav-pill">预留</span></button>
        <template v-if="can('nav_accounts_users') || can('nav_accounts_roles') || can('nav_accounts_permissions')">
          <button class="nav-section" :class="{ active: activeModule === 'accounts' }" type="button" @click="openFirstAccount"><span class="nav-icon" aria-hidden="true">ZH</span><span class="nav-label">账号管理</span><span class="chevron" aria-hidden="true">⌄</span></button>
          <button v-if="can('nav_accounts_users')" class="nav-child" :class="{ active: activeModule === 'accounts' && accountView === 'users' }" type="button" @click="openAccount('users')">用户管理</button>
          <button v-if="can('nav_accounts_roles')" class="nav-child" :class="{ active: activeModule === 'accounts' && accountView === 'roles' }" type="button" @click="openAccount('roles')">角色管理</button>
          <button v-if="can('nav_accounts_permissions')" class="nav-child" :class="{ active: activeModule === 'accounts' && accountView === 'permissions' }" type="button" @click="openAccount('permissions')">权限管理</button>
        </template>
      </nav>
      <footer class="account-summary"><span>{{ user.name }}</span><small>{{ user.role_name }}</small><button type="button" @click="logout">退出登录</button></footer>
    </aside>
    <main class="content"><ContractLayout v-if="activeModule === 'contract'" :view="contractView" @view-change="openContract" /><ReconciliationPlaceholder v-else-if="activeModule === 'reconciliation'" /><AccountLayout v-else :view="accountView" /></main>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue';
import { accountsApi, type AccountUser } from './api/accounts';
import AccountLayout from './components/AccountLayout.vue';
import ContractLayout from './components/ContractLayout.vue';
import LoginPage from './components/LoginPage.vue';
import ReconciliationPlaceholder from './components/ReconciliationPlaceholder.vue';

const user = ref<AccountUser | null>(null); const checking = ref(true); const activeModule = ref<'contract' | 'reconciliation' | 'accounts'>('contract'); const contractView = ref<'new' | 'history'>('new'); const accountView = ref<'users' | 'roles' | 'permissions'>('users');
function can(permission: string): boolean { return Boolean(user.value?.is_superuser || user.value?.permissions.includes(permission)); }
function openContract(view: 'new' | 'history'): void { if (!can(view === 'new' ? 'nav_contract_new' : 'nav_contract_history')) return; activeModule.value = 'contract'; contractView.value = view; }
function openFirstContract(): void { openContract(can('nav_contract_new') ? 'new' : 'history'); }
function openAccount(view: 'users' | 'roles' | 'permissions'): void { const permission = { users: 'nav_accounts_users', roles: 'nav_accounts_roles', permissions: 'nav_accounts_permissions' }[view]; if (!can(permission)) return; activeModule.value = 'accounts'; accountView.value = view; }
function openFirstAccount(): void { if (can('nav_accounts_users')) openAccount('users'); else if (can('nav_accounts_roles')) openAccount('roles'); else openAccount('permissions'); }
function selectLanding(): void { if (can('nav_contract_new') || can('nav_contract_history')) openFirstContract(); else if (can('nav_reconciliation')) activeModule.value = 'reconciliation'; else openFirstAccount(); }
function handleLogin(currentUser: AccountUser): void { user.value = currentUser; selectLanding(); }
async function logout(): Promise<void> { await accountsApi.logout().catch(() => undefined); user.value = null; }
function expire(): void { user.value = null; }
onMounted(async () => { window.addEventListener('auth-expired', expire); try { user.value = (await accountsApi.me()).user; if (user.value) selectLanding(); } catch { user.value = null; } finally { checking.value = false; } });
onBeforeUnmount(() => window.removeEventListener('auth-expired', expire));
</script>
