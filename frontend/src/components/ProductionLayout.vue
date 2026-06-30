<template>
  <InventoryItemsView v-if="view === 'inventory'" :user="user" />
  <BomManagementView v-else :user="user" />
</template>

<script setup lang="ts">
import type { AccountUser } from '../api/accounts';
import InventoryItemsView from '../views/production/InventoryItemsView.vue';
import BomManagementView from '../views/production/BomManagementView.vue';

defineProps<{ view: 'inventory' | 'bom'; user: AccountUser }>();
</script>
