import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.features.production.count_models import InventoryCountDraft, InventoryCountEntry
from backend.app.features.production.count_storage import InventoryCountStore, MYSQL_COUNT_SCHEMA
from backend.app.features.production.models import InventoryItem
from backend.app.features.production.storage import InventoryStore


class InventoryCountModelTest(unittest.TestCase):
    def test_count_draft_accepts_approved_modes_and_filters(self):
        draft = InventoryCountDraft.from_dict(
            {
                "title": "7月盘点",
                "mode": "盲盘",
                "categories": ["LCD", "FPC"],
                "supplier_ids": [3, 5],
                "stock_status": "positive",
                "assignee_user_id": 8,
                "remark": "月度抽盘",
            }
        )

        draft.validate_required()

        self.assertEqual(draft.mode, "盲盘")
        self.assertEqual(draft.categories, ["LCD", "FPC"])
        self.assertEqual(draft.supplier_ids, [3, 5])
        self.assertEqual(draft.stock_status, "positive")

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
        self.counts = InventoryCountStore(self.db_path)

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

    def test_start_count_freezes_filtered_scope_and_snapshot(self):
        lcd = self.create_item("LCD", "LCD-001", "12", supplier_id=1)
        self.create_item("FPC", "FPC-001", "8", supplier_id=2)
        draft = InventoryCountDraft.from_dict(
            {
                "title": "LCD抽盘",
                "mode": "明盘",
                "categories": ["LCD"],
                "supplier_ids": [1],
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


if __name__ == "__main__":
    unittest.main()
