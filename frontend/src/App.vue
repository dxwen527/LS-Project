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
    :purchase-view="purchaseView"
    :production-view="productionView"
    :account-view="accountView"
    @navigate-contract="openContract"
    @navigate-purchase="openPurchase"
    @navigate-production="openProduction"
    @navigate-account="openAccount"
    @logout="logout"
  >
    <ContractLayout v-if="activeModule === 'contract'" :view="contractView" @view-change="openContract" />
    <MaterialPurchaseView v-else-if="activeModule === 'purchase' && purchaseView === 'orders'" />
    <ReconciliationView v-else-if="activeModule === 'purchase' && purchaseView === 'suppliers'" />
    <ProductionLayout v-else-if="activeModule === 'production'" :view="productionView" :user="user" />
    <AccountLayout v-else :view="accountView" />
  </AppShell>
</template>

<script setup lang="ts">
import { Loading } from '@element-plus/icons-vue';
import { ref, watch } from 'vue';
import type { AccountUser } from './api/accounts';
import { useAuth } from './composables/useAuth';
import { canAccess, firstAccessibleAccountView, firstAccessibleContractView, firstAccessibleProductionView, firstAccessiblePurchaseView } from './composables/usePermissions';
import AppShell from './layouts/AppShell.vue';
import AccountLayout from './components/AccountLayout.vue';
import ContractLayout from './components/ContractLayout.vue';
import ProductionLayout from './components/ProductionLayout.vue';
import LoginView from './views/auth/LoginView.vue';
import MaterialPurchaseView from './views/purchase/MaterialPurchaseView.vue';
import ReconciliationView from './views/reconciliation/ReconciliationView.vue';

const { user, checking, setUser, logout } = useAuth();
const activeModule = ref<'contract' | 'purchase' | 'production' | 'accounts'>('contract');
const contractView = ref<'new' | 'history'>('new');
const purchaseView = ref<'orders' | 'suppliers'>('orders');
const productionView = ref<'inventory' | 'bom' | 'samples' | 'movements' | 'finishedGoods' | 'counts'>('inventory');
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

function openPurchase(view: 'orders' | 'suppliers'): void {
  const permission = { orders: 'nav_purchase_orders', suppliers: 'nav_reconciliation' }[view];
  if (!can(permission)) return;
  activeModule.value = 'purchase';
  purchaseView.value = view;
}

function openProduction(view: 'inventory' | 'bom' | 'samples' | 'movements' | 'finishedGoods' | 'counts'): void {
  const permission = { inventory: 'nav_production_inventory', bom: 'nav_production_bom', samples: 'nav_production_samples', movements: 'nav_production_movements', finishedGoods: 'nav_production_finished_goods', counts: 'nav_production_inventory_count' }[view];
  if (!can(permission)) return;
  activeModule.value = 'production';
  productionView.value = view;
}

function selectLanding(): void {
  if (can('nav_contract_new') || can('nav_contract_history')) openContract(firstAccessibleContractView(user.value));
  else if (can('nav_purchase_orders') || can('nav_reconciliation')) openPurchase(firstAccessiblePurchaseView(user.value));
  else if (can('nav_production_inventory') || can('nav_production_bom') || can('nav_production_samples') || can('nav_production_movements') || can('nav_production_finished_goods') || can('nav_production_inventory_count')) openProduction(firstAccessibleProductionView(user.value));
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
