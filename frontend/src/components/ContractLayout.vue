<template>
  <NewContractView v-if="view === 'new'" @contract-created="emit('view-change', 'history')" />
  <HistoryOrdersView v-else />
</template>

<script setup lang="ts">
import HistoryOrdersView from '../views/contracts/HistoryOrdersView.vue';
import NewContractView from '../views/contracts/NewContractView.vue';

defineProps<{ view: 'new' | 'history' }>();
const emit = defineEmits<{ 'view-change': [view: 'new' | 'history'] }>();
</script>
