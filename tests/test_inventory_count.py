import sqlite3
import unittest
import os
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.features.production.count_models import InventoryCountDraft, InventoryCountEntry
from backend.app.features.production.count_storage import InventoryCountStore, MYSQL_COUNT_SCHEMA
from backend.app.features.production.count_workbook import (
    build_count_result_workbook,
    build_count_template,
    build_inventory_dashboard_workbook,
    parse_count_workbook,
)
from backend.app.features.production.models import InventoryItem, InventoryMovement
from backend.app.features.production.storage import InventoryStore
from backend.app.main import create_app


class InventoryCountModelTest(unittest.TestCase):
    def test_count_draft_accepts_approved_modes_and_filters(self):
        draft = InventoryCountDraft.from_dict(
            {
                "title": "7月盘点",
                "mode": "盲盘",
                "categories": ["LCD", "FPC"],
                "supplier_ids": [3, 5],
                "stock_status": "positive",
                "keyword": "043",
                "assignee_user_id": 8,
                "remark": "月度抽盘",
            }
        )

        draft.validate_required()

        self.assertEqual(draft.mode, "盲盘")
        self.assertEqual(draft.categories, ["LCD", "FPC"])
        self.assertEqual(draft.supplier_ids, [3, 5])
        self.assertEqual(draft.stock_status, "positive")
        self.assertEqual(draft.keyword, "043")

    def test_count_draft_rejects_unknown_mode(self):
        draft = InventoryCountDraft.from_dict({"title": "7月盘点", "mode": "未知", "assignee_user_id": 8})

        with self.assertRaisesRegex(ValueError, "盘点模式不在允许范围内"):
            draft.validate_required()

    def test_count_entry_rejects_negative_actual_and_requires_uncounted_reason(self):
        with self.assertRaisesRegex(ValueError, "实盘数量不能为负数"):
            InventoryCountEntry.from_dict({"item_id": 1, "actual_quantity": "-1"}).validate_required()

        with self.assertRaisesRegex(ValueError, "请填写未盘原因"):
            InventoryCountEntry.from_dict({"item_id": 1, "is_uncounted": True}).validate_required()


class InventoryCountSchemaTest(unittest.TestCase):
    def test_sqlite_test_schema_initializes_count_tables_and_unique_item_scope(self):
        with TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "inventory.sqlite3"
            InventoryCountStore(db_path)
            with sqlite3.connect(db_path) as conn:
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                indexes = {row[1] for row in conn.execute("PRAGMA index_list(inventory_count_items)")}

            self.assertTrue({"inventory_counts", "inventory_count_items", "inventory_count_events"} <= tables)
            self.assertIn("uq_inventory_count_items_count_item", indexes)

    def test_mysql_schema_is_explicit_innodb_with_required_indexes(self):
        ddl = "\n".join(MYSQL_COUNT_SCHEMA)

        self.assertEqual(len(MYSQL_COUNT_SCHEMA), 3)
        self.assertEqual(ddl.count("ENGINE=InnoDB"), 3)
        self.assertIn("uq_inventory_count_items_count_item", ddl)
        self.assertIn("idx_inventory_counts_status_created", ddl)
        self.assertIn("idx_inventory_count_events_count_id", ddl)


class InventoryCountStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "inventory.sqlite3"
        self.inventory = InventoryStore(self.db_path)
        self.counts = InventoryCountStore(
            self.db_path,
            supplier_names=lambda: {1: "供应商1", 2: "供应商2"},
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    def create_item(self, name: str, code: str, quantity: str, supplier_id: int = 1, unit: str = "PCS"):
        return self.inventory.create_item(
            InventoryItem(
                name=name,
                code=code,
                specification=f"{code}-SPEC",
                supplier_id=supplier_id,
                supplier_name=f"供应商{supplier_id}",
                unit=unit,
                quantity=quantity,
                remark="",
            )
        )

    def test_dashboard_filters_positive_stock_and_groups_totals_by_unit(self):
        lcd = self.create_item("LCD", "LCD-001", "12")
        self.create_item("FPC", "FPC-001", "0")
        self.create_item("OCA", "OCA-001", "2.5", supplier_id=2, unit="卷")

        dashboard = self.counts.inventory_dashboard(stock_status="positive", categories=["LCD"], supplier_ids=[1])

        self.assertEqual([row["id"] for row in dashboard["items"]], [lcd.id])
        self.assertEqual(dashboard["summary"]["positive_item_count"], 2)
        self.assertEqual(dashboard["summary"]["totals_by_unit"], {"PCS": "12", "卷": "2.5"})
        self.assertTrue(dashboard["items"][0]["last_movement_at"])
        self.assertEqual(dashboard["items"][0]["supplier_name"], "供应商1")

    def test_dashboard_keyword_matches_current_supplier_name(self):
        item = self.create_item("LCD", "LCD-SUPPLIER", "5", supplier_id=2)

        dashboard = self.counts.inventory_dashboard(keyword="供应商2", stock_status="all")

        self.assertEqual([row["id"] for row in dashboard["items"]], [item.id])
        self.assertEqual(self.counts.filter_options()["suppliers"], [
            {"id": 2, "company_name": "供应商2"},
        ])

    def test_start_count_freezes_filtered_scope_and_snapshot(self):
        lcd = self.create_item("LCD", "LCD-001", "12", supplier_id=1)
        self.create_item("LCD", "LCD-OTHER", "6", supplier_id=1)
        self.create_item("FPC", "FPC-001", "8", supplier_id=2)
        draft = InventoryCountDraft.from_dict(
            {
                "title": "LCD抽盘",
                "mode": "明盘",
                "categories": ["LCD"],
                "supplier_ids": [1],
                "keyword": "LCD-001",
                "assignee_user_id": 8,
            }
        )
        created = self.counts.create_count(draft, creator_user_id=7, creator_name="创建人", assignee_name="盘点人")

        started = self.counts.start_count(created.id, version=1, operator_user_id=7, operator_name="创建人")
        self.create_item("LCD", "LCD-LATE", "3", supplier_id=1)
        detail = self.counts.get_count(started.id)

        self.assertEqual(started.status, "盘点中")
        self.assertEqual(started.version, 2)
        self.assertEqual([row["item_id"] for row in detail.items], [lcd.id])
        self.assertEqual(detail.items[0]["snapshot_quantity"], "12")
        self.assertEqual([event["event_type"] for event in detail.events], ["创建盘点", "开始盘点"])

    def test_start_count_rejects_empty_scope(self):
        created = self.counts.create_count(
            InventoryCountDraft.from_dict({"title": "空盘点", "mode": "盲盘", "categories": ["LCD"], "assignee_user_id": 8}),
            creator_user_id=7,
            creator_name="创建人",
            assignee_name="盘点人",
        )

        with self.assertRaisesRegex(ValueError, "盘点范围内没有物料"):
            self.counts.start_count(created.id, version=1, operator_user_id=7, operator_name="创建人")


class InventoryCountLifecycleTest(InventoryCountStoreTest):
    def start_single_item_count(self, quantity: str = "10"):
        item = self.create_item("LCD", "LCD-COUNT-001", quantity)
        created = self.counts.create_count(
            InventoryCountDraft.from_dict({"title": "生命周期盘点", "mode": "明盘", "assignee_user_id": 8}),
            creator_user_id=7,
            creator_name="创建人",
            assignee_name="盘点人",
        )
        return item, self.counts.start_count(created.id, 1, 7, "创建人")

    def test_submit_uses_movement_boundaries_and_review_applies_fixed_difference(self):
        item, count = self.start_single_item_count()
        self.inventory.create_inventory_movement(
            InventoryMovement(movement_type="入库", item_id=item.id, quantity="2", business_date="2026-07-12")
        )
        counted = self.counts.save_entries(
            count.id,
            version=2,
            operator_user_id=8,
            operator_name="盘点人",
            entries=[InventoryCountEntry.from_dict({"item_id": item.id, "actual_quantity": "11", "count_note": "少1"})],
        )

        submitted = self.counts.submit_count(count.id, counted.version, operator_user_id=8, operator_name="盘点人")

        self.assertEqual(submitted.status, "待审核")
        self.assertEqual(submitted.items[0]["book_quantity_at_count"], "12")
        self.assertEqual(submitted.items[0]["difference_quantity"], "-1")
        self.inventory.create_inventory_movement(
            InventoryMovement(movement_type="入库", item_id=item.id, quantity="5", business_date="2026-07-12")
        )

        approved = self.counts.approve_count(count.id, submitted.version, reviewer_user_id=9, reviewer_name="审核人", note="确认差异")

        self.assertEqual(approved.status, "已完成")
        self.assertEqual(self.inventory.get_item(item.id).quantity, "16")
        movements = self.inventory.list_inventory_movements()
        count_movement = next(row for row in movements if row.business_type == "盘亏")
        self.assertEqual(count_movement.source_type, "inventory_count_item")
        self.assertEqual(count_movement.change_quantity, "-1")

    def test_submit_rejects_uncounted_items_and_version_conflicts(self):
        item, count = self.start_single_item_count()
        saved = self.counts.save_entries(
            count.id,
            2,
            8,
            "盘点人",
            [InventoryCountEntry.from_dict({"item_id": item.id, "is_uncounted": True, "uncounted_reason": "暂未找到"})],
        )

        with self.assertRaisesRegex(ValueError, "仍有未完成盘点的物料"):
            self.counts.submit_count(count.id, saved.version, 8, "盘点人")
        with self.assertRaisesRegex(ValueError, "盘点单已被其他用户更新"):
            self.counts.save_entries(
                count.id,
                2,
                8,
                "盘点人",
                [InventoryCountEntry.from_dict({"item_id": item.id, "actual_quantity": "10"})],
            )

    def test_reviewer_must_not_be_any_counter_and_return_requires_reason(self):
        item, count = self.start_single_item_count()
        saved = self.counts.save_entries(
            count.id,
            2,
            8,
            "盘点人",
            [InventoryCountEntry.from_dict({"item_id": item.id, "actual_quantity": "10"})],
        )
        submitted = self.counts.submit_count(count.id, saved.version, 8, "盘点人")

        with self.assertRaisesRegex(ValueError, "审核人不能是盘点录入人"):
            self.counts.approve_count(count.id, submitted.version, 8, "盘点人", "")
        with self.assertRaisesRegex(ValueError, "请填写退回原因"):
            self.counts.return_count(count.id, submitted.version, 9, "审核人", "")

        returned = self.counts.return_count(count.id, submitted.version, 9, "审核人", "数量需复核")
        self.assertEqual(returned.status, "已退回")
        self.assertEqual(returned.events[-1]["note"], "数量需复核")

    def test_duplicate_approval_is_idempotent(self):
        item, count = self.start_single_item_count()
        saved = self.counts.save_entries(
            count.id,
            2,
            8,
            "盘点人",
            [InventoryCountEntry.from_dict({"item_id": item.id, "actual_quantity": "11"})],
        )
        submitted = self.counts.submit_count(count.id, saved.version, 8, "盘点人")

        first = self.counts.approve_count(count.id, submitted.version, 9, "审核人", "确认")
        second = self.counts.approve_count(count.id, submitted.version, 9, "审核人", "确认")

        self.assertEqual((first.status, second.status), ("已完成", "已完成"))
        adjustments = [row for row in self.inventory.list_inventory_movements() if row.source_type == "inventory_count_item"]
        self.assertEqual(len(adjustments), 1)

    def test_unfinished_count_prevents_item_deletion(self):
        item, _ = self.start_single_item_count()

        with self.assertRaisesRegex(ValueError, "物料存在未完成盘点单，不能删除"):
            self.inventory.delete_item(item.id)

    def test_failed_review_rolls_back_status_stock_and_movements(self):
        item, count = self.start_single_item_count("1")
        saved = self.counts.save_entries(
            count.id,
            2,
            8,
            "盘点人",
            [InventoryCountEntry.from_dict({"item_id": item.id, "actual_quantity": "0"})],
        )
        submitted = self.counts.submit_count(count.id, saved.version, 8, "盘点人")
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE inventory_items SET quantity = '0' WHERE id = ?", (item.id,))

        with self.assertRaisesRegex(ValueError, "应用盘点差异后库存不能为负数"):
            self.counts.approve_count(count.id, submitted.version, 9, "审核人", "确认")

        self.assertEqual(self.counts.get_count(count.id).status, "待审核")
        self.assertEqual(self.inventory.get_item(item.id).quantity, "0")
        self.assertFalse(any(row.source_type == "inventory_count_item" for row in self.inventory.list_inventory_movements()))

    def test_count_adjustment_movement_cannot_be_deleted(self):
        item, count = self.start_single_item_count()
        saved = self.counts.save_entries(count.id, 2, 8, "盘点人", [InventoryCountEntry.from_dict({"item_id": item.id, "actual_quantity": "11"})])
        submitted = self.counts.submit_count(count.id, saved.version, 8, "盘点人")
        self.counts.approve_count(count.id, submitted.version, 9, "审核人", "确认")
        movement = next(row for row in self.inventory.list_inventory_movements() if row.source_type == "inventory_count_item")

        with self.assertRaisesRegex(ValueError, "系统生成的库存流水不能删除"):
            self.inventory.delete_inventory_movement(movement.id)


class InventoryCountWorkbookTest(InventoryCountStoreTest):
    def started_count(self, mode: str = "盲盘"):
        self.create_item("LCD", "LCD-XLSX-001", "12")
        self.create_item("FPC", "FPC-XLSX-001", "3")
        created = self.counts.create_count(
            InventoryCountDraft.from_dict({"title": "Excel盘点", "mode": mode, "assignee_user_id": 8}),
            7,
            "创建人",
            "盘点人",
        )
        return self.counts.start_count(created.id, 1, 7, "创建人")

    def test_blind_template_hides_book_quantity_and_parse_returns_all_entries(self):
        from openpyxl import load_workbook

        count = self.started_count("盲盘")
        workbook = load_workbook(BytesIO(build_count_template(count)))
        sheet = workbook["盘点明细"]
        headers = [cell.value for cell in sheet[4]]
        self.assertNotIn("账面数量", headers)
        actual_column = headers.index("实盘数量") + 1
        sheet.cell(5, actual_column, 11)
        sheet.cell(6, actual_column, 3)
        output = BytesIO()
        workbook.save(output)

        parsed = parse_count_workbook(output.getvalue(), count)

        self.assertEqual(parsed.errors, [])
        self.assertEqual([entry.actual_quantity for entry in parsed.entries], ["11", "3"])

    def test_visible_template_includes_book_quantity(self):
        from openpyxl import load_workbook

        count = self.started_count("明盘")
        workbook = load_workbook(BytesIO(build_count_template(count)))
        headers = [cell.value for cell in workbook["盘点明细"][4]]

        self.assertIn("账面数量", headers)

    def test_import_rejects_wrong_count_duplicate_and_missing_rows_as_one_batch(self):
        from openpyxl import load_workbook

        count = self.started_count("明盘")
        workbook = load_workbook(BytesIO(build_count_template(count)))
        sheet = workbook["盘点明细"]
        sheet["B2"] = "PD-WRONG"
        sheet.cell(6, 1, sheet.cell(5, 1).value)
        sheet.delete_rows(5, 1)
        output = BytesIO()
        workbook.save(output)

        parsed = parse_count_workbook(output.getvalue(), count)

        self.assertTrue(parsed.errors)
        self.assertTrue(any("盘点单号不匹配" in error for error in parsed.errors))
        self.assertEqual(parsed.entries, [])

    def test_dashboard_and_result_exports_are_valid_workbooks(self):
        from openpyxl import load_workbook

        count = self.started_count("明盘")
        dashboard = self.counts.inventory_dashboard(stock_status="positive")

        dashboard_book = load_workbook(BytesIO(build_inventory_dashboard_workbook(dashboard)))
        result_book = load_workbook(BytesIO(build_count_result_workbook(count)))

        self.assertEqual(dashboard_book.sheetnames, ["库存看板"])
        self.assertEqual(result_book.sheetnames, ["盘点结果", "操作记录"])

    def test_exports_escape_formula_like_text(self):
        from openpyxl import load_workbook

        dashboard = {
            "summary": {"positive_item_count": 1, "totals_by_unit": {"PCS": "1"}, "pending_count_count": 0},
            "items": [
                {
                    "name": "LCD",
                    "code": "=HYPERLINK(\"https://example.invalid\")",
                    "specification": "+SUM(1,1)",
                    "supplier_name": "@危险供应商",
                    "unit": "PCS",
                    "quantity": "1",
                    "last_movement_at": "2026-07-12",
                }
            ],
        }

        sheet = load_workbook(BytesIO(build_inventory_dashboard_workbook(dashboard)))["库存看板"]

        self.assertEqual(sheet["B5"].data_type, "s")
        self.assertTrue(sheet["B5"].value.startswith("'="))
        self.assertTrue(sheet["C5"].value.startswith("'+"))
        self.assertTrue(sheet["D5"].value.startswith("'@"))


class InventoryCountApiTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = TemporaryDirectory()
        self.env = patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "test-admin-password"})
        self.env.start()
        root = Path(self.tmpdir.name)
        self.client = TestClient(
            create_app(
                frontend_dist=root / "dist",
                accounts_db_path=root / "accounts.sqlite3",
                suppliers_db_path=root / "suppliers.sqlite3",
                inventory_db_path=root / "inventory.sqlite3",
            )
        )
        login = self.client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-password"})
        self.assertEqual(login.status_code, 200)
        self.admin = login.json()["user"]
        supplier = self.client.post(
            "/api/reconciliation/suppliers",
            json={
                "company_name": "盘点供应商",
                "contact_name": "张三",
                "phone": "13800000000",
                "address": "深圳",
                "tax_number": "",
                "account_number": "",
                "bank_branch": "",
            },
        ).json()["supplier"]
        self.item = self.client.post(
            "/api/production/inventory-items",
            json={
                "name": "LCD",
                "code": "LCD-API-001",
                "specification": "4.3寸",
                "supplier_id": supplier["id"],
                "unit": "PCS",
                "quantity": "10",
                "remark": "",
            },
        ).json()["item"]

    def tearDown(self):
        self.env.stop()
        self.tmpdir.cleanup()

    def test_catalog_assignees_dashboard_and_blind_count_routes(self):
        catalog = self.client.get("/api/accounts/permissions/catalog").json()["items"]
        codes = {item["codename"] for item in catalog}
        self.assertTrue(
            {
                "nav_production_inventory_count",
                "action_inventory_count_create",
                "action_inventory_count_entry",
                "action_inventory_count_submit",
                "action_inventory_count_review",
                "action_inventory_count_export",
            }
            <= codes
        )
        assignees = self.client.get("/api/production/inventory-count-assignees")
        self.assertEqual(assignees.status_code, 200)
        self.assertEqual(assignees.json()["items"][0]["username"], "admin")
        dashboard = self.client.get("/api/production/inventory-dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.json()["items"][0]["code"], "LCD-API-001")

        created = self.client.post(
            "/api/production/inventory-counts",
            json={"title": "API盲盘", "mode": "盲盘", "assignee_user_id": self.admin["id"]},
        )
        self.assertEqual(created.status_code, 200)
        count = created.json()["count"]
        started = self.client.post(
            f"/api/production/inventory-counts/{count['id']}/start",
            json={"version": count["version"]},
        )
        self.assertEqual(started.status_code, 200)
        detail = started.json()["count"]
        self.assertNotIn("snapshot_quantity", detail["items"][0])
        self.assertNotIn("difference_quantity", detail["items"][0])

    def test_count_entry_submit_export_and_void_actions(self):
        count = self.client.post(
            "/api/production/inventory-counts",
            json={"title": "API明盘", "mode": "明盘", "assignee_user_id": self.admin["id"]},
        ).json()["count"]
        count = self.client.post(
            f"/api/production/inventory-counts/{count['id']}/start", json={"version": count["version"]}
        ).json()["count"]
        template = self.client.get(f"/api/production/inventory-counts/{count['id']}/template")
        self.assertEqual(template.status_code, 200)
        self.assertTrue(template.content.startswith(b"PK"))
        count = self.client.put(
            f"/api/production/inventory-counts/{count['id']}/entries",
            json={"version": count["version"], "entries": [{"item_id": self.item["id"], "actual_quantity": "10"}]},
        ).json()["count"]
        submitted = self.client.post(
            f"/api/production/inventory-counts/{count['id']}/submit", json={"version": count["version"]}
        )
        self.assertEqual(submitted.status_code, 200)
        exported = self.client.get(f"/api/production/inventory-counts/{count['id']}/export")
        self.assertEqual(exported.status_code, 200)
        self.assertTrue(exported.content.startswith(b"PK"))

        another = self.client.post(
            "/api/production/inventory-counts",
            json={"title": "待作废", "mode": "明盘", "assignee_user_id": self.admin["id"]},
        ).json()["count"]
        voided = self.client.post(
            f"/api/production/inventory-counts/{another['id']}/void",
            json={"version": another["version"], "reason": "范围选错"},
        )
        self.assertEqual(voided.status_code, 200)
        self.assertEqual(voided.json()["count"]["status"], "已作废")

    def test_count_routes_require_count_permissions(self):
        role = self.client.post("/api/accounts/roles", json={"name": "无盘点权限", "is_active": True}).json()["role"]
        self.client.put(f"/api/accounts/roles/{role['id']}/permissions", json={"permissions": ["nav_contract_history"]})
        self.client.post(
            "/api/accounts/users",
            json={"username": "no_count", "password": "no-count-password", "name": "无权限", "role_id": role["id"]},
        )
        root = Path(self.tmpdir.name)
        restricted = TestClient(
            create_app(
                frontend_dist=root / "dist",
                accounts_db_path=root / "accounts.sqlite3",
                suppliers_db_path=root / "suppliers.sqlite3",
                inventory_db_path=root / "inventory.sqlite3",
            )
        )
        self.assertEqual(restricted.post("/api/auth/login", json={"username": "no_count", "password": "no-count-password"}).status_code, 200)

        self.assertEqual(restricted.get("/api/production/inventory-dashboard").status_code, 403)
        self.assertEqual(restricted.post("/api/production/inventory-counts", json={}).status_code, 403)

    def test_count_only_role_can_load_its_own_filter_options(self):
        role = self.client.post("/api/accounts/roles", json={"name": "盘点专员", "is_active": True}).json()["role"]
        self.client.put(
            f"/api/accounts/roles/{role['id']}/permissions",
            json={"permissions": ["nav_production_inventory_count", "action_inventory_count_create"]},
        )
        self.client.post(
            "/api/accounts/users",
            json={"username": "counter", "password": "counter-password", "name": "盘点专员", "role_id": role["id"]},
        )
        root = Path(self.tmpdir.name)
        counter = TestClient(
            create_app(
                frontend_dist=root / "dist",
                accounts_db_path=root / "accounts.sqlite3",
                suppliers_db_path=root / "suppliers.sqlite3",
                inventory_db_path=root / "inventory.sqlite3",
            )
        )
        self.assertEqual(counter.post("/api/auth/login", json={"username": "counter", "password": "counter-password"}).status_code, 200)

        options = counter.get("/api/production/inventory-count-options")

        self.assertEqual(options.status_code, 200)
        self.assertEqual(options.json()["categories"], ["LCD"])
        self.assertEqual(options.json()["suppliers"][0]["company_name"], "盘点供应商")


if __name__ == "__main__":
    unittest.main()
