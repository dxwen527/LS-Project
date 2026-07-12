import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.features.production.count_models import InventoryCountDraft, InventoryCountEntry
from backend.app.features.production.count_storage import InventoryCountStore, MYSQL_COUNT_SCHEMA


class InventoryCountModelTest(unittest.TestCase):
    def test_count_draft_accepts_approved_modes_and_filters(self):
        draft = InventoryCountDraft.from_dict(
            {
                "title": "7月盘点",
                "mode": "盲盘",
                "categories": ["LCD", "FPC"],
                "supplier_ids": [3, 5],
                "assignee_user_id": 8,
                "remark": "月度抽盘",
            }
        )

        draft.validate_required()

        self.assertEqual(draft.mode, "盲盘")
        self.assertEqual(draft.categories, ["LCD", "FPC"])
        self.assertEqual(draft.supplier_ids, [3, 5])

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


if __name__ == "__main__":
    unittest.main()
