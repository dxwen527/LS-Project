<template>
  <div class="page-shell">
    <el-tabs v-model="tab">
      <el-tab-pane label="新建采购单" name="editor">
        <PurchaseOrderEditor :editing-id="editingId" :editing-draft="editingDraft" @saved="handleSaved" @cleared="clearEditing" />
      </el-tab-pane>
      <el-tab-pane label="历史采购单" name="history">
        <PurchaseOrderHistory :refresh-key="refreshKey" @edit="editOrder" />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { purchaseOrdersApi, type PurchaseOrderDraft } from '../../api/purchaseOrders';
import PurchaseOrderEditor from '../../components/purchase/PurchaseOrderEditor.vue';
import PurchaseOrderHistory from '../../components/purchase/PurchaseOrderHistory.vue';

const tab = ref<'editor' | 'history'>('editor');
const editingId = ref<number | null>(null);
const editingDraft = ref<PurchaseOrderDraft | null>(null);
const refreshKey = ref(0);

async function editOrder(id: number): Promise<void> {
  const detail = await purchaseOrdersApi.detail(id);
  editingId.value = id;
  editingDraft.value = detail.draft;
  tab.value = 'editor';
}

function handleSaved(): void {
  refreshKey.value += 1;
}

function clearEditing(): void {
  editingId.value = null;
  editingDraft.value = null;
}
</script>
