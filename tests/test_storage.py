import tempfile
import unittest
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from backend.app.features.contracts.models import GeneratedFiles, OrderHeader, OrderRecord
from backend.app.features.contracts.storage import OrderStore
from backend.app.core.database import DatabaseConfig
from backend.app.features.production.models import InventoryMovement, SampleRecord
from backend.app.features.production.storage import InventoryStore


class OrderStoreTest(unittest.TestCase):
    def test_legacy_supplier_mapping_requires_one_exact_match(self):
        mapping = InventoryStore.legacy_supplier_ids(
            [
                {"id": 1, "company_name": "甲公司"},
                {"id": 2, "company_name": "重名公司"},
                {"id": 3, "company_name": "重名公司"},
            ]
        )

        self.assertEqual(mapping["甲公司"], 1)
        self.assertIsNone(mapping["重名公司"])
        self.assertNotIn("未知公司", mapping)

    def test_mysql_supplier_migration_is_idempotent(self):
        class Result:
            def __init__(self, row=None):
                self.row = row

            def fetchone(self):
                return self.row

        class FakeConnection:
            def __init__(self):
                self.columns = {
                    ("sample_materials", "supplier"),
                    ("inventory_items", "supplier_name"),
                }
                self.updates = []
                self.ddl = []

            def execute(self, sql, params=()):
                compact = " ".join(sql.split())
                if compact.startswith("SELECT DATABASE()"):
                    return Result({"database_name": "test_db"})
                if "information_schema.columns" in compact:
                    return Result({"count": int((params[1], params[2]) in self.columns)})
                if compact.startswith("ALTER TABLE sample_materials ADD COLUMN supplier_id"):
                    self.columns.add(("sample_materials", "supplier_id"))
                    self.ddl.append(compact)
                elif compact.startswith("ALTER TABLE sample_materials DROP COLUMN supplier"):
                    self.columns.remove(("sample_materials", "supplier"))
                    self.ddl.append(compact)
                elif compact.startswith("ALTER TABLE inventory_items DROP COLUMN supplier_name"):
                    self.columns.remove(("inventory_items", "supplier_name"))
                    self.ddl.append(compact)
                elif compact.startswith("UPDATE sample_materials"):
                    self.updates.append((compact, tuple(params)))
                return Result()

            def commit(self):
                pass

        connection = FakeConnection()
        store = InventoryStore.__new__(InventoryStore)
        store.database = DatabaseConfig(backend="mysql", mysql={})

        @contextmanager
        def connect():
            yield connection

        store._connect = connect
        suppliers = [
            {"id": 1, "company_name": "甲公司"},
            {"id": 2, "company_name": "重名公司"},
            {"id": 3, "company_name": "重名公司"},
        ]

        store.migrate_mysql_supplier_ids(suppliers)
        first_ddl = list(connection.ddl)
        store.migrate_mysql_supplier_ids(suppliers)

        self.assertEqual(len(first_ddl), 3)
        self.assertEqual(connection.ddl, first_ddl)
        self.assertTrue(any(params == (1, "甲公司") for _, params in connection.updates))
        self.assertFalse(any(params[-1:] == ("重名公司",) for _, params in connection.updates if params))

    def test_sample_material_uses_nullable_supplier_id(self):
        sample = SampleRecord.from_dict(
            {
                "start_date": "2026-07-13",
                "customer": "客户",
                "model": "M1",
                "category": "LCM",
                "quantity": "1",
                "materials": [
                    {
                        "material_name": "LCD",
                        "material_model": "LCD-1",
                        "supplier_part_number": "P-1",
                        "supplier_id": None,
                        "supplier_name": "客户端伪造名称",
                        "delivery_status": "跟进中",
                    }
                ],
            }
        )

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

    def test_saves_and_lists_order_history(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            record = OrderRecord(
                order_number="LCCX2026061602",
                total_amount="4950.00",
                source_pdf="input.pdf",
                header=OrderHeader(order_number="LCCX2026061602", order_date="2026/6/16"),
                generated_files=GeneratedFiles(docx="downloads/a.docx"),
            )

            saved = store.save_order(record)
            records = store.list_orders()

            self.assertEqual(saved.id, 1)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].order_number, "LCCX2026061602")
            self.assertEqual(records[0].generated_files.docx, "downloads/a.docx")

    def test_sample_record_completion_status_follows_material_statuses(self):
        sample = SampleRecord.from_dict(
            {
                "sequence": "1",
                "start_date": "2026-07-05",
                "customer": "立诚创新",
                "size": "1.44",
                "model": "LC014018QVT0",
                "category": "LCM",
                "quantity": "10",
                "customer_required_date": "6/12",
                "production_note": "投产顺序1",
                "materials": [
                    {"material_name": "LCD", "material_model": "WT014QQQ-N81", "supplier_part_number": "", "supplier": "双禹盛泰", "delivery_status": "已完成"},
                    {"material_name": "盖板", "material_model": "", "supplier_part_number": "", "supplier": "", "delivery_status": "跟进中"},
                ],
            }
        )

        self.assertEqual(sample.to_dict()["completion_status"], "未到齐")
        sample.materials[1].delivery_status = "已完成"
        self.assertEqual(sample.to_dict()["completion_status"], "已到齐")

    def test_sample_record_does_not_require_manual_sequence(self):
        sample = SampleRecord.from_dict(
            {
                "start_date": "2026-07-07",
                "customer": "立诚创新",
                "size": "1.44",
                "model": "LC014018QVT0",
                "category": "LCM",
                "quantity": "10",
                "customer_required_date": "2026-07-20",
                "production_note": "备注",
                "materials": [
                    {"material_name": "LCD", "material_model": "WT014QQQ-N81", "supplier_part_number": "", "supplier": "双禹盛泰", "delivery_status": "已完成"},
                ],
            }
        )

        sample.validate_required()
        self.assertEqual(sample.sequence, "")

    def test_sample_record_limits_category_and_material_names(self):
        base = {
            "start_date": "2026-07-07",
            "customer": "立诚创新",
            "size": "1.44",
            "model": "LC014018QVT0",
            "category": "LCM",
            "quantity": "10",
            "customer_required_date": "2026-07-20",
            "production_note": "备注",
            "materials": [
                {"material_name": "LCD", "material_model": "WT014QQQ-N81", "supplier_part_number": "", "supplier": "双禹盛泰", "delivery_status": "已完成"},
            ],
        }
        for category in ("LCM", "ZC"):
            sample = SampleRecord.from_dict({**base, "category": category})
            sample.validate_required()

        with self.assertRaisesRegex(ValueError, "类别不在允许范围内"):
            SampleRecord.from_dict({**base, "category": "FOG"}).validate_required()
        with self.assertRaisesRegex(ValueError, "物料名称不在允许范围内"):
            SampleRecord.from_dict({**base, "materials": [{**base["materials"][0], "material_name": "LCM"}]}).validate_required()

    def test_sample_record_tracks_sample_status(self):
        sample = SampleRecord.from_dict(
            {
                "start_date": "2026-07-07",
                "customer": "立诚创新",
                "size": "1.44",
                "model": "LC014018QVT0",
                "category": "LCM",
                "quantity": "10",
                "customer_required_date": "2026-07-20",
                "sample_status": "已出样",
                "production_note": "备注",
                "materials": [
                    {"material_name": "LCD", "material_model": "WT014QQQ-N81", "supplier_part_number": "", "supplier": "双禹盛泰", "delivery_status": "已完成"},
                ],
            }
        )

        sample.validate_required()
        self.assertEqual(sample.to_dict()["sample_status"], "已出样")
        with self.assertRaisesRegex(ValueError, "样品状态不在允许范围内"):
            SampleRecord.from_dict({**sample.to_dict(), "sample_status": "未知状态"}).validate_required()

    def test_inventory_movement_calculates_stock_changes(self):
        inbound = InventoryMovement.from_dict({"movement_type": "入库", "item_id": 1, "quantity": "5", "business_date": "2026-07-09"})
        outbound = InventoryMovement.from_dict({"movement_type": "出库", "item_id": 1, "quantity": "3", "business_date": "2026-07-09"})
        adjustment = InventoryMovement.from_dict({"movement_type": "调整", "item_id": 1, "quantity": "8", "business_date": "2026-07-09"})

        self.assertEqual(inbound.apply_to("10"), ("5", "10", "15"))
        self.assertEqual(outbound.apply_to("10"), ("-3", "10", "7"))
        self.assertEqual(adjustment.apply_to("10"), ("-2", "10", "8"))

        with self.assertRaisesRegex(ValueError, "库存不足，不能出库"):
            InventoryMovement.from_dict({"movement_type": "出库", "item_id": 1, "quantity": "11", "business_date": "2026-07-09"}).apply_to("10")
        with self.assertRaisesRegex(ValueError, "出入库类型不在允许范围内"):
            InventoryMovement.from_dict({"movement_type": "借出", "item_id": 1, "quantity": "1", "business_date": "2026-07-09"}).validate_required()

    def test_mysql_inventory_movement_reads_stock_with_row_lock(self):
        class FakeResult:
            def fetchone(self):
                return None

        class FakeConnection:
            sql = ""

            def execute(self, sql, params):
                self.sql = sql
                return FakeResult()

        store = InventoryStore.__new__(InventoryStore)
        store.database = DatabaseConfig(backend="mysql", mysql={})
        connection = FakeConnection()

        store._get_item_row(connection, 1, for_update=True)

        self.assertTrue(connection.sql.strip().endswith("FOR UPDATE"))


if __name__ == "__main__":
    unittest.main()
