import { ref } from 'vue';
import type { LineItem, OrderDraft } from '../api/contracts';

const REQUIRED_DRAFT_FIELDS: Array<[keyof OrderDraft, string]> = [
  ['output_filename', 'Word 文档名称']
];
const REQUIRED_HEADER_FIELDS: Array<[keyof OrderDraft['header'], string]> = [
  ['order_number', '订单编号'],
  ['order_date', '下单日期'],
  ['customer_name', '客户'],
  ['product_size', '尺寸'],
  ['product_model', '型号'],
  ['order_type', '类型'],
  ['order_quantity', '订单数量'],
  ['delivery_date', '交期']
];
const REQUIRED_LINE_ITEM_FIELDS: Array<[keyof LineItem, string]> = [
  ['product_name', '物料名称'],
  ['description', '规格'],
  ['unit', '单位'],
  ['quantity', '数量'],
  ['unit_price', '单价'],
  ['delivery_date', '交期']
];

export function fromDateInput(value: string): string {
  return value ? value.replaceAll('-', '/') : '';
}

export function toDateInput(value: string): string {
  return value ? value.replaceAll('/', '-') : '';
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

export function formatDocMoney(value: string): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return value;
  return Number.isInteger(number) ? String(number) : number.toFixed(2);
}

export function createBlankItem(index: number): LineItem {
  return {
    index: String(index),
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

export function createBlankDraft(): OrderDraft {
  const todayInput = new Date().toLocaleDateString('sv-SE');
  const today = fromDateInput(todayInput);
  return {
    header: {
      contract_title: '委外加工订单',
      order_number: '',
      order_date: today,
      customer_name: '',
      product_size: '',
      product_model: '',
      order_type: '',
      order_quantity: '',
      delivery_date: '',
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
  };
}

export function recalculateDraft(draft: OrderDraft): void {
  let total = 0;
  draft.line_items.forEach((item, index) => {
    item.index = String(index + 1);
    const quantity = Number(item.quantity);
    const unitPrice = Number(item.unit_price);
    const amount = Number.isFinite(quantity) && Number.isFinite(unitPrice) && quantity > 0 && unitPrice >= 0 ? quantity * unitPrice : 0;
    item.amount = amount.toFixed(2);
    total += amount;
  });
  draft.total_amount = total.toFixed(2);
  draft.total_amount_upper = amountToChinese(total);
}

function hasText(value: unknown): boolean {
  return String(value ?? '').trim().length > 0;
}

export function validateOrderDraft(draft: OrderDraft): string | null {
  for (const [field, label] of REQUIRED_DRAFT_FIELDS) {
    if (!hasText(draft[field])) return `请填写${label}。`;
  }
  for (const [field, label] of REQUIRED_HEADER_FIELDS) {
    if (!hasText(draft.header[field])) return `请填写${label}。`;
  }
  if (!draft.line_items.length) return '请至少新增一条加工明细。';
  for (const [index, item] of draft.line_items.entries()) {
    for (const [field, label] of REQUIRED_LINE_ITEM_FIELDS) {
      if (!hasText(item[field])) return `第${index + 1}行请填写${label}。`;
    }
  }
  return null;
}

export function useOrderDraft() {
  const draft = ref<OrderDraft>(createBlankDraft());
  const orderDateInput = ref(toDateInput(draft.value.header.order_date));

  function addItem(): void {
    draft.value.line_items.push(createBlankItem(draft.value.line_items.length + 1));
  }

  function removeItem(index: number): void {
    draft.value.line_items.splice(index, 1);
    recalculateDraft(draft.value);
  }

  function syncDatesBeforeSubmit(): void {
    draft.value.header.order_date = fromDateInput(orderDateInput.value);
    draft.value.header.buyer_signature_date ||= draft.value.header.order_date;
  }

  return { draft, orderDateInput, addItem, removeItem, recalculate: () => recalculateDraft(draft.value), syncDatesBeforeSubmit };
}
