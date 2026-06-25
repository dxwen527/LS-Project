<template>
  <section class="module-shell">
    <div class="module-header">
      <div>
        <p class="eyebrow">合同管理</p>
        <h1>{{ view === 'new' ? '新建合同' : '历史订单管理' }}</h1>
        <p>{{ view === 'new' ? '上传客户采购订单，生成供应商采购合同/订单。' : '管理已生成合同，编辑盖章并保存 Word。' }}</p>
      </div>
    </div>

    <NewContract
      v-if="view === 'new'"
      @contract-created="emit('view-change', 'history')"
    />
    <HistoryOrders v-else />
  </section>
</template>

<script setup lang="ts">
import HistoryOrders from './HistoryOrders.vue';
import NewContract from './NewContract.vue';

defineProps<{
  view: 'new' | 'history';
}>();

const emit = defineEmits<{
  'view-change': [view: 'new' | 'history'];
}>();

</script>
