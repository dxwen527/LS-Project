<template>
  <div class="workflow-steps">
    <article>
      <b>1. 填写订单信息</b>
      <p>填写订单编号和下单日期。</p>
    </article>
    <article>
      <b>2. 录入加工明细</b>
      <p>单价与数量自动计算金额和合计。</p>
    </article>
    <article>
      <b>3. 直接生成</b>
      <p>生成 Word 后自动保存到历史订单。</p>
    </article>
  </div>

  <section class="panel">
    <h2>新建加工订单</h2>
    <form @submit.prevent="submit">
      <div class="fields order-fields">
        <label>订单编号<input v-model.trim="draft.header.order_number" required /></label>
        <label>生成的 Word 文档名称<input v-model.trim="draft.output_filename" required /></label>
        <label>下单日期<input v-model="orderDateInput" type="date" required /></label>
      </div>

      <div class="fixed-parties">
        <span>供方：深圳市鑫品德电子科技有限公司（刘亿良 / 13590252271）</span>
        <span>需方：深圳市隆深显示科技有限公司（戴晓文 / 18928414874）</span>
      </div>

      <div class="actions left">
        <button type="button" @click="addItem">新增明细行</button>
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>序号</th>
              <th>物料名称</th>
              <th>规格</th>
              <th>单位</th>
              <th>数量</th>
              <th>单价/含税</th>
              <th>金额/元</th>
              <th>交期</th>
              <th>备注</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in draft.line_items" :key="index">
              <td>{{ index + 1 }}</td>
              <td><input v-model.trim="item.product_name" /></td>
              <td><input v-model.trim="item.description" /></td>
              <td><input v-model.trim="item.unit" /></td>
              <td><input v-model.trim="item.quantity" inputmode="decimal" @input="recalculate" /></td>
              <td><input v-model.trim="item.unit_price" inputmode="decimal" @input="recalculate" /></td>
              <td>{{ formatDocMoney(item.amount || '0.00') }}</td>
              <td><input :value="toDateInput(item.delivery_date)" type="date" @input="updateDeliveryDate(item, $event)" /></td>
              <td><input v-model.trim="item.remark" /></td>
              <td><button type="button" @click="removeItem(index)">删除</button></td>
            </tr>
            <tr class="attention-row">
              <td colspan="2">注意事项</td>
              <td colspan="8"><textarea v-model.trim="draft.remark" rows="2"></textarea></td>
            </tr>
            <tr>
              <td colspan="6">合计金额（大写）：{{ draft.total_amount_upper || '零元整' }}</td>
              <td>{{ formatDocMoney(draft.total_amount || '0.00') }}</td>
              <td colspan="3"></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="message" class="notice" :class="message.kind">{{ message.text }}</div>

      <div class="actions">
        <button class="primary" type="submit" :disabled="isGenerating">
          {{ isGenerating ? '正在生成 Word...' : '生成 Word' }}
        </button>
      </div>
    </form>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue';
import { generateContract, type LineItem, type OrderDraft } from '../api/contracts';

const emit = defineEmits<{
  'contract-created': [];
}>();

const todayInput = new Date().toLocaleDateString('sv-SE');
const today = fromDateInput(todayInput);
const orderDateInput = ref(todayInput);

const draft = ref<OrderDraft>({
  header: {
    contract_title: '委外加工订单',
    order_number: '',
    order_date: today,
    buyer_signature_date: today,
    supplier_signature_date: '',
    buyer_name: '深圳市隆深显示科技有限公司',
    buyer_contact: '戴晓文',
    buyer_tel: '18928414874',
    buyer_address: '深圳市宝安区沙井街道共和社区新和大道丽城工业园E栋南面楼房1栋501',
    supplier_name: '深圳市鑫品德电子科技有限公司',
    supplier_contact: '刘亿良',
    supplier_tel: '13590252271',
    supplier_address: '深圳市宝安区沙井街道共和社区新和大道丽城科技工业园N栋九楼',
    payment_terms: '',
    delivery_address: ''
  },
  line_items: [],
  remark: '',
  package_remark: '',
  total_amount: '0.00',
  output_filename: '',
  explanation_lines: [],
  source_pdf: '',
  generated_files: { docx: null },
  field_confidence: {},
  warnings: []
});

const isGenerating = ref(false);
const message = ref<{ text: string; kind: 'ok' | 'warn' } | null>(null);

function blankItem(): LineItem {
  return {
    index: String(draft.value.line_items.length + 1),
    product_name: '',
    description: '',
    unit: '',
    quantity: '',
    unit_price: '',
    amount: '0.00',
    delivery_date: '',
    remark: ''
  };
}

function integerToChinese(value: number): string {
  if (value === 0) return '零';
  const digits = '零壹贰叁肆伍陆柒捌玖';
  const units = ['', '拾', '佰', '仟'];
  const groupUnits = ['', '万', '亿', '兆'];
  const groups: number[] = [];
  let current = value;
  while (current > 0) {
    groups.push(current % 10000);
    current = Math.floor(current / 10000);
  }
  let result = '';
  let pendingZero = false;
  for (let groupIndex = groups.length - 1; groupIndex >= 0; groupIndex -= 1) {
    const group = groups[groupIndex];
    if (!group) {
      pendingZero = Boolean(result);
      continue;
    }
    if (result && (pendingZero || group < 1000)) result += '零';
    let groupText = '';
    let zero = false;
    for (let position = 3; position >= 0; position -= 1) {
      const digit = Math.floor(group / 10 ** position) % 10;
      if (digit) {
        if (zero) groupText += '零';
        groupText += digits[digit] + units[position];
        zero = false;
      } else if (groupText) {
        zero = true;
      }
    }
    result += groupText + groupUnits[groupIndex];
    pendingZero = false;
  }
  return result;
}

function amountToChinese(value: number): string {
  const cents = Math.round(value * 100);
  const integer = Math.floor(cents / 100);
  const fraction = cents % 100;
  const digits = '零壹贰叁肆伍陆柒捌玖';
  const jiao = Math.floor(fraction / 10);
  const fen = fraction % 10;
  return `${integerToChinese(integer)}元${jiao ? `${digits[jiao]}角` : ''}${fen ? `${digits[fen]}分` : ''}${fraction ? '' : '整'}`;
}

function formatDocMoney(value: string): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return value;
  return Number.isInteger(number) ? String(number) : number.toFixed(2);
}

function toDateInput(value: string): string {
  return value ? value.replaceAll('/', '-') : '';
}

function fromDateInput(value: string): string {
  return value ? value.replaceAll('-', '/') : '';
}

function updateDeliveryDate(item: LineItem, event: Event): void {
  item.delivery_date = fromDateInput((event.target as HTMLInputElement).value);
}

function recalculate(): void {
  let total = 0;
  for (const [index, item] of draft.value.line_items.entries()) {
    item.index = String(index + 1);
    const quantity = Number(item.quantity);
    const unitPrice = Number(item.unit_price);
    const amount = Number.isFinite(quantity) && Number.isFinite(unitPrice) && quantity > 0 && unitPrice >= 0 ? quantity * unitPrice : 0;
    item.amount = amount.toFixed(2);
    total += amount;
  }
  draft.value.total_amount = total.toFixed(2);
  draft.value.total_amount_upper = amountToChinese(total);
}

function addItem(): void {
  draft.value.line_items.push(blankItem());
}

function removeItem(index: number): void {
  draft.value.line_items.splice(index, 1);
  recalculate();
}

async function submit(): Promise<void> {
  if (!draft.value.header.order_number || !draft.value.output_filename || !draft.value.line_items.length) {
    message.value = { text: '请填写订单编号、Word 文档名称，并至少新增一条明细。', kind: 'warn' };
    return;
  }
  isGenerating.value = true;
  message.value = null;
  try {
    recalculate();
    draft.value.header.order_date = fromDateInput(orderDateInput.value);
    draft.value.header.buyer_signature_date ||= draft.value.header.order_date;
    await generateContract(draft.value);
    emit('contract-created');
  } catch (error) {
    message.value = { text: error instanceof Error ? error.message : '生成失败', kind: 'warn' };
  } finally {
    isGenerating.value = false;
  }
}
</script>
