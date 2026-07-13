# Inventory Dashboard and Count Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a deployable inventory dashboard and an auditable count workflow with live movements, web/Excel entry, separate review, and traceable gain/loss movements.

**Architecture:** Keep item master data and ordinary movements in the existing production module, while adding focused count models, storage, workbook, and router files. The count store uses the same inventory database and owns each count transaction so snapshot calculation, optimistic locking, stock updates, source-linked movements, and status changes remain atomic. The Vue production area gains one `counts` view composed of dashboard, count-list, and count-detail components.

**Tech Stack:** Python 3, FastAPI, MySQL/InnoDB production storage, SQLite test fixtures only, `decimal.Decimal`, openpyxl, Vue 3, TypeScript, Element Plus, unittest, Vite, Docker Compose.

---

## File map

- Create `backend/app/features/production/count_models.py`: count constants, payload parsing, validation, and response dataclasses.
- Create `backend/app/features/production/count_storage.py`: count schema, snapshot queries, state transitions, optimistic locking, period-movement calculation, and atomic review.
- Create `backend/app/features/production/count_workbook.py`: inventory export, count template export/import, and completed-count workbook.
- Create `backend/app/features/production/count_router.py`: dashboard and count HTTP endpoints with user-aware permission dependencies.
- Modify `backend/app/features/production/models.py`: movement business reason/source fields and item-update quantity rules.
- Modify `backend/app/features/production/storage.py`: versioned schema additions, initial-stock movement, immutable existing quantity, source-aware movement rows, and deletion guard.
- Modify `backend/app/features/production/router.py`: include the count router and preserve current production APIs.
- Modify `backend/app/features/accounts/storage.py`: count menu/action permission catalog.
- Modify `backend/app/main.py`: pass a narrowly scoped active-user lookup into the count router for assignee validation and labels.
- Create `tests/test_inventory_count.py`: focused storage, API, workbook, permission, and concurrency tests.
- Modify `tests/test_fastapi_app.py`, `tests/test_storage.py`, `tests/test_accounts.py`: adapt existing inventory/movement expectations and protect regressions.
- Create `frontend/src/api/inventoryCounts.ts`: typed count/dashboard API client.
- Create `frontend/src/views/production/InventoryCountView.vue`: two-tab page shell, initially with a dashboard mount and a loading-safe empty count-list panel.
- Create `frontend/src/views/production/InventoryDashboardTab.vue`: dashboard summary, filters, table, export, and create-count handoff.
- Create `frontend/src/views/production/InventoryCountListTab.vue`: count filters/list and state-aware actions.
- Create `frontend/src/views/production/InventoryCountDetailDialog.vue`: create, count entry, import/export, submit, return, review, and event timeline.
- Modify `frontend/src/views/production/InventoryItemsView.vue`: initial quantity on create and read-only quantity on edit.
- Modify `frontend/src/api/production.ts`: movement business/source fields and immutable quantity payload typing.
- Modify `frontend/src/components/ProductionLayout.vue`, `frontend/src/layouts/AppShell.vue`, `frontend/src/App.vue`, `frontend/src/composables/usePermissions.ts`: `counts` navigation, title, routing, landing, and permissions.
- Regenerate `frontend/dist/` through `npm run build`; do not hand-edit built assets.

### Task 1: Lock down inventory quantity provenance

**Files:**
- Modify: `backend/app/features/production/models.py`
- Modify: `backend/app/features/production/storage.py`
- Modify: `backend/app/features/production/router.py`
- Modify: `tests/test_storage.py`
- Modify: `tests/test_fastapi_app.py`

- [ ] **Step 1: Write failing tests for initial stock and immutable updates**

Add focused tests asserting that a created item with `quantity: "12"` produces one movement with `movement_type == "入库"`, `business_type == "期初入库"`, `before_quantity == "0"`, and `after_quantity == "12"`; then PATCH the item with `quantity: "99"` and assert quantity remains `12` or the API returns `422` with `存货数量不能直接修改，请使用出入库或盘点功能`.

```python
created = client.post("/api/production/inventory-items", json={**payload, "quantity": "12"})
self.assertEqual(created.json()["item"]["quantity"], "12")
movement = client.get("/api/production/inventory-movements").json()["items"][0]
self.assertEqual((movement["movement_type"], movement["business_type"]), ("入库", "期初入库"))
changed = client.patch(f"/api/production/inventory-items/{created.json()['item']['id']}", json={**payload, "quantity": "99"})
self.assertEqual(changed.status_code, 422)
```

- [ ] **Step 2: Run the focused tests and verify they fail**

Run: `./.venv/bin/python -m unittest tests.test_storage tests.test_fastapi_app.FastApiAppFactoryTest.test_inventory_management_crud_persists_supplier_name_and_unique_code`

Expected: FAIL because initial stock has no source movement and PATCH currently overwrites quantity.

- [ ] **Step 3: Add movement provenance fields and atomic initial stock**

Extend `InventoryMovement` with defaults that preserve existing callers:

```python
business_type: str = "普通收发"
source_type: str = ""
source_id: int | None = None
```

For SQLite use `PRAGMA table_info` plus `ALTER TABLE`; for MySQL query `information_schema.columns` or use the project’s existing column-check helper pattern before adding `business_type VARCHAR(32) NOT NULL DEFAULT '普通收发'`, `source_type VARCHAR(32) NOT NULL DEFAULT ''`, and nullable `source_id`. Create item and optional initial movement inside one connection/transaction. During update, load the current row and reject a submitted quantity unequal to the persisted quantity.

- [ ] **Step 4: Run focused inventory and movement tests**

Run: `./.venv/bin/python -m unittest tests.test_storage tests.test_fastapi_app.FastApiAppFactoryTest.test_inventory_management_crud_persists_supplier_name_and_unique_code`

Expected: PASS.

- [ ] **Step 5: Commit only Task 1 files**

```bash
git add backend/app/features/production/models.py backend/app/features/production/storage.py backend/app/features/production/router.py tests/test_storage.py tests/test_fastapi_app.py
git commit -m "feat: make inventory quantity changes traceable"
```

### Task 2: Add count domain models and database schema

**Files:**
- Create: `backend/app/features/production/count_models.py`
- Create: `backend/app/features/production/count_storage.py`
- Create: `tests/test_inventory_count.py`

- [ ] **Step 1: Write failing model and schema tests**

Cover accepted modes/statuses, non-negative actual quantities, required uncounted reasons, generated `PDYYYYMMDDNNNN` numbers, unique `(count_id, item_id)`, explicit MySQL/InnoDB DDL, and lightweight SQLite fixture initialization. Use a temporary SQLite file only for executable unit tests; production behavior is defined by MySQL.

```python
count = InventoryCountDraft.from_dict({"title": "7月盘点", "mode": "盲盘", "category_ids": ["LCD"], "supplier_ids": [3], "assignee_user_id": 8})
count.validate_required()
self.assertEqual(count.mode, "盲盘")
with self.assertRaisesRegex(ValueError, "实盘数量不能为负数"):
    InventoryCountEntry.from_dict({"item_id": 1, "actual_quantity": "-1"}).validate_required()
```

- [ ] **Step 2: Run tests and verify missing modules fail**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count`

Expected: ERROR importing `count_models` or `count_storage`.

- [ ] **Step 3: Implement count constants, dataclasses, and schema**

Define exact constants:

```python
COUNT_MODES = ("明盘", "盲盘")
COUNT_STATUSES = ("草稿", "盘点中", "待审核", "已退回", "已完成", "已作废")
EDITABLE_COUNT_STATUSES = ("盘点中", "已退回")
```

Create `inventory_counts`, `inventory_count_items`, and `inventory_count_events` with the fields from the approved design. Persist user IDs plus name snapshots for creator, assignee, recorder, reviewer, voider, and event operator so history remains readable if an account name changes. Store filter arrays as JSON text, timestamps as the project’s UTC ISO strings, decimals as normalized strings, and add indexes for status/date, count items, and events. Use `version INTEGER NOT NULL DEFAULT 1` for optimistic locking.

- [ ] **Step 4: Run model/schema tests**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count`

Expected: PASS for the initial model/schema cases.

- [ ] **Step 5: Commit Task 2**

```bash
git add backend/app/features/production/count_models.py backend/app/features/production/count_storage.py tests/test_inventory_count.py
git commit -m "feat: add inventory count domain schema"
```

### Task 3: Implement dashboard queries and count creation/snapshot

**Files:**
- Modify: `backend/app/features/production/count_storage.py`
- Modify: `tests/test_inventory_count.py`

- [ ] **Step 1: Write failing dashboard and creation tests**

Test default `positive` stock filter, `all` and `zero`, keyword/category/supplier combinations, unit-grouped totals, latest movement date, empty-range rejection, fixed count scope, and snapshot creation. Assert new items created after count start do not appear in count details.

```python
dashboard = store.inventory_dashboard(stock_status="positive", categories=["LCD"], supplier_ids=[supplier_id])
self.assertEqual([row["code"] for row in dashboard["items"]], ["LCD-001"])
self.assertEqual(dashboard["summary"]["totals_by_unit"], {"PCS": "12"})
started = store.start_count(count.id, version=1, operator_user_id=creator_id)
self.assertEqual(started.items[0].snapshot_quantity, "12")
```

- [ ] **Step 2: Run the focused tests and verify failure**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count.InventoryCountStoreTest.test_dashboard_filters_and_grouped_totals tests.test_inventory_count.InventoryCountStoreTest.test_start_count_freezes_scope_and_snapshot`

Expected: FAIL because dashboard and snapshot methods do not exist.

- [ ] **Step 3: Implement dashboard and create/start transactions**

Add `inventory_dashboard(...)`, `create_count(...)`, `list_counts(...)`, `get_count(...)`, and `start_count(count_id, version, operator_user_id)`. Use parameterized SQL for filters. `start_count` must select matching items, reject an empty result, insert all item snapshots, add a `开始盘点` event, increment version, and commit atomically.

- [ ] **Step 4: Run Task 3 tests**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count.InventoryCountStoreTest`

Expected: PASS for dashboard/create/start cases.

- [ ] **Step 5: Commit Task 3**

```bash
git add backend/app/features/production/count_storage.py tests/test_inventory_count.py
git commit -m "feat: create inventory dashboard and count snapshots"
```

### Task 4: Implement entry, period movements, submit, return, and atomic review

**Files:**
- Modify: `backend/app/features/production/count_storage.py`
- Modify: `backend/app/features/production/storage.py`
- Modify: `tests/test_inventory_count.py`

- [ ] **Step 1: Write failing lifecycle tests**

Cover web counted timestamps, bulk entry, uncounted submit rejection, optimistic-lock conflict, blind-count response masking, period entry/exit/adjustment, fixed difference at submit, post-submit movements, different-account review, return reason, multiple counters, idempotent review, gain/loss source links, and rollback on one invalid item.

```python
store.save_entries(count.id, version=2, operator_user_id=counter_id, entries=[{"item_id": item.id, "actual_quantity": "11"}])
inventory_store.create_inventory_movement(InventoryMovement(movement_type="入库", item_id=item.id, quantity="2", business_date="2026-07-12"))
submitted = store.submit_count(count.id, version=3, operator_user_id=counter_id)
self.assertEqual(submitted.items[0].book_quantity_at_count, "12")
self.assertEqual(submitted.items[0].difference_quantity, "-1")
inventory_store.create_inventory_movement(InventoryMovement(movement_type="入库", item_id=item.id, quantity="5", business_date="2026-07-12"))
reviewed = store.review_count(count.id, version=4, reviewer_user_id=reviewer_id, approved=True, note="确认")
self.assertEqual(inventory_store.get_item(item.id).quantity, "16")
```

- [ ] **Step 2: Run lifecycle tests and verify failure**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count.InventoryCountLifecycleTest`

Expected: FAIL on missing lifecycle methods.

- [ ] **Step 3: Implement lifecycle with one transaction per state change**

Use the count item’s `counted_at` boundary to sum `inventory_movements.change_quantity` after `snapshot_at` and through `counted_at`. On submit, persist `book_quantity_at_count` and `difference_quantity`. On approve, reject any reviewer present in the distinct `counted_by_user_id` set, apply each fixed difference to current quantity, create direction/business pairs `(入库, 盘盈)` or `(出库, 盘亏)`, and link `source_type="inventory_count_item"`, `source_id=count_item_id`. Add a unique index over count-source movement rows and return the existing completed result on an identical retry.

- [ ] **Step 4: Implement deletion protection**

Before deleting an inventory item, query unfinished count items joined to statuses `草稿`, `盘点中`, `已退回`, or `待审核`; raise `物料存在未完成盘点单，不能删除`. Add the corresponding regression test.

- [ ] **Step 5: Run lifecycle and storage regression tests**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count tests.test_storage`

Expected: PASS.

- [ ] **Step 6: Commit Task 4**

```bash
git add backend/app/features/production/count_storage.py backend/app/features/production/storage.py tests/test_inventory_count.py
git commit -m "feat: complete inventory count lifecycle"
```

### Task 5: Add Excel workbook import/export

**Files:**
- Create: `backend/app/features/production/count_workbook.py`
- Modify: `tests/test_inventory_count.py`

- [ ] **Step 1: Write failing workbook tests**

Assert dashboard export respects filters;明盘 template includes `账面数量`;盲盘 template omits it; template contains count number, count-item ID, item ID, editable actual/count-note columns; import rejects wrong count number, duplicate/unknown/missing/tampered rows, negative/invalid quantities; and a failed row writes nothing.

```python
book = load_workbook(BytesIO(build_count_template(count, reveal_book=False)))
self.assertNotIn("账面数量", [cell.value for cell in book["盘点明细"][3]])
bad = parse_count_workbook(wrong_count_bytes, expected_count_no=count.count_no, expected_items=count.items)
self.assertIn("第5行：盘点单号不匹配", bad.errors)
```

- [ ] **Step 2: Run workbook tests and verify import failure**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count.InventoryCountWorkbookTest`

Expected: ERROR importing `count_workbook`.

- [ ] **Step 3: Implement workbook builders and parser**

Use openpyxl only. Provide `build_inventory_dashboard_workbook`, `build_count_template`, `parse_count_workbook`, and `build_count_result_workbook`. Freeze headers, set readable widths, style identifier columns as locked/read-only, unlock actual quantity and note cells, add numeric validation where supported, and treat sheet protection as usability only. Parser returns a validated list plus row-specific errors and never writes to the database.

- [ ] **Step 4: Run workbook tests**

Run: `./.venv/bin/python -m unittest tests.test_inventory_count.InventoryCountWorkbookTest`

Expected: PASS.

- [ ] **Step 5: Commit Task 5**

```bash
git add backend/app/features/production/count_workbook.py tests/test_inventory_count.py
git commit -m "feat: add inventory count Excel workflows"
```

### Task 6: Expose count APIs and enforce permissions

**Files:**
- Create: `backend/app/features/production/count_router.py`
- Modify: `backend/app/features/production/router.py`
- Modify: `backend/app/features/accounts/storage.py`
- Modify: `backend/app/main.py`
- Modify: `tests/test_accounts.py`
- Modify: `tests/test_inventory_count.py`

- [ ] **Step 1: Write failing permission catalog and API tests**

Assert all six approved permissions exist with correct groups. Create read-only, creator, counter, submitter, and reviewer roles; assert every endpoint returns 403 without its action permission. Assert endpoint dependencies return the authenticated user ID and name used in events and recorder/reviewer separation. Assert the assignee endpoint returns active users only and creation rejects an unknown or inactive assignee.

```python
codes = {row["codename"] for row in client.get("/api/accounts/permissions/catalog").json()["items"]}
self.assertTrue({"nav_production_inventory_count", "action_inventory_count_create", "action_inventory_count_entry", "action_inventory_count_submit", "action_inventory_count_review", "action_inventory_count_export"} <= codes)
```

- [ ] **Step 2: Run permissions/API tests and verify failure**

Run: `./.venv/bin/python -m unittest tests.test_accounts tests.test_inventory_count.InventoryCountApiTest`

Expected: FAIL with missing catalog entries/routes.

- [ ] **Step 3: Implement the count router**

Expose these explicit routes:

```text
GET    /api/production/inventory-dashboard
GET    /api/production/inventory-dashboard/export
GET    /api/production/inventory-count-assignees
GET    /api/production/inventory-counts
POST   /api/production/inventory-counts
GET    /api/production/inventory-counts/{id}
POST   /api/production/inventory-counts/{id}/start
PUT    /api/production/inventory-counts/{id}/entries
POST   /api/production/inventory-counts/{id}/submit
POST   /api/production/inventory-counts/{id}/return
POST   /api/production/inventory-counts/{id}/approve
POST   /api/production/inventory-counts/{id}/void
GET    /api/production/inventory-counts/{id}/template
POST   /api/production/inventory-counts/{id}/import
GET    /api/production/inventory-counts/{id}/export
```

Use `UploadFile` for `.xlsx`, reject wrong suffix, oversized content, and excessive parsed rows. Map validation to 422, missing records to 404, version conflicts to 409, and permission failures to existing 403 behavior. Use `safe_filename`, quoted UTF-8 content disposition, and no absolute paths. Add `AccountStore.list_active_user_summaries()` returning only `id`, `username`, and `name`; pass that callback from `main.py` through `create_production_router` into the count router so assignees can be listed and validated without exposing account-management fields or granting `nav_accounts_users`.

- [ ] **Step 4: Run API, account, and static-route tests**

Run: `./.venv/bin/python -m unittest tests.test_accounts tests.test_inventory_count tests.test_server_static`

Expected: PASS and `/api`/downloads remain outside SPA fallback.

- [ ] **Step 5: Commit Task 6**

```bash
git add backend/app/features/production/count_router.py backend/app/features/production/router.py backend/app/features/accounts/storage.py backend/app/main.py tests/test_accounts.py tests/test_inventory_count.py
git commit -m "feat: expose secured inventory count APIs"
```

### Task 7: Add frontend API types and production navigation

**Files:**
- Create: `frontend/src/api/inventoryCounts.ts`
- Create: `frontend/src/views/production/InventoryCountView.vue`
- Modify: `frontend/src/api/production.ts`
- Modify: `frontend/src/components/ProductionLayout.vue`
- Modify: `frontend/src/layouts/AppShell.vue`
- Modify: `frontend/src/App.vue`
- Modify: `frontend/src/composables/usePermissions.ts`

- [ ] **Step 1: Add the typed API contract**

Define `InventoryDashboardResponse`, `InventoryCountSummary`, `InventoryCountDetail`, `InventoryCountItem`, `InventoryCountEvent`, `InventoryCountMode`, `InventoryCountStatus`, create/entry/version payloads, and methods matching every Task 6 route. Use a `FormData` upload method without manually setting the multipart content type.

```ts
export type InventoryCountMode = '明盘' | '盲盘';
export type InventoryCountStatus = '草稿' | '盘点中' | '待审核' | '已退回' | '已完成' | '已作废';
export const inventoryCountApi = {
  dashboard: (query: URLSearchParams) => request<InventoryDashboardResponse>(`/api/production/inventory-dashboard?${query}`),
  saveEntries: (id: number, payload: CountEntryPayload) => request<{ count: InventoryCountDetail }>(`/api/production/inventory-counts/${id}/entries`, json('PUT', payload)),
};
```

- [ ] **Step 2: Add the `counts` navigation union and permission landing**

Extend every production view union to `'inventory' | 'bom' | 'samples' | 'movements' | 'counts'`. Add menu label `库存盘点`, title/subtitle, `nav_production_inventory_count` visibility, navigation handler, and first-accessible fallback. Keep existing movements code and user changes intact.

- [ ] **Step 3: Add a buildable count page shell**

Create `InventoryCountView.vue` with Element Plus tabs named `dashboard` and `counts`. The dashboard tab emits a `createCount` event for Task 8 to implement; the count tab renders an `el-empty` message until Task 9 replaces it. Do not add mock business data.

- [ ] **Step 4: Run TypeScript production build**

Run: `cd frontend && npm run build`

Expected: PASS with the new menu opening the buildable count page shell.

- [ ] **Step 5: Commit API/navigation scaffolding**

```bash
git add frontend/src/api/inventoryCounts.ts frontend/src/views/production/InventoryCountView.vue frontend/src/api/production.ts frontend/src/components/ProductionLayout.vue frontend/src/layouts/AppShell.vue frontend/src/App.vue frontend/src/composables/usePermissions.ts
git commit -m "feat: wire inventory count navigation and API"
```

### Task 8: Build the inventory dashboard tab

**Files:**
- Modify: `frontend/src/views/production/InventoryCountView.vue`
- Create: `frontend/src/views/production/InventoryDashboardTab.vue`
- Modify: `frontend/src/components/ProductionLayout.vue`

- [ ] **Step 1: Create the two-tab shell and dashboard state**

`InventoryCountView.vue` owns active tab and passes a create-count range event from dashboard to the count list/detail flow. `InventoryDashboardTab.vue` defaults `stockStatus` to `positive`, debounces keyword loading, serializes multi-value category/supplier filters, resets pagination on filters, and renders totals grouped by unit.

```ts
const filters = reactive({ keyword: '', stockStatus: 'positive' as StockStatus, categories: [] as string[], supplierIds: [] as number[] });
const canCreate = computed(() => canAccess(props.user, 'action_inventory_count_create'));
const canExport = computed(() => canAccess(props.user, 'action_inventory_count_export'));
```

- [ ] **Step 2: Implement dashboard UI and errors**

Add summary cards, current-filter export, search, category/supplier/status filters, paginated table, last-movement date, loading/empty/error states, and `新建盘点单`. Export uses a normal same-origin URL only after permission gating; creation emits the exact active filter range.

- [ ] **Step 3: Run frontend build**

Run: `cd frontend && npm run build`

Expected: PASS with the counts menu opening a functional dashboard tab.

- [ ] **Step 4: Commit Task 8**

```bash
git add frontend/src/views/production/InventoryCountView.vue frontend/src/views/production/InventoryDashboardTab.vue frontend/src/components/ProductionLayout.vue frontend/dist
git commit -m "feat: add inventory dashboard UI"
```

### Task 9: Build count list, entry, Excel, and review UI

**Files:**
- Create: `frontend/src/views/production/InventoryCountListTab.vue`
- Create: `frontend/src/views/production/InventoryCountDetailDialog.vue`
- Modify: `frontend/src/views/production/InventoryCountView.vue`

- [ ] **Step 1: Implement list and create flow**

Add filters for number/status/date/creator, state tags, pagination, and permission/state-aware buttons. Create dialog includes title, mode, category and supplier scope, assignee, and remark; accept a dashboard-provided initial scope. Display count number and version after creation.

- [ ] **Step 2: Implement count entry behavior**

Render item filters for unentered/difference/gain/loss. For blind counts hide book/difference columns while status is `盘点中` or `已退回`; do not merely mask with CSS—omit values from the API response and conditionally omit columns. Support non-negative actual quantities, uncounted reason, bulk save with version, template download, `.xlsx` import, row-level error display, and submission blocking until all rows are counted.

- [ ] **Step 3: Implement return and approval behavior**

In `待审核`, show snapshot, period movement, book-at-count, actual, difference, recorder, and count time. Return requires a non-empty reason. Approval shows gain/loss movement counts and requires Element Plus confirmation. On 409 reload detail and show `盘点单已被其他用户更新，请核对后重试`.

- [ ] **Step 4: Add event timeline and terminal states**

Show creation/start/submission/return/re-submission/approval/void events with operator and note. Completed/void counts are read-only and allow result export only when authorized.

- [ ] **Step 5: Run frontend build**

Run: `cd frontend && npm run build`

Expected: PASS without Vue or TypeScript errors; `frontend/dist` hashes update.

- [ ] **Step 6: Commit Task 9**

```bash
git add frontend/src/views/production/InventoryCountView.vue frontend/src/views/production/InventoryCountListTab.vue frontend/src/views/production/InventoryCountDetailDialog.vue frontend/dist
git commit -m "feat: add inventory count workflow UI"
```

### Task 10: Make item quantity read-only in the frontend

**Files:**
- Modify: `frontend/src/views/production/InventoryItemsView.vue`
- Modify: `frontend/src/api/production.ts`

- [ ] **Step 1: Separate create and update payloads**

Define `InventoryItemCreatePayload` with `quantity`, and `InventoryItemUpdatePayload` without `quantity`. Update API calls accordingly so TypeScript prevents edit payloads from changing stock.

- [ ] **Step 2: Update the item dialog**

On create label the field `期初数量`; on edit render current quantity as disabled/read-only text with help `库存数量请通过出入库或盘点调整`. Ensure `payloadFromForm()` omits quantity for edits.

- [ ] **Step 3: Run frontend build**

Run: `cd frontend && npm run build`

Expected: PASS.

- [ ] **Step 4: Commit Task 10**

```bash
git add frontend/src/views/production/InventoryItemsView.vue frontend/src/api/production.ts frontend/dist
git commit -m "fix: prevent direct inventory quantity edits"
```

### Task 11: Full verification and deployment checks

**Files:**
- Modify only if tests expose a count-scope defect: files already listed above.

- [ ] **Step 1: Run the required backend suite plus new count tests**

Run:

```bash
./.venv/bin/python -m unittest tests.test_accounts tests.test_fastapi_app tests.test_server_static tests.test_storage tests.test_inventory_count
```

Expected: all tests pass with zero failures/errors.

- [ ] **Step 2: Run the frontend production build from a clean command**

Run: `cd frontend && npm run build`

Expected: Vite exits 0 and `frontend/dist/index.html` references existing hashed assets.

- [ ] **Step 3: Validate deployment configuration**

Run: `docker compose config`

Expected: exits 0 and retains the host `app_data` mount to `/app/app_data`.

- [ ] **Step 4: Review changed files and generated assets**

Run: `git status --short && git diff --check && git diff --stat HEAD~10..HEAD`

Expected: no whitespace errors, no `app_data/` changes, no `.superpowers/` files staged, and no unrelated user changes committed.

- [ ] **Step 5: Request code review**

Invoke `requesting-code-review`; resolve only findings within the approved inventory-count scope and rerun the relevant focused tests after each fix.

- [ ] **Step 6: Commit verification-only fixes if any**

If review produced fixes, stage only the exact files changed for those findings, inspect `git diff --cached`, and commit them as `test: complete inventory count verification`. If no fixes were needed, do not create an empty commit.
