# Supplier ID Normalization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make inventory items and sample materials persist only supplier IDs while resolving current supplier names for API and UI display.

**Architecture:** Production storage owns only supplier IDs; the production router composes production records with the separate supplier store for validation, migration, and response hydration. MySQL startup performs an idempotent legacy-name migration, while fresh SQLite databases use the normalized schema for automated tests. Inventory-count records retain historical supplier-name snapshots, but those snapshots are populated from the current supplier store.

**Tech Stack:** Python 3, FastAPI, PyMySQL/SQLite, `unittest`, Vue 3, TypeScript, Element Plus, Vite, Docker Compose.

---

## File map

- Modify `backend/app/features/production/models.py`: replace sample supplier text with nullable `supplier_id` plus response-only `supplier_name`; keep inventory `supplier_name` response-only.
- Modify `backend/app/features/production/storage.py`: normalize schemas and CRUD SQL, and add the idempotent MySQL legacy migration entry point.
- Modify `backend/app/features/production/router.py`: validate sample supplier IDs, migrate MySQL names at startup, and hydrate current names in all inventory/sample responses.
- Modify `backend/app/features/production/count_router.py`: provide current supplier-name mappings to the count store.
- Modify `backend/app/features/production/count_storage.py`: remove inventory-table name dependency and build count snapshots/search results from the supplied mapping.
- Modify `backend/app/features/reconciliation/storage.py`: add one bulk ID/name lookup method so list responses avoid N+1 queries.
- Modify `frontend/src/api/production.ts`: expose `supplier_id` and display-only `supplier_name` on sample materials.
- Modify `frontend/src/views/production/SampleRegistrationView.vue`: bind supplier selects to IDs and search rendered names.
- Modify `tests/test_storage.py`, `tests/test_fastapi_app.py`, and `tests/test_inventory_count.py`: cover normalized persistence, dynamic rename display, migration, validation, and count behavior.

### Task 1: Normalize domain models and fresh database schemas

**Files:**
- Modify: `backend/app/features/production/models.py`
- Modify: `backend/app/features/production/storage.py`
- Test: `tests/test_storage.py`

- [ ] **Step 1: Write failing model and fresh-schema tests**

Add assertions equivalent to:

```python
def test_sample_material_uses_nullable_supplier_id(self):
    sample = SampleRecord.from_dict({
        "start_date": "2026-07-13", "customer": "客户", "model": "M1",
        "category": "LCM", "quantity": "1",
        "materials": [{
            "material_name": "LCD", "material_model": "LCD-1",
            "supplier_part_number": "P-1", "supplier_id": None,
            "supplier_name": "客户端伪造名称", "delivery_status": "跟进中",
        }],
    })
    self.assertIsNone(sample.materials[0].supplier_id)
    self.assertEqual(sample.materials[0].supplier_name, "")

def test_fresh_production_schema_persists_only_supplier_ids(self):
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "inventory.sqlite3"
        InventoryStore(path)
        with sqlite3.connect(path) as conn:
            inventory_columns = {row[1] for row in conn.execute("PRAGMA table_info(inventory_items)")}
            sample_columns = {row[1] for row in conn.execute("PRAGMA table_info(sample_materials)")}
        self.assertNotIn("supplier_name", inventory_columns)
        self.assertIn("supplier_id", sample_columns)
        self.assertNotIn("supplier", sample_columns)
```

- [ ] **Step 2: Run the focused tests and verify RED**

Run: `python3 -m unittest tests.test_storage.OrderStoreTest.test_sample_material_uses_nullable_supplier_id tests.test_storage.OrderStoreTest.test_fresh_production_schema_persists_only_supplier_ids`

Expected: FAIL because `SampleMaterial` still uses `supplier` and the schema still stores supplier names.

- [ ] **Step 3: Implement minimal normalized models and fresh schemas**

Use this model shape:

```python
@dataclass
class SampleMaterial:
    material_name: str
    material_model: str
    supplier_part_number: str
    supplier_id: int | None
    supplier_name: str
    delivery_status: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SampleMaterial":
        supplier_id = _int_value(data.get("supplier_id")) or None
        return cls(
            material_name=str(data.get("material_name", "")).strip(),
            material_model=str(data.get("material_model", "")).strip(),
            supplier_part_number=str(data.get("supplier_part_number", "")).strip(),
            supplier_id=supplier_id,
            supplier_name="",
            delivery_status=str(data.get("delivery_status", "跟进中") or "跟进中").strip(),
            id=data.get("id"),
            sample_id=data.get("sample_id"),
        )
```

Create fresh `inventory_items` without `supplier_name` and fresh `sample_materials` with `supplier_id BIGINT UNSIGNED NULL`/`INTEGER NULL`. Update inventory and sample CRUD SQL to select/insert/update IDs only; row conversion initially sets response-only names to `""`.

- [ ] **Step 4: Run the focused tests and verify GREEN**

Run: `python3 -m unittest tests.test_storage`

Expected: PASS after replacing existing sample fixtures' `supplier` fields with `supplier_id`.

- [ ] **Step 5: Commit the model/schema unit**

```bash
git add backend/app/features/production/models.py backend/app/features/production/storage.py tests/test_storage.py
git commit -m "refactor: store supplier ids in production records"
```

### Task 2: Add the MySQL legacy migration

**Files:**
- Modify: `backend/app/features/production/storage.py`
- Test: `tests/test_storage.py`

- [ ] **Step 1: Write failing migration tests with a fake MySQL connection**

Test the mapping rule independently of a live server:

```python
def test_legacy_supplier_mapping_requires_one_exact_match(self):
    mapping = InventoryStore.legacy_supplier_ids([
        {"id": 1, "company_name": "甲公司"},
        {"id": 2, "company_name": "重名公司"},
        {"id": 3, "company_name": "重名公司"},
    ])
    self.assertEqual(mapping["甲公司"], 1)
    self.assertIsNone(mapping["重名公司"])
    self.assertNotIn("未知公司", mapping)
```

Add a fake-connection test asserting that `migrate_mysql_supplier_ids()` adds `sample_materials.supplier_id`, updates exact unique names, leaves unmatched/duplicate names `NULL`, then drops `sample_materials.supplier` and `inventory_items.supplier_name`. Assert a second call produces no destructive duplicate DDL.

- [ ] **Step 2: Run the migration tests and verify RED**

Run: `python3 -m unittest tests.test_storage.OrderStoreTest.test_legacy_supplier_mapping_requires_one_exact_match tests.test_storage.OrderStoreTest.test_mysql_supplier_migration_is_idempotent`

Expected: FAIL because the migration API does not exist.

- [ ] **Step 3: Implement idempotent MySQL migration helpers**

Implement:

```python
@staticmethod
def legacy_supplier_ids(suppliers: list[dict[str, Any]]) -> dict[str, int | None]:
    grouped: dict[str, list[int]] = {}
    for supplier in suppliers:
        grouped.setdefault(str(supplier["company_name"]), []).append(int(supplier["id"]))
    return {name: ids[0] if len(ids) == 1 else None for name, ids in grouped.items()}

def migrate_mysql_supplier_ids(self, suppliers: list[dict[str, Any]]) -> None:
    if self.database.backend != "mysql":
        return
    # Inspect information_schema before every ALTER.
    # Add nullable sample supplier_id, clear it, update exact unique names,
    # then drop the two legacy name columns only after all updates succeed.
```

Run all DDL/DML in the existing connection context and commit only after successful completion. Do not run this migration for existing SQLite files.

- [ ] **Step 4: Run storage tests and verify GREEN**

Run: `python3 -m unittest tests.test_storage`

Expected: PASS.

- [ ] **Step 5: Commit the migration unit**

```bash
git add backend/app/features/production/storage.py tests/test_storage.py
git commit -m "feat: migrate mysql supplier references to ids"
```

### Task 3: Validate associations and hydrate API responses

**Files:**
- Modify: `backend/app/features/reconciliation/storage.py`
- Modify: `backend/app/features/production/router.py`
- Test: `tests/test_fastapi_app.py`

- [ ] **Step 1: Write failing end-to-end API tests**

Extend the inventory CRUD test and add sample coverage:

```python
# After creating an inventory item and sample with supplier_id:
client.patch(f"/api/reconciliation/suppliers/{supplier_id}", json={
    "company_name": "改名后的供应商", "contact_name": "张三",
    "phone": "13800000000", "address": "深圳", "tax_number": "",
    "account_number": "", "bank_branch": "",
})
self.assertEqual(client.get("/api/production/inventory-items").json()["items"][0]["supplier_name"], "改名后的供应商")
self.assertEqual(client.get("/api/production/samples").json()["items"][0]["materials"][0]["supplier_name"], "改名后的供应商")
```

Also inspect the SQLite test database directly to prove no name is stored, verify a null sample supplier is accepted, and verify sample `supplier_id=999` returns 422 “供应商不存在”.

- [ ] **Step 2: Run focused API tests and verify RED**

Run: `python3 -m unittest tests.test_fastapi_app.FastApiAppFactoryTest.test_inventory_management_crud_persists_supplier_id_and_resolves_current_name tests.test_fastapi_app.FastApiAppFactoryTest.test_sample_suppliers_store_ids_and_validate_associations`

Expected: FAIL because responses are not hydrated and sample IDs are not validated.

- [ ] **Step 3: Add bulk supplier lookup and router composition**

Add a bulk lookup that returns current names:

```python
def names_by_ids(self, supplier_ids: set[int]) -> dict[int, str]:
    ids = sorted({int(value) for value in supplier_ids if int(value) > 0})
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    with self._connect() as conn:
        rows = conn.execute(
            f"SELECT id, company_name FROM suppliers WHERE id IN ({placeholders})", ids
        ).fetchall()
    return {int(row["id"]): str(row["company_name"]) for row in rows}
```

At production-router creation, call the MySQL migration with `supplier_store.list_suppliers()`. Add helpers that gather IDs, call `names_by_ids()` once, set response-only `supplier_name`, and return dictionaries. For create/update samples, validate every non-null ID against the bulk lookup before calling the store. Ignore all client-supplied name fields.

- [ ] **Step 4: Run API tests and verify GREEN**

Run: `python3 -m unittest tests.test_fastapi_app`

Expected: PASS.

- [ ] **Step 5: Commit the API unit**

```bash
git add backend/app/features/reconciliation/storage.py backend/app/features/production/router.py tests/test_fastapi_app.py
git commit -m "feat: resolve production supplier names dynamically"
```

### Task 4: Preserve inventory-count behavior without inventory name columns

**Files:**
- Modify: `backend/app/features/production/count_router.py`
- Modify: `backend/app/features/production/count_storage.py`
- Modify: `backend/app/features/production/router.py`
- Test: `tests/test_inventory_count.py`

- [ ] **Step 1: Write failing count tests**

Create inventory items containing only `supplier_id`, supply `{1: "甲供应商"}`, and verify:

```python
dashboard = self.counts.inventory_dashboard(supplier_names={1: "甲供应商"})
self.assertEqual(dashboard["items"][0]["supplier_name"], "甲供应商")
self.assertEqual(dashboard["suppliers"], [{"id": 1, "company_name": "甲供应商"}])

created = self.counts.create_count(draft, creator_id=1, creator_name="管理员", supplier_names={1: "甲供应商"})
self.assertEqual(created.items[0].supplier_name, "甲供应商")
```

Add keyword coverage proving “甲供应商” matches its supplier ID even though no name exists in `inventory_items`.

- [ ] **Step 2: Run count tests and verify RED**

Run: `python3 -m unittest tests.test_inventory_count`

Expected: FAIL on SQL references to `inventory_items.supplier_name`.

- [ ] **Step 3: Refactor count queries to accept current supplier mappings**

Remove `supplier_name` from inventory SELECT/WHERE clauses. Extend dashboard, filter-option, count-creation, and workbook data paths with `supplier_names: dict[int, str]`; decorate each selected inventory row using:

```python
row["supplier_name"] = supplier_names.get(int(row["supplier_id"]), "")
```

For keyword search, precompute matching IDs from `supplier_names` and add them to the SQL `supplier_id IN (...)` branch alongside name/code/specification matches. Continue storing the resolved name in `inventory_count_items` as the historical snapshot.

Update `create_inventory_count_router()` to receive a `supplier_names` callback and pass its current mapping into every relevant store call. Wire it from `create_production_router()` using `SupplierStore.names_by_ids()` over the listed supplier IDs.

- [ ] **Step 4: Run count and API tests and verify GREEN**

Run: `python3 -m unittest tests.test_inventory_count tests.test_fastapi_app`

Expected: PASS.

- [ ] **Step 5: Commit the count integration**

```bash
git add backend/app/features/production/count_router.py backend/app/features/production/count_storage.py backend/app/features/production/router.py tests/test_inventory_count.py
git commit -m "refactor: resolve count supplier names from supplier records"
```

### Task 5: Change sample registration UI to ID-backed selection

**Files:**
- Modify: `frontend/src/api/production.ts`
- Modify: `frontend/src/views/production/SampleRegistrationView.vue`

- [ ] **Step 1: Establish the failing TypeScript contract**

Change `SampleMaterial` to the target interface before changing the component:

```typescript
export interface SampleMaterial {
  id?: number;
  sample_id?: number;
  material_name: string;
  material_model: string;
  supplier_part_number: string;
  supplier_id: number | null;
  supplier_name: string;
  delivery_status: SampleDeliveryStatus;
}
```

- [ ] **Step 2: Run the frontend build and verify RED**

Run: `cd frontend && npm run build`

Expected: FAIL where `SampleRegistrationView.vue` still reads/writes `supplier`.

- [ ] **Step 3: Implement the ID-backed select and display search**

Use this row default and select binding:

```typescript
function emptyMaterial(): SampleMaterial {
  return {
    material_name: materialNames.value[0] || 'LCD',
    material_model: '',
    supplier_part_number: '',
    supplier_id: null,
    supplier_name: '',
    delivery_status: '跟进中'
  };
}
```

```vue
<el-select v-model="row.supplier_id" clearable filterable placeholder="供应商" style="width:100%">
  <el-option
    v-for="supplier in suppliers"
    :key="supplier.id"
    :label="supplier.company_name"
    :value="supplier.id"
  />
</el-select>
```

Remove `allow-create`; change filtering text from `item.supplier` to `item.supplier_name`. In `payloadFromForm()`, send `supplier_id` and omit `supplier_name` so display data never becomes write data.

- [ ] **Step 4: Run the frontend build and verify GREEN**

Run: `cd frontend && npm run build`

Expected: Vite build completes successfully with no TypeScript errors.

- [ ] **Step 5: Commit the frontend unit**

```bash
git add frontend/src/api/production.ts frontend/src/views/production/SampleRegistrationView.vue frontend/dist
git commit -m "feat: select sample suppliers by id"
```

### Task 6: Full regression and deployment validation

**Files:**
- Verify only; fix only files already listed if a regression is found.

- [ ] **Step 1: Run the required backend suite**

Run: `python3 -m unittest tests.test_accounts tests.test_fastapi_app tests.test_server_static tests.test_storage`

Expected: all tests pass.

- [ ] **Step 2: Run the inventory-count regression suite**

Run: `python3 -m unittest tests.test_inventory_count`

Expected: all tests pass.

- [ ] **Step 3: Build the frontend from source**

Run: `cd frontend && npm run build`

Expected: Vite production build succeeds and `frontend/dist` matches source.

- [ ] **Step 4: Validate deployment configuration**

Run: `docker compose config`

Expected: exit code 0 with a resolved `purchase-order-app` service configuration.

- [ ] **Step 5: Inspect final diff and schema references**

Run: `git diff --check && rg -n "inventory_items.*supplier_name|sample_materials.*supplier($|[^_])|item\.supplier\b" backend frontend/src tests`

Expected: `git diff --check` succeeds; remaining matches are only deliberate MySQL legacy migration references or inventory-count historical snapshots.

- [ ] **Step 6: Commit final fixes if any**

```bash
git add backend frontend/src frontend/dist tests
git commit -m "test: verify supplier id normalization"
```
