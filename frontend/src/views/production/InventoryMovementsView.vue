<template>
  <div class="page-shell">
    <el-card shadow="never">
      <div class="management-toolbar movement-toolbar">
        <div class="toolbar-left">
          <el-button v-if="canSave" type="primary" :icon="Plus" @click="openCreate">新增出入库</el-button>
          <el-button :icon="Refresh" @click="load">刷新</el-button>
          <el-select v-model="typeFilter" clearable placeholder="类型" style="width: 110px">
            <el-option v-for="type in movementTypes" :key="type" :label="type" :value="type" />
          </el-select>
          <el-date-picker v-model="dateFilter" clearable value-format="YYYY-MM-DD" type="date" placeholder="业务日期" style="width: 150px" />
        </div>
        <el-input v-model.trim="query" clearable placeholder="搜索流水号、存货、经办人或备注" style="width: 320px" />
      </div>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

      <el-table :data="pageItems" border stripe style="margin-top: 12px">
        <el-table-column prop="movement_no" label="流水号" min-width="130" show-overflow-tooltip />
        <el-table-column label="类型" width="82" align="center" show-overflow-tooltip>
          <template #default="{ row }">
            <el-tag :type="movementTagType(row.movement_type)">{{ row.movement_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="item_name" label="存货名称" width="96" show-overflow-tooltip />
        <el-table-column prop="item_code" label="存货编码" min-width="160" show-overflow-tooltip />
        <el-table-column prop="item_specification" label="规格" min-width="150" show-overflow-tooltip />
        <el-table-column prop="item_unit" label="单位" width="70" show-overflow-tooltip />
        <el-table-column prop="quantity" label="录入数量" width="96" align="right" show-overflow-tooltip />
        <el-table-column prop="change_quantity" label="变动数量" width="96" align="right" show-overflow-tooltip />
        <el-table-column prop="before_quantity" label="变动前" width="90" align="right" show-overflow-tooltip />
        <el-table-column prop="after_quantity" label="变动后" width="90" align="right" show-overflow-tooltip />
        <el-table-column prop="business_date" label="业务日期" width="112" show-overflow-tooltip />
        <el-table-column prop="operator" label="经办人" width="100" show-overflow-tooltip />
        <el-table-column prop="remark" label="备注" min-width="140" show-overflow-tooltip />
        <el-table-column v-if="canDelete" label="操作" width="90" align="center" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-if="filtered.length"
        style="margin-top: 14px; justify-content: flex-end"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="filtered.length"
        v-model:current-page="page"
      />
    </el-card>

    <el-dialog v-model="editing" title="新增出入库" width="760px" :close-on-click-modal="false">
      <el-form label-position="top">
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="出入库类型" required>
              <el-select v-model="form.movement_type" style="width:100%">
                <el-option v-for="type in movementTypes" :key="type" :label="type" :value="type" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="16">
            <el-form-item label="存货" required>
              <el-select v-model="form.item_id" filterable placeholder="请选择存货" style="width:100%">
                <el-option v-for="item in inventoryItems" :key="item.id" :label="itemLabel(item)" :value="item.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item :label="form.movement_type === '调整' ? '调整后数量' : '数量'" required>
              <el-input v-model.trim="form.quantity" inputmode="decimal" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="业务日期" required>
              <el-date-picker v-model="form.business_date" value-format="YYYY-MM-DD" type="date" style="width:100%" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="经办人">
              <el-input v-model.trim="form.operator" />
            </el-form-item>
          </el-col>
        </el-row>

        <div class="stock-preview">
          <span>当前库存：{{ currentQuantity }}</span>
          <span>预计变动后：{{ previewAfterQuantity }}</span>
        </div>
        <el-form-item label="备注">
          <el-input v-model.trim="form.remark" type="textarea" :rows="3" />
        </el-form-item>
      </el-form>

      <template #footer>
        <div class="dialog-footer">
          <el-button @click="editing = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="save">保存</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus, Refresh } from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { computed, onMounted, reactive, ref, watch } from 'vue';
import type { AccountUser } from '../../api/accounts';
import { productionApi, type InventoryItem, type InventoryMovement, type InventoryMovementPayload, type InventoryMovementType } from '../../api/production';
import { canAccess } from '../../composables/usePermissions';

const props = defineProps<{ user: AccountUser }>();

const movements = ref<InventoryMovement[]>([]);
const inventoryItems = ref<InventoryItem[]>([]);
const movementTypes = ref<InventoryMovementType[]>(['入库', '出库', '调整']);
const query = ref('');
const typeFilter = ref<InventoryMovementType | ''>('');
const dateFilter = ref('');
const page = ref(1);
const pageSize = 15;
const error = ref('');
const editing = ref(false);
const saving = ref(false);
const form = reactive<InventoryMovementPayload>({
  movement_type: '入库',
  item_id: 0,
  quantity: '',
  business_date: today(),
  operator: '',
  remark: ''
});

const canSave = computed(() => canAccess(props.user, 'action_inventory_movement_save'));
const canDelete = computed(() => canAccess(props.user, 'action_inventory_movement_delete'));
const inventoryById = computed(() => new Map(inventoryItems.value.map((item) => [item.id, item])));
const selectedItem = computed(() => inventoryById.value.get(form.item_id));
const currentQuantity = computed(() => selectedItem.value?.quantity || '0');
const previewAfterQuantity = computed(() => {
  const current = Number(currentQuantity.value);
  const quantity = Number(form.quantity || '0');
  if (!Number.isFinite(current) || !Number.isFinite(quantity)) return '-';
  if (form.movement_type === '入库') return formatNumber(current + quantity);
  if (form.movement_type === '出库') return formatNumber(current - quantity);
  return formatNumber(quantity);
});
const filtered = computed(() => {
  const keyword = query.value.toLowerCase();
  return movements.value.filter((movement) => {
    if (typeFilter.value && movement.movement_type !== typeFilter.value) return false;
    if (dateFilter.value && movement.business_date !== dateFilter.value) return false;
    if (!keyword) return true;
    return `${movement.movement_no} ${movement.item_name} ${movement.item_code} ${movement.item_specification} ${movement.operator} ${movement.remark}`.toLowerCase().includes(keyword);
  });
});
const pageItems = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize));

watch([query, typeFilter, dateFilter], () => { page.value = 1; });

function today(): string {
  const now = new Date();
  const month = `${now.getMonth() + 1}`.padStart(2, '0');
  const day = `${now.getDate()}`.padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function formatNumber(value: number): string {
  return Number.isFinite(value) ? `${Number(value.toFixed(4))}` : '-';
}

function itemLabel(item: InventoryItem): string {
  const spec = item.specification ? ` / ${item.specification}` : '';
  return `${item.name} · ${item.code}${spec} · 当前${item.quantity}${item.unit}`;
}

function movementTagType(type: InventoryMovementType): 'success' | 'warning' | 'primary' {
  if (type === '入库') return 'success';
  if (type === '出库') return 'warning';
  return 'primary';
}

function resetForm(): void {
  Object.assign(form, {
    movement_type: '入库',
    item_id: inventoryItems.value[0]?.id || 0,
    quantity: '',
    business_date: today(),
    operator: props.user.name || '',
    remark: ''
  });
}

async function load(): Promise<void> {
  try {
    error.value = '';
    const [typeResponse, itemResponse, movementResponse] = await Promise.all([
      productionApi.movementTypes(),
      productionApi.movementItems(),
      productionApi.listMovements()
    ]);
    movementTypes.value = typeResponse.items;
    inventoryItems.value = itemResponse.items;
    movements.value = movementResponse.items;
    if ((page.value - 1) * pageSize >= movements.value.length) page.value = 1;
  } catch (exception) {
    error.value = exception instanceof Error ? exception.message : '出入库流水加载失败';
  }
}

function openCreate(): void {
  resetForm();
  editing.value = true;
}

async function save(): Promise<void> {
  saving.value = true;
  try {
    error.value = '';
    await productionApi.createMovement({ ...form });
    editing.value = false;
    ElMessage.success('出入库流水已保存。');
    await load();
  } catch (exception) {
    await ElMessageBox.alert(exception instanceof Error ? exception.message : '出入库保存失败', '保存失败', { type: 'error' });
  } finally {
    saving.value = false;
  }
}

async function remove(movement: InventoryMovement): Promise<void> {
  try {
    await ElMessageBox.confirm(`确认删除最新流水“${movement.movement_no}”并恢复库存？`, '删除确认', { type: 'warning' });
    await productionApi.deleteMovement(movement.id);
    ElMessage.success('出入库流水已删除，库存已恢复。');
    await load();
  } catch (exception) {
    if (exception instanceof Error) error.value = exception.message;
  }
}

onMounted(load);
</script>

<style scoped>
.movement-toolbar {
  align-items: flex-start;
}

.stock-preview {
  display: flex;
  gap: 18px;
  margin: 2px 0 14px;
  color: #1f2937;
  font-weight: 650;
}
</style>
