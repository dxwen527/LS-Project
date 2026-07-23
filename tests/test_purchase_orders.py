import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document

from backend.app.core.database import DatabaseConfig
from backend.app.features.purchase_orders.generator import generate_purchase_order_docx
from backend.app.features.purchase_orders.models import PurchaseOrderDraft, PurchaseOrderRecord
from backend.app.features.purchase_orders.storage import DuplicatePurchaseOrderNumberError, PurchaseOrderStore


def valid_purchase_payload() -> dict:
    return {
        "order_number": "LS20260723001",
        "supplier_id": 8,
        "buyer_signature": "戴晓文",
        "buyer_signature_date": "2026-07-23",
        "supplier_signature_date": "2026-07-23",
        "remark": "按采购订单执行",
        "attention": "请按交期到货",
        "line_items": [
            {
                "product_name": "LC30008SHI",
                "description": "CDX30005A-BL",
                "unit": "PCS",
                "quantity": "3000",
                "unit_price": "1.5",
                "amount": "1",
                "delivery_date": "2026-08-01",
            }
        ],
        "total_amount": "1",
    }


def valid_draft(**updates) -> PurchaseOrderDraft:
    payload = valid_purchase_payload()
    payload.update(updates)
    draft = PurchaseOrderDraft.from_dict(payload)
    draft.validate_and_recalculate()
    return draft


def supplier_fixture(**updates) -> dict:
    supplier = {
        "id": 8,
        "company_name": "测试供应商",
        "contact_name": "张三",
        "phone": "13800000000",
        "address": "深圳市宝安区",
    }
    supplier.update(updates)
    return supplier


def record_for(order_number: str, supplier_id: int = 8, word_filename: str = "purchase-LS20260723001.docx") -> PurchaseOrderRecord:
    draft = valid_draft(order_number=order_number, supplier_id=supplier_id)
    return PurchaseOrderRecord(
        order_number=draft.order_number,
        supplier_id=draft.supplier_id,
        total_amount=draft.total_amount,
        draft=draft,
        word_filename=word_filename,
    )


class PurchaseOrderModelTest(unittest.TestCase):
    def test_recalculates_amounts_and_ignores_client_totals(self):
        draft = PurchaseOrderDraft.from_dict(valid_purchase_payload())

        draft.validate_and_recalculate()

        self.assertEqual(draft.line_items[0].amount, "4500.00")
        self.assertEqual(draft.total_amount, "4500.00")

    def test_requires_one_to_three_positive_line_items(self):
        base = valid_purchase_payload()
        with self.assertRaisesRegex(ValueError, "至少填写一条"):
            PurchaseOrderDraft.from_dict({**base, "line_items": []}).validate_and_recalculate()
        with self.assertRaisesRegex(ValueError, "最多只能填写3条"):
            PurchaseOrderDraft.from_dict({**base, "line_items": base["line_items"] * 4}).validate_and_recalculate()
        with self.assertRaisesRegex(ValueError, "数量必须大于0"):
            PurchaseOrderDraft.from_dict({**base, "line_items": [{**base["line_items"][0], "quantity": "0"}]}).validate_and_recalculate()

    def test_requires_iso_dates_and_supplier(self):
        base = valid_purchase_payload()
        with self.assertRaisesRegex(ValueError, "供应商"):
            PurchaseOrderDraft.from_dict({**base, "supplier_id": "0"}).validate_and_recalculate()
        with self.assertRaisesRegex(ValueError, "日期格式"):
            PurchaseOrderDraft.from_dict({**base, "buyer_signature_date": "2026/07/23"}).validate_and_recalculate()


class PurchaseOrderStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = TemporaryDirectory()
        self.store = PurchaseOrderStore(Path(self.tmpdir.name) / "purchase.sqlite3")

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_suggests_daily_number_and_enforces_uniqueness(self):
        self.assertEqual(self.store.suggest_order_number("2026-07-23"), "LS20260723001")
        self.store.create_order(record_for("LS20260723001"))
        self.assertEqual(self.store.suggest_order_number("2026-07-23"), "LS20260723002")
        with self.assertRaises(DuplicatePurchaseOrderNumberError):
            self.store.create_order(record_for("LS20260723001"))

    def test_persists_only_supplier_id_and_full_draft(self):
        saved = self.store.create_order(record_for("LS20260723001", supplier_id=9))
        loaded = self.store.get_order(saved.id)

        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.supplier_id, 9)
        self.assertEqual(loaded.draft.line_items[0].product_name, "LC30008SHI")
        with sqlite3.connect(Path(self.tmpdir.name) / "purchase.sqlite3") as conn:
            columns = {row[1] for row in conn.execute("PRAGMA table_info(purchase_orders)")}
        self.assertIn("supplier_id", columns)
        self.assertIn("draft_json", columns)
        self.assertNotIn("supplier_name", columns)

    def test_updates_keep_original_word_filename(self):
        saved = self.store.create_order(record_for("LS20260723001", word_filename="original.docx"))
        updated_draft = valid_draft(order_number="LS20260723002", supplier_id=10)

        updated = self.store.update_order(saved.id, updated_draft)

        self.assertEqual(updated.word_filename, "original.docx")
        self.assertEqual(updated.order_number, "LS20260723002")
        self.assertEqual(updated.supplier_id, 10)

    def test_mysql_schema_is_deployable(self):
        schema = PurchaseOrderStore.mysql_schema()

        self.assertIn("ENGINE=InnoDB", schema)
        self.assertIn("UNIQUE KEY uq_purchase_orders_order_number", schema)
        self.assertIn("KEY idx_purchase_orders_supplier_id", schema)
        self.assertIn("draft_json LONGTEXT", schema)
        self.assertNotIn("supplier_name", schema)


class PurchaseOrderGeneratorTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = TemporaryDirectory()
        self.output = Path(self.tmpdir.name) / "purchase.docx"

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_generator_fills_template_and_preserves_terms(self):
        template = Path("backend/app/assets/material_purchase_order_template.docx")
        generate_purchase_order_docx(valid_draft(), supplier_fixture(), template, self.output)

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

    def test_generator_accepts_exactly_three_lines(self):
        line = valid_purchase_payload()["line_items"][0]
        draft = valid_draft(line_items=[{**line, "product_name": f"P{i}", "quantity": "1", "unit_price": "2"} for i in range(1, 4)])

        generate_purchase_order_docx(draft, supplier_fixture(), Path("backend/app/assets/material_purchase_order_template.docx"), self.output)

        table = Document(self.output).tables[0]
        self.assertEqual(table.cell(3, 1).text, "P3")
        self.assertEqual(table.cell(4, 6).text, "6.00")

    def test_missing_template_is_friendly(self):
        with self.assertRaisesRegex(ValueError, "物料采购订单模板不存在"):
            generate_purchase_order_docx(valid_draft(), supplier_fixture(), Path(self.tmpdir.name) / "missing.docx", self.output)


if __name__ == "__main__":
    unittest.main()
