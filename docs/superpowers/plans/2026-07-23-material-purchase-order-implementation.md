# Material Purchase Order Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a permission-controlled material purchase page that generates, stores, lists, edits, and downloads one-page purchase-order Word documents from the supplied template.

**Architecture:** Create a dedicated `purchase_orders` backend feature with its own models, storage, generator, and router. Persist only the supplier ID plus the editable draft; resolve current supplier data at request/generation time. Add one purchase-management frontend view with new/history tabs.

**Tech Stack:** Python 3, FastAPI, PyMySQL/SQLite, python-docx, Decimal, Vue 3, TypeScript, Element Plus, unittest, Vite, Docker Compose.

---

## File map

- Create `backend/app/features/purchase_orders/`: models, storage, generator, and router.
- Copy `隆深采购订单模版.docx` to `backend/app/assets/material_purchase_order_template.docx`; retain the root reference unchanged.
- Modify paths, app wiring, permissions, navigation, download authorization, and Docker packaging.
- Create purchase-order API types and Vue editor/history components.
- Create `tests/test_purchase_orders.py`; extend account and FastAPI tests.
- Preserve the user's deletion of `scripts/migrate_sqlite_to_mysql_ls_project.sql`; never stage or restore it.

### Task 1: Domain models and validation

**Files:**
- Create: `backend/app/features/purchase_orders/__init__.py`
- Create: `backend/app/features/purchase_orders/models.py`
- Create: `tests/test_purchase_orders.py`

- [ ] **Step 1: Write failing model tests**

```python
def test_recalculates_amounts_and_ignores_client_totals(self):
    draft = PurchaseOrderDraft.from_dict({
        "order_number": "LS20260723001", "supplier_id": 8,
        "buyer_signature": "戴晓文", "buyer_signature_date": "2026-07-23",
        "supplier_signature_date": "2026-07-23",
        "line_items": [{
            "product_name": "LC30008SHI", "description": "CDX30005A-BL",
            "unit": "PCS", "quantity": "3000", "unit_price": "1.5",
            "amount": "1", "delivery_date": "2026-08-01",
        }], "total_amount": "1",
    })
    draft.validate_and_recalculate()
    self.assertEqual(draft.line_items[0].amount, "4500.00")
    self.assertEqual(draft.total_amount, "4500.00")

def test_requires_one_to_three_positive_line_items(self):
    base = valid_purchase_payload()
    with self.assertRaisesRegex(ValueError, "至少填写一条"):
        PurchaseOrderDraft.from_dict({**base, "line_items": []}).validate_and_recalculate()
    with self.assertRaisesRegex(ValueError, "最多只能填写3条"):
        PurchaseOrderDraft.from_dict({**base, "line_items": base["line_items"] * 4}).validate_and_recalculate()
```

- [ ] **Step 2: Verify RED**

Run: `.venv/bin/python -m unittest tests.test_purchase_orders.PurchaseOrderModelTest`

Expected: FAIL because the feature package is missing.

- [ ] **Step 3: Implement models**

```python
BUYER_INFO = {
    "company_name": "深圳市隆深显示科技有限公司",
    "contact_name": "戴晓文",
    "phone": "18928414874",
    "address": "深圳市宝安区沙井街道共和社区新和大道丽城工业园E栋南面楼房1栋501",
}

@dataclass
class PurchaseOrderLine:
    product_name: str
    description: str
    unit: str
    quantity: str
    unit_price: str
    delivery_date: str
    amount: str = "0.00"

@dataclass
class PurchaseOrderDraft:
    order_number: str
    supplier_id: int
    buyer_signature: str
    buyer_signature_date: str
    supplier_signature_date: str
    remark: str
    attention: str
    line_items: list[PurchaseOrderLine]
    total_amount: str = "0.00"
```

`from_dict()` ignores submitted amounts, normalizes a positive supplier ID, trims text, and accepts ISO dates only. `validate_and_recalculate()` requires order number, supplier, buyer signature, both dates, and 1-3 complete lines; quantity/unit price must be positive `Decimal` values. Quantize amounts and total to `0.01`. Add `PurchaseOrderRecord` with IDs, timestamps, draft, total, and immutable `word_filename`.

- [ ] **Step 4: Verify GREEN**

Run: `.venv/bin/python -m unittest tests.test_purchase_orders.PurchaseOrderModelTest`

Expected: model tests pass.

- [ ] **Step 5: Commit**

```bash
git add backend/app/features/purchase_orders tests/test_purchase_orders.py
git commit -m "feat: add material purchase order models"
```

### Task 2: MySQL/SQLite storage and numbering

**Files:**
- Create: `backend/app/features/purchase_orders/storage.py`
- Modify: `tests/test_purchase_orders.py`

- [ ] **Step 1: Write failing storage tests**

```python
def test_suggests_daily_number_and_enforces_uniqueness(self):
    self.assertEqual(self.store.suggest_order_number("2026-07-23"), "LS20260723001")
    self.store.create_order(record_for("LS20260723001"))
    self.assertEqual(self.store.suggest_order_number("2026-07-23"), "LS20260723002")
    with self.assertRaises(DuplicatePurchaseOrderNumberError):
        self.store.create_order(record_for("LS20260723001"))

def test_persists_only_supplier_id_and_full_draft(self):
    saved = self.store.create_order(record_for("LS20260723001", supplier_id=9))
    loaded = self.store.get_order(saved.id)
    self.assertEqual(loaded.supplier_id, 9)
    self.assertEqual(loaded.draft.line_items[0].product_name, "LC30008SHI")
```

Also assert the MySQL DDL uses InnoDB, a unique order-number key, a supplier ID index, `draft_json LONGTEXT`, and no supplier-name column.

- [ ] **Step 2: Verify RED**

Run: `.venv/bin/python -m unittest tests.test_purchase_orders.PurchaseOrderStoreTest`

Expected: FAIL because storage is missing.

- [ ] **Step 3: Implement storage**

Create `purchase_orders` with `id`, timestamps, unique `order_number`, `supplier_id`, `total_amount`, `draft_json`, and `word_filename`. Implement `suggest_order_number()`, create/get/list/update. Suggestion finds the maximum `LSYYYYMMDD___` and increments its last three digits. Translate integrity errors into `DuplicatePurchaseOrderNumberError("采购订单编号已存在")`. Update keeps the original filename and replaces canonical draft JSON. Never store supplier display data.

- [ ] **Step 4: Verify GREEN**

Run: `.venv/bin/python -m unittest tests.test_purchase_orders.PurchaseOrderStoreTest`

Expected: storage tests pass.

- [ ] **Step 5: Commit**

```bash
git add backend/app/features/purchase_orders/storage.py tests/test_purchase_orders.py
git commit -m "feat: persist material purchase orders"
```

### Task 3: Version template and generate Word

**Files:**
- Create: `backend/app/assets/material_purchase_order_template.docx`
- Create: `backend/app/features/purchase_orders/generator.py`
- Modify: `backend/app/core/paths.py`
- Modify: `Dockerfile`
- Modify: `tests/test_purchase_orders.py`

- [ ] **Step 1: Copy and hash the template**

```bash
cp "隆深采购订单模版.docx" backend/app/assets/material_purchase_order_template.docx
shasum -a 256 "隆深采购订单模版.docx" backend/app/assets/material_purchase_order_template.docx
```

Expected: both hashes equal `cdcf9a68c6072c1c7e4dcc41fa7638023e08638420c004c5dd81c5d0631d64ae`.

- [ ] **Step 2: Write failing generator tests**

```python
def test_generator_fills_template_and_preserves_terms(self):
    generate_purchase_order_docx(valid_draft(), supplier_fixture(), TEMPLATE, self.output)
    doc = Document(self.output)
    body = "\n".join(paragraph.text for paragraph in doc.paragraphs)
    self.assertIn("订单編号:LS20260723001", body)
    self.assertIn("供货方:测试供应商", body)
    self.assertIn("签名:        戴晓文", body)
    self.assertIn("订单确认：供货方收到采购方采购订单后", body)
    self.assertEqual(doc.tables[0].cell(1, 1).text, "LC30008SHI")
    self.assertEqual(doc.tables[0].cell(1, 6).text, "4500.00")
    self.assertEqual(doc.tables[0].cell(2, 1).text, "")
    self.assertEqual(doc.tables[0].cell(4, 6).text, "4500.00")
```

Add exactly-three-lines and missing-template cases.

- [ ] **Step 3: Verify RED**

Run: `.venv/bin/python -m unittest tests.test_purchase_orders.PurchaseOrderGeneratorTest`

Expected: FAIL because generator is missing.

- [ ] **Step 4: Implement in-place filling**

Load the retained template with `Document(template_path)`. Replace buyer/supplier/number/signature/date paragraphs by label and document order. Fill rows 1-3, blank unused rows, place remark in row 4 merged area, total in row 4 column 6, and attention in row 5. Dates render as `YYYY/M/D`. Preserve all fixed terms, sections, rows, columns, styles, borders, and footer-like body paragraphs. Add `PURCHASE_TEMPLATE_DOCX` under `backend/app/assets`; Docker must copy the asset. Missing template raises `ValueError("物料采购订单模板不存在")`.

- [ ] **Step 5: Verify and render**

Run generator tests, then render one-line and three-line outputs with the bundled `render_docx.py`. Expected: each produces exactly one PNG page; inspect at 100% for Chinese text, table geometry, totals, terms, signatures, dates, and footer alignment.

- [ ] **Step 6: Commit**

```bash
git add backend/app/assets/material_purchase_order_template.docx backend/app/features/purchase_orders/generator.py backend/app/core/paths.py Dockerfile tests/test_purchase_orders.py
git commit -m "feat: generate material purchase order word"
```

### Task 4: Secured purchase-order APIs

**Files:**
- Create: `backend/app/features/purchase_orders/router.py`
- Modify: `backend/app/features/accounts/storage.py`
- Modify: `backend/app/main.py`
- Modify: `tests/test_accounts.py`
- Modify: `tests/test_fastapi_app.py`

- [ ] **Step 1: Write failing permission/API tests**

Assert `nav_purchase_orders` (menu, 采购管理) and `action_purchase_order_save` (action, 物料采购). Test defaults return `LS20260723001` and buyer phone `18928414874`; purchase-only users can load the purchase supplier endpoint without `nav_reconciliation`; preview does not save; generate saves; detail returns canonical draft; save-word keeps the same URL. Test invalid/deleted supplier, duplicate number, four lines, missing permission, and client-forged buyer data.

- [ ] **Step 2: Verify RED**

Run: `.venv/bin/python -m unittest tests.test_accounts tests.test_fastapi_app`

Expected: FAIL on missing permissions/routes.

- [ ] **Step 3: Implement routes**

```text
GET  /api/purchase-orders/defaults?business_date=YYYY-MM-DD
GET  /api/purchase-orders/suppliers
GET  /api/purchase-orders
GET  /api/purchase-orders/{id}
POST /api/purchase-orders/preview
POST /api/purchase-orders/generate
POST /api/purchase-orders/{id}/save-word
```

Guard reads with `nav_purchase_orders`; guard writes with menu plus `action_purchase_order_save`. Supplier summaries expose only ID/company/contact/phone/address. For writes, parse/recalculate, resolve current supplier, ignore display data, generate in `OUTPUT_DIR`, and persist canonical data. Preview is timestamped and unsaved. Generate uses `purchase-{safe order number}.docx`; update overwrites the immutable saved filename. Hydrate current supplier name dynamically. Extend `/downloads/` authorization with `nav_purchase_orders` without weakening path checks.

- [ ] **Step 4: Verify GREEN**

Run: `.venv/bin/python -m unittest tests.test_accounts tests.test_fastapi_app tests.test_purchase_orders`

Expected: tests pass.

- [ ] **Step 5: Commit**

```bash
git add backend/app/features/purchase_orders/router.py backend/app/features/accounts/storage.py backend/app/main.py tests/test_accounts.py tests/test_fastapi_app.py
git commit -m "feat: expose secured material purchase APIs"
```

### Task 5: Material-purchase frontend

**Files:**
- Create: `frontend/src/api/purchaseOrders.ts`
- Create: `frontend/src/components/purchase/PurchaseOrderEditor.vue`
- Create: `frontend/src/components/purchase/PurchaseOrderHistory.vue`
- Create: `frontend/src/views/purchase/MaterialPurchaseView.vue`
- Modify: `frontend/src/App.vue`
- Modify: `frontend/src/layouts/AppShell.vue`
- Modify: `frontend/src/composables/usePermissions.ts`

- [ ] **Step 1: Define API types/calls**

```typescript
export interface PurchaseOrderLine {
  product_name: string; description: string; unit: string;
  quantity: string; unit_price: string; amount: string; delivery_date: string;
}
export interface PurchaseOrderDraft {
  order_number: string; supplier_id: number; buyer_signature: string;
  buyer_signature_date: string; supplier_signature_date: string;
  remark: string; attention: string; line_items: PurchaseOrderLine[];
  total_amount: string;
}
```

Add typed calls for all Task 4 routes using cookies and existing error conventions.

- [ ] **Step 2: Build approved editor/history layout**

Parent view owns “新建采购单/历史采购单” tabs. Editor loads defaults/suppliers, shows fixed buyer data, binds supplier ID, shows supplier details, allows editable number/signature/dates, and supports 1-3 rows only. Calculate display amounts safely but use server totals after responses. Include remark, attention, fixed-terms notice, preview, save, and overwrite actions. History filters order number/supplier/product text, downloads Word, and loads canonical detail into the editor; saving refreshes history.

- [ ] **Step 3: Wire navigation/permissions**

Under “采购管理”, show independent `物料采购` and `供应商管理` items. The group appears if either permission exists. Purchase-only accounts land on material purchase and never require supplier-management permission.

- [ ] **Step 4: Verify frontend**

Run: `cd frontend && npm run build`

Expected: TypeScript and Vite build succeed; `frontend/dist` is regenerated.

- [ ] **Step 5: Commit**

```bash
git add frontend/src frontend/dist
git commit -m "feat: add material purchase page"
```

### Task 6: Regression, fidelity, and deployment verification

**Files:**
- Verify all feature-related files only.

- [ ] **Step 1: Run backend regression**

Run: `.venv/bin/python -m unittest tests.test_accounts tests.test_fastapi_app tests.test_server_static tests.test_storage tests.test_inventory_count tests.test_purchase_orders`

Expected: zero failures.

- [ ] **Step 2: Build frontend**

Run: `cd frontend && npm run build`

Expected: exit 0 and `frontend/dist` matches source.

- [ ] **Step 3: Validate deployment**

Run: `docker compose config --quiet`

Expected: exit 0.

- [ ] **Step 4: Render and inspect representative Word files**

Render fresh one-line and three-line outputs. Expected: each is exactly one page with intact Chinese text, values, table rows, totals, terms, signatures, dates, borders, and footer.

- [ ] **Step 5: Verify template and permissions**

```bash
shasum -a 256 "隆深采购订单模版.docx" backend/app/assets/material_purchase_order_template.docx
git diff --check
rg -n "nav_purchase_orders|action_purchase_order_save" backend frontend/src tests
```

Expected: both hashes equal `cdcf9a68c6072c1c7e4dcc41fa7638023e08638420c004c5dd81c5d0631d64ae`; permissions occur in catalog, routes, navigation, buttons, and tests.

- [ ] **Step 6: Preserve unrelated user state**

Run: `git status --short`

Expected: `scripts/migrate_sqlite_to_mysql_ls_project.sql` remains deleted exactly as before and is absent from feature commits.

