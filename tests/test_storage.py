import tempfile
import unittest
from pathlib import Path

from backend.app.features.contracts.models import GeneratedFiles, OrderHeader, OrderRecord
from backend.app.features.contracts.storage import OrderStore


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


if __name__ == "__main__":
    unittest.main()
