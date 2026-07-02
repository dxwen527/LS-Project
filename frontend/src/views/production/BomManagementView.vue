<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="management-toolbar">
        <div class="toolbar-left">
          <el-button v-if="canSave" type="primary" :icon="Plus" @click="openCreate">新增BOM</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
        </div>
        <el-input v-model.trim="query" clearable placeholder="搜索父项编码、型号或备注" style="width: 320px" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

      <el-table :data="pageBoms" border stripe class="bom-table">
        <el-table-column label="父项" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">{{ itemLabel(row.parent_item) }}</template>
        </el-table-column>
        <el-table-column prop="product_model" label="产品型号" min-width="150" show-overflow-tooltip />
        <el-table-column prop="component_count" label="一级子件数" width="110" align="right" show-overflow-tooltip />
        <el-table-column label="层级状态" width="110" align="center" show-overflow-tooltip>
          <template #default="{ row }">
            <el-tag :type="bomStatus(row).type">{{ bomStatus(row).label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="updated_at" label="更新时间" width="170" show-overflow-tooltip />
        <el-table-column label="操作" width="260" align="center" fixed="right">
          <template #default="{ row }">
            <div class="operation-actions">
              <el-button text type="primary" :icon="View" @click="openDetail(row, 'view')">查看</el-button>
              <el-button v-if="canSave" text type="primary" :icon="Edit" @click="openDetail(row, 'edit')">编辑</el-button>
              <el-button v-if="canDelete" text type="danger" :icon="Delete" @click="removeBom(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-if="filteredBoms.length"
        style="margin-top: 14px; justify-content: flex-end"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="filteredBoms.length"
        v-model:current-page="page"
      />
    </el-card>

    <el-dialog v-model="dialogOpen" :close-on-click-modal="false" width="1180px" class="bom-dialog">
      <template #header>
        <div class="dialog-titlebar">
          <div>
            <h3>{{ dialogTitle }}</h3>
            <p class="muted">{{ dialogSubtitle }}</p>
          </div>
          <el-button v-if="form.id" :icon="Download" @click="downloadCurrent">下载Excel</el-button>
        </div>
      </template>

      <el-form label-position="top" class="bom-form">
        <el-row :gutter="14">
          <el-col :span="8">
            <el-form-item label="父项存货" required>
              <el-select v-model="form.parent_item_id" :disabled="readonly" filterable placeholder="请选择父项存货" style="width:100%" @change="resetSections">
                <el-option v-for="item in topParentOptions" :key="item.id" :label="itemLabel(item)" :value="item.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="产品型号" required><el-input v-model.trim="form.product_model" :disabled="readonly" /></el-form-item>
          </el-col>
          <el-col :span="4">
            <el-form-item label="展开数量">
              <el-input v-model.trim="expandQuantity" inputmode="decimal" @change="loadExpansion" />
            </el-form-item>
          </el-col>
          <el-col :span="4">
            <el-form-item label="备注"><el-input v-model.trim="form.remark" :disabled="readonly" /></el-form-item>
          </el-col>
        </el-row>
      </el-form>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="层级明细" name="detail">
          <div v-for="section in visibleSections" :key="section" class="section-block">
            <div class="section-heading">
              <div>
                <h4>{{ section }}层</h4>
                <span>{{ sectionParentText(section) }}</span>
              </div>
              <el-button v-if="!readonly" size="small" :icon="Plus" :disabled="!sectionParentId(section)" @click="addComponent(section)">新增子件</el-button>
            </div>
            <el-table :data="sectionDraft[section]" border stripe>
              <el-table-column label="子件存货" min-width="260" show-overflow-tooltip>
                <template #default="{ row }">
                  <el-select v-if="!readonly" v-model="row.component_item_id" filterable placeholder="请选择子件" style="width:100%">
                    <el-option v-for="item in componentOptions(section)" :key="item.id" :label="itemLabel(item)" :value="item.id" />
                  </el-select>
                  <span v-else>{{ itemLabel(inventoryById.get(row.component_item_id)) }}</span>
                </template>
              </el-table-column>
              <el-table-column label="单位用量" width="120" show-overflow-tooltip>
                <template #default="{ row }"><el-input v-if="!readonly" v-model.trim="row.quantity" inputmode="decimal" /><span v-else>{{ row.quantity }}</span></template>
              </el-table-column>
              <el-table-column label="损耗率%" width="120" show-overflow-tooltip>
                <template #default="{ row }"><el-input v-if="!readonly" v-model.trim="row.loss_rate" inputmode="decimal" /><span v-else>{{ row.loss_rate }}</span></template>
              </el-table-column>
              <el-table-column label="备注" min-width="160" show-overflow-tooltip>
                <template #default="{ row }"><el-input v-if="!readonly" v-model.trim="row.remark" /><span v-else>{{ optionalText(row.remark) }}</span></template>
              </el-table-column>
              <el-table-column v-if="!readonly" label="操作" width="90" align="center">
                <template #default="{ $index }"><el-button text type="danger" @click="sectionDraft[section].splice($index, 1)">删除</el-button></template>
              </el-table-column>
            </el-table>
          </div>
        </el-tab-pane>
        <el-tab-pane label="展开预览" name="expand">
          <div class="preview-toolbar">
            <el-button :loading="expanding" @click="loadExpansion">刷新预览</el-button>
          </div>
          <el-table :data="expandedRows" border stripe>
            <el-table-column prop="level" label="层级" width="80" align="right" show-overflow-tooltip />
            <el-table-column label="物料" min-width="240" show-overflow-tooltip>
              <template #default="{ row }"><span :style="{ paddingLeft: `${(row.level - 1) * 14}px` }">{{ itemLabel(row.item) }}</span></template>
            </el-table-column>
            <el-table-column prop="quantity" label="单位用量" width="120" align="right" show-overflow-tooltip />
            <el-table-column prop="loss_rate" label="损耗率%" width="120" align="right" show-overflow-tooltip />
            <el-table-column prop="gross_quantity" label="毛需求" width="130" align="right" show-overflow-tooltip />
            <el-table-column prop="remark" label="备注" min-width="160" show-overflow-tooltip />
          </el-table>
        </el-tab-pane>
      </el-tabs>

      <template #footer>
        <div class="dialog-footer">
          <el-button @click="dialogOpen = false">关闭</el-button>
          <el-button v-if="!readonly" type="primary" :loading="saving" @click="saveBom">保存BOM</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Delete, Download, Edit, Plus, Refresh, View } from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, onMounted, reactive, ref, watch } from 'vue';
import type { AccountUser } from '../../api/accounts';
import { productionApi, type BomExpansionRow, type BomItemSummary, type BomPayload, type BomRecord, type InventoryItem } from '../../api/production';
import { canAccess } from '../../composables/usePermissions';

const props = defineProps<{ user: AccountUser }>();

type DialogMode = 'create' | 'view' | 'edit';
type ComponentDraft = BomPayload['components'][number];
type SectionName = 'ZC' | 'LCM' | 'FOG' | 'COG' | 'POG';

const sectionOrder: SectionName[] = ['ZC', 'LCM', 'FOG', 'COG', 'POG'];
const allowedChildren: Record<SectionName, string[]> = {
  ZC: ['LCM', 'OCA', '盖板', '辅料'],
  LCM: ['FOG', 'BL'],
  FOG: ['COG', 'FPC', '硅胶'],
  COG: ['POG', 'IC'],
  POG: ['LCD', '上POL', '下POL']
};
const parentFromPrevious: Record<SectionName, string | null> = {
  ZC: null,
  LCM: 'LCM',
  FOG: 'FOG',
  COG: 'COG',
  POG: 'POG'
};

const boms = ref<BomRecord[]>([]);
const inventoryItems = ref<InventoryItem[]>([]);
const query = ref('');
const page = ref(1);
const pageSize = 15;
const error = ref('');
const dialogOpen = ref(false);
const dialogMode = ref<DialogMode>('view');
const activeTab = ref('detail');
const saving = ref(false);
const expanding = ref(false);
const expandedRows = ref<BomExpansionRow[]>([]);
const expandQuantity = ref('1');
const form = reactive({ id: 0, parent_item_id: 0, product_model: '', remark: '' });
const sectionDraft = reactive<Record<SectionName, ComponentDraft[]>>({ ZC: [], LCM: [], FOG: [], COG: [], POG: [] });

const canSave = computed(() => canAccess(props.user, 'action_bom_save'));
const canDelete = computed(() => canAccess(props.user, 'action_bom_delete'));
const readonly = computed(() => dialogMode.value === 'view' || !canSave.value);
const inventoryById = computed(() => new Map(inventoryItems.value.map((item) => [item.id, item])));
const topParentOptions = computed(() => inventoryItems.value.filter((item) => ['ZC', 'LCM'].includes(item.name)));
const rootParent = computed(() => inventoryById.value.get(form.parent_item_id));
const visibleSections = computed<SectionName[]>(() => {
  if (rootParent.value?.name === 'LCM') return ['LCM', 'FOG', 'COG', 'POG'];
  return sectionOrder;
});
const filteredBoms = computed(() => {
  const keyword = query.value.toLowerCase();
  if (!keyword) return boms.value;
  return boms.value.filter((bom) => `${itemLabel(bom.parent_item)} ${bom.product_model} ${bom.remark}`.toLowerCase().includes(keyword));
});
const pageBoms = computed(() => filteredBoms.value.slice((page.value - 1) * pageSize, page.value * pageSize));
const dialogTitle = computed(() => (dialogMode.value === 'create' ? '新增BOM' : dialogMode.value === 'edit' ? '编辑BOM' : '查看BOM'));
const dialogSubtitle = computed(() => {
  if (!form.id) return '在一个弹窗内完成产品BOM层级维护';
  return `${itemLabel(rootParent.value)} / ${form.product_model}`;
});

function optionalText(value: string): string {
  return value || '-';
}

watch(query, () => { page.value = 1; });

function itemLabel(item: BomItemSummary | InventoryItem | null | undefined): string {
  if (!item) return '-';
  const spec = item.specification ? ` / ${item.specification}` : '';
  return `${item.name} · ${item.code}${spec}`;
}

function bomStatus(bom: BomRecord): { label: string; type: 'success' | 'warning' } {
  const expected = bom.parent_item?.name === 'LCM' ? 4 : 5;
  return bom.sections.length >= expected ? { label: '完整', type: 'success' } : { label: '待补充', type: 'warning' };
}

function clearSectionDraft(): void {
  sectionOrder.forEach((section) => {
    sectionDraft[section] = [];
  });
}

function resetSections(): void {
  clearSectionDraft();
  expandedRows.value = [];
}

function sectionParentId(section: SectionName): number {
  if (section === rootParent.value?.name) return form.parent_item_id;
  const requiredName = parentFromPrevious[section];
  if (!requiredName) return 0;
  const previousSection = sectionOrder[sectionOrder.indexOf(section) - 1];
  const match = sectionDraft[previousSection]?.find((row) => inventoryById.value.get(row.component_item_id)?.name === requiredName);
  return match?.component_item_id || 0;
}

function sectionParentText(section: SectionName): string {
  const parentId = sectionParentId(section);
  if (parentId) return `父项：${itemLabel(inventoryById.value.get(parentId))}`;
  return '上一层未选择对应中间件，暂不能新增';
}

function componentOptions(section: SectionName): InventoryItem[] {
  const allowed = allowedChildren[section] || [];
  return inventoryItems.value.filter((item) => allowed.includes(item.name));
}

function addComponent(section: SectionName): void {
  const firstOption = componentOptions(section)[0];
  sectionDraft[section].push({
    parent_item_id: sectionParentId(section),
    section,
    component_item_id: firstOption?.id || 0,
    quantity: '1',
    loss_rate: '0',
    remark: ''
  });
}

function payloadFromDialog(): BomPayload {
  const components = visibleSections.value.flatMap((section) => {
    const parentItemId = sectionParentId(section);
    if (!parentItemId) return [];
    return sectionDraft[section]
      .filter((item) => item.component_item_id)
      .map((item) => ({
        parent_item_id: parentItemId,
        section,
        component_item_id: item.component_item_id,
        quantity: item.quantity,
        loss_rate: item.loss_rate,
        remark: item.remark
      }));
  });
  return { parent_item_id: form.parent_item_id, product_model: form.product_model, remark: form.remark, components };
}

async function load(): Promise<void> {
  try {
    error.value = '';
    const [bomResponse, inventoryResponse] = await Promise.all([productionApi.listBoms(), productionApi.listInventory()]);
    boms.value = bomResponse.items;
    inventoryItems.value = inventoryResponse.items;
    if ((page.value - 1) * pageSize >= boms.value.length) page.value = 1;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : 'BOM加载失败';
  }
}

function openCreate(): void {
  clearSectionDraft();
  Object.assign(form, { id: 0, parent_item_id: topParentOptions.value[0]?.id || 0, product_model: '', remark: '' });
  expandedRows.value = [];
  expandQuantity.value = '1';
  activeTab.value = 'detail';
  dialogMode.value = 'create';
  dialogOpen.value = true;
}

async function openDetail(row: BomRecord, mode: DialogMode): Promise<void> {
  try {
    error.value = '';
    const detail = (await productionApi.getBom(row.id)).bom;
    clearSectionDraft();
    Object.assign(form, {
      id: detail.id,
      parent_item_id: detail.parent_item_id,
      product_model: detail.product_model,
      remark: detail.remark
    });
    detail.components.forEach((component) => {
      const section = (component.section || component.parent_item?.name || detail.parent_item?.name || 'ZC') as SectionName;
      if (sectionDraft[section]) {
        sectionDraft[section].push({
          parent_item_id: component.parent_item_id,
          section,
          component_item_id: component.component_item_id,
          quantity: component.quantity,
          loss_rate: component.loss_rate,
          remark: component.remark
        });
      }
    });
    expandQuantity.value = '1';
    expandedRows.value = [];
    activeTab.value = 'detail';
    dialogMode.value = mode;
    dialogOpen.value = true;
    void loadExpansion();
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : 'BOM详情加载失败';
  }
}

async function saveBom(): Promise<void> {
  saving.value = true;
  try {
    const payload = payloadFromDialog();
    const response = form.id ? await productionApi.updateBom(form.id, payload) : await productionApi.createBom(payload);
    ElMessage.success('BOM已保存。');
    await load();
    await openDetail(response.bom, 'edit');
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : 'BOM保存失败';
  } finally {
    saving.value = false;
  }
}

async function removeBom(row: BomRecord): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除BOM“${itemLabel(row.parent_item)} / ${row.product_model}”？`, '删除确认', { type: 'warning' });
    await productionApi.deleteBom(row.id);
    ElMessage.success('BOM已删除。');
    await load();
  } catch (exception) {
    if (exception instanceof Error) error.value = exception.message;
  }
}

async function loadExpansion(): Promise<void> {
  if (!form.id) return;
  expanding.value = true;
  try {
    expandedRows.value = (await productionApi.expandBom(form.id, expandQuantity.value || '1')).items;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '展开预览失败';
  } finally {
    expanding.value = false;
  }
}

function downloadCurrent(): void {
  if (!form.id) return;
  triggerDownload(productionApi.downloadBomUrl(form.id, expandQuantity.value || '1'));
}

function triggerDownload(url: string): void {
  const link = document.createElement('a');
  link.href = url;
  link.download = '';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

onMounted(load);
</script>

<style scoped>
.bom-table {
  margin-top: 12px;
}

.operation-actions {
  align-items: center;
  display: flex;
  gap: 6px;
  justify-content: center;
  white-space: nowrap;
}

.operation-actions :deep(.el-button) {
  margin-left: 0;
}

.dialog-titlebar,
.section-heading,
.preview-toolbar {
  align-items: center;
  display: flex;
  gap: 12px;
  justify-content: space-between;
}

.dialog-titlebar h3,
.section-heading h4 {
  font-size: 16px;
  margin: 0 0 4px;
}

.bom-form {
  margin-bottom: 8px;
}

.section-block {
  border-top: 1px solid #e5e7eb;
  padding: 14px 0;
}

.section-block:first-child {
  border-top: 0;
  padding-top: 0;
}

.section-heading {
  margin-bottom: 10px;
}

.section-heading span {
  color: #6b7280;
  font-size: 13px;
}

.preview-toolbar {
  justify-content: flex-end;
  margin-bottom: 10px;
}
</style>
