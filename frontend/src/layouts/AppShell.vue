<template>
  <el-container class="app-shell">
    <el-aside class="app-aside" width="248px">
      <div class="side-brand">
        <span class="brand-mark" aria-hidden="true"><img :src="logoMark" alt="" /></span>
        <div>
          <strong>隆深业务管理系统</strong>
          <small>Business Console</small>
        </div>
      </div>
      <el-menu
        :default-active="activeKey"
        background-color="#10243d"
        text-color="rgba(255,255,255,.74)"
        active-text-color="#ffffff"
        unique-opened
        @select="handleSelect"
      >
        <el-sub-menu v-if="showContracts" index="contract">
          <template #title><el-icon><Document /></el-icon><span>合同管理</span></template>
          <el-menu-item v-if="can('nav_contract_new')" index="contract:new">新建加工单</el-menu-item>
          <el-menu-item v-if="can('nav_contract_history')" index="contract:history">历史加工单</el-menu-item>
        </el-sub-menu>
        <el-sub-menu v-if="showPurchase" index="purchase">
          <template #title><el-icon><DataAnalysis /></el-icon><span>采购管理</span></template>
          <el-menu-item v-if="can('nav_purchase_orders')" index="purchase:orders">物料采购</el-menu-item>
          <el-menu-item v-if="can('nav_reconciliation')" index="purchase:suppliers">供应商管理</el-menu-item>
        </el-sub-menu>
        <el-sub-menu v-if="showProduction" index="production">
          <template #title><el-icon><Box /></el-icon><span>生产管理</span></template>
          <el-menu-item v-if="can('nav_production_inventory')" index="production:inventory">存货明细</el-menu-item>
          <el-menu-item v-if="can('nav_production_bom')" index="production:bom">BOM管理</el-menu-item>
          <el-menu-item v-if="can('nav_production_samples')" index="production:samples">样品登记</el-menu-item>
          <el-menu-item v-if="can('nav_production_movements')" index="production:movements">出入库管理</el-menu-item>
          <el-menu-item v-if="can('nav_production_finished_goods')" index="production:finishedGoods">成品流转记录</el-menu-item>
          <el-menu-item v-if="can('nav_production_inventory_count')" index="production:counts">库存盘点</el-menu-item>
        </el-sub-menu>
        <el-sub-menu v-if="showAccounts" index="accounts">
          <template #title><el-icon><Setting /></el-icon><span>账号管理</span></template>
          <el-menu-item v-if="can('nav_accounts_users')" index="accounts:users">用户管理</el-menu-item>
          <el-menu-item v-if="can('nav_accounts_roles')" index="accounts:roles">角色管理</el-menu-item>
          <el-menu-item v-if="can('nav_accounts_permissions')" index="accounts:permissions">权限管理</el-menu-item>
        </el-sub-menu>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="app-header">
        <div>
          <strong>{{ title }}</strong>
          <div class="page-subtitle">{{ subtitle }}</div>
        </div>
        <el-dropdown>
          <el-button text>
            {{ user.name }}<el-icon class="el-icon--right"><ArrowDown /></el-icon>
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item disabled>{{ user.role_name }}</el-dropdown-item>
              <el-dropdown-item divided @click="$emit('logout')">退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>
      <el-main class="app-main">
        <slot />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { ArrowDown, Box, DataAnalysis, Document, Setting } from '@element-plus/icons-vue';
import type { AccountUser } from '../api/accounts';
import { canAccess } from '../composables/usePermissions';
import logoMark from '../assets/longshen-logo-mark.png';

const props = defineProps<{
  user: AccountUser;
  activeModule: 'contract' | 'purchase' | 'production' | 'accounts';
  contractView: 'new' | 'history';
  purchaseView: 'orders' | 'suppliers';
  productionView: 'inventory' | 'bom' | 'samples' | 'movements' | 'finishedGoods' | 'counts';
  accountView: 'users' | 'roles' | 'permissions';
}>();

const emit = defineEmits<{
  navigateContract: [view: 'new' | 'history'];
  navigatePurchase: [view: 'orders' | 'suppliers'];
  navigateProduction: [view: 'inventory' | 'bom' | 'samples' | 'movements' | 'finishedGoods' | 'counts'];
  navigateAccount: [view: 'users' | 'roles' | 'permissions'];
  logout: [];
}>();

const showContracts = computed(() => can('nav_contract_new') || can('nav_contract_history'));
const showPurchase = computed(() => can('nav_purchase_orders') || can('nav_reconciliation'));
const showProduction = computed(() => can('nav_production_inventory') || can('nav_production_bom') || can('nav_production_samples') || can('nav_production_movements') || can('nav_production_finished_goods') || can('nav_production_inventory_count'));
const showAccounts = computed(() => can('nav_accounts_users') || can('nav_accounts_roles') || can('nav_accounts_permissions'));
const activeKey = computed(() => {
  if (props.activeModule === 'contract') return `contract:${props.contractView}`;
  if (props.activeModule === 'purchase') return `purchase:${props.purchaseView}`;
  if (props.activeModule === 'production') return `production:${props.productionView}`;
  if (props.activeModule === 'accounts') return `accounts:${props.accountView}`;
  return 'accounts:users';
});

const title = computed(() => {
  if (props.activeModule === 'contract') return props.contractView === 'new' ? '新建加工单' : '历史加工单';
  if (props.activeModule === 'purchase') return props.purchaseView === 'orders' ? '物料采购' : '供应商管理';
  if (props.activeModule === 'production') return ({ inventory: '存货明细', bom: 'BOM管理', samples: '样品登记', movements: '出入库管理', finishedGoods: '成品流转记录', counts: '库存盘点' } as const)[props.productionView];
  return ({ users: '用户管理', roles: '角色管理', permissions: '权限管理' } as const)[props.accountView];
});

const subtitle = computed(() => {
  if (props.activeModule === 'contract') return props.contractView === 'new' ? '录入加工明细并生成供应商 Word。' : '编辑、盖章并覆盖保存已生成 Word。';
  if (props.activeModule === 'purchase') return props.purchaseView === 'orders' ? '生成、编辑并下载物料采购订单。' : '维护供应商公司、联系人、税号和账户信息。';
  if (props.activeModule === 'production') {
    return ({
      inventory: '维护物料存货资料和库存数量。',
      bom: '维护BOM明细和物料层级。',
      samples: '登记样品需求并追踪物料是否到齐。',
      movements: '记录出入库流水并同步更新存货数量。',
      finishedGoods: '记录成品出货、退货和售后补货台账。',
      counts: '查看实时库存并完成可追溯的库存盘点。'
    } as const)[props.productionView];
  }
  return '维护用户、角色和系统权限。';
});

function can(permission: string): boolean {
  return canAccess(props.user, permission);
}

function handleSelect(index: string): void {
  if (index === 'contract:new') emit('navigateContract', 'new');
  if (index === 'contract:history') emit('navigateContract', 'history');
  if (index === 'purchase:orders') emit('navigatePurchase', 'orders');
  if (index === 'purchase:suppliers') emit('navigatePurchase', 'suppliers');
  if (index === 'production:inventory') emit('navigateProduction', 'inventory');
  if (index === 'production:bom') emit('navigateProduction', 'bom');
  if (index === 'production:samples') emit('navigateProduction', 'samples');
  if (index === 'production:movements') emit('navigateProduction', 'movements');
  if (index === 'production:finishedGoods') emit('navigateProduction', 'finishedGoods');
  if (index === 'production:counts') emit('navigateProduction', 'counts');
  if (index === 'accounts:users') emit('navigateAccount', 'users');
  if (index === 'accounts:roles') emit('navigateAccount', 'roles');
  if (index === 'accounts:permissions') emit('navigateAccount', 'permissions');
}
</script>
