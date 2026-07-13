import tempfile
import unittest
from pathlib import Path

from backend.app.features.contracts.models import GeneratedFiles, OrderHeader, OrderRecord
from backend.app.features.contracts.storage import OrderStore
from backend.app.core.database import DatabaseConfig
from backend.app.features.production.models import InventoryMovement, SampleRecord
from backend.app.features.production.storage import InventoryStore


class OrderStoreTest(unittest.TestCase):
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
