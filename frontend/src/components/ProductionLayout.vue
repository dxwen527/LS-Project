<template>
  <InventoryItemsView v-if="view === 'inventory'" :user="user" />
  <BomManagementView v-else-if="view === 'bom'" :user="user" />
  <SampleRegistrationView v-else-if="view === 'samples'" :user="user" />
  <InventoryMovementsView v-else-if="view === 'movements'" :user="user" />
  <FinishedGoodsRecordsView v-else-if="view === 'finishedGoods'" :user="user" />
  <InventoryCountView v-else :user="user" />
</template>

<script setup lang="ts">
import type { AccountUser } from '../api/accounts';
import InventoryItemsView from '../views/production/InventoryItemsView.vue';
import BomManagementView from '../views/production/BomManagementView.vue';
import SampleRegistrationView from '../views/production/SampleRegistrationView.vue';
import InventoryMovementsView from '../views/production/InventoryMovementsView.vue';
import FinishedGoodsRecordsView from '../views/production/FinishedGoodsRecordsView.vue';
import InventoryCountView from '../views/production/InventoryCountView.vue';

defineProps<{ view: 'inventory' | 'bom' | 'samples' | 'movements' | 'finishedGoods' | 'counts'; user: AccountUser }>();
</script>
