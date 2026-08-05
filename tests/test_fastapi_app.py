import unittest
import os
import sqlite3
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

from docx import Document
from docx.oxml.ns import qn
from fastapi.testclient import TestClient

from backend.app.features.contracts.models import BUYER_INFO, SUPPLIER_INFO, GeneratedFiles, LineItem, OrderDraft, OrderHeader, OrderRecord
from backend.app.features.contracts.storage import OrderStore
from backend.app.features.purchase_orders.storage import PurchaseOrderStore
from backend.app.main import create_app


class FastApiAppFactoryTest(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "test-admin-password"})
        self.environment.start()
        self.accounts_dir = TemporaryDirectory()
        self.accounts_path = patch("backend.app.main.ACCOUNTS_DB_PATH", Path(self.accounts_dir.name) / "accounts.sqlite3")
        self.accounts_path.start()

    def tearDown(self):
        self.accounts_path.stop()
        self.accounts_dir.cleanup()
        self.environment.stop()

    def _login(self, client: TestClient) -> None:
        response = client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-password"})
        self.assertEqual(response.status_code, 200)

    def test_create_app_returns_asgi_application(self):
        app = create_app()

        self.assertTrue(callable(app))
        self.assertEqual(app.title, "隆深业务管理系统")

    def test_lists_order_history_as_json(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            store.save_order(
                OrderRecord(
                    order_number="PO-001",
                    total_amount="1280.00",
                    source_pdf="po.pdf",
                    header=OrderHeader(order_number="PO-001"),
                    generated_files=GeneratedFiles(docx="/downloads/po.docx"),
                )
            )
            client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
            self._login(client)

            response = client.get("/api/contracts/orders")

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["orders"][0]["order_number"], "PO-001")
            self.assertNotIn("pdf_export_available", payload)
            self.assertNotIn("pdf", payload["orders"][0]["generated_files"])

    def test_serves_spa_index_for_frontend_routes(self):
        with TemporaryDirectory() as tmpdir:
            dist = Path(tmpdir) / "dist"
            assets = dist / "assets"
            assets.mkdir(parents=True)
            (dist / "index.html").write_text("<div id=\"app\">Vue Shell</div>", encoding="utf-8")
            (assets / "app.js").write_text("console.log('vue')", encoding="utf-8")
            client = TestClient(create_app(frontend_dist=dist))

            index_response = client.get("/contracts/new")
            asset_response = client.get("/assets/app.js")

            self.assertEqual(index_response.status_code, 200)
            self.assertIn("Vue Shell", index_response.text)
            self.assertEqual(asset_response.status_code, 200)
            self.assertIn("console.log('vue')", asset_response.text)

    def test_frontend_responses_disable_browser_cache(self):
        with TemporaryDirectory() as tmpdir:
            dist = Path(tmpdir) / "dist"
            assets = dist / "assets"
            assets.mkdir(parents=True)
            (dist / "index.html").write_text("<div id=\"app\">Vue Shell</div>", encoding="utf-8")
            (assets / "app.js").write_text("console.log('vue')", encoding="utf-8")
            client = TestClient(create_app(frontend_dist=dist))

            index_response = client.get("/")
            asset_response = client.get("/assets/app.js")

            self.assertEqual(index_response.headers["cache-control"], "no-store")
            self.assertEqual(asset_response.headers["cache-control"], "no-store")

    def test_pdf_parse_endpoint_is_removed(self):
        with TemporaryDirectory() as tmpdir:
            client = TestClient(create_app(frontend_dist=Path(tmpdir) / "dist"))
            self._login(client)

            response = client.post("/api/contracts/parse")

            self.assertEqual(response.status_code, 405)

    def test_preview_order_returns_word_without_saving_history(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
            self._login(client)

            response = client.post(
                "/api/contracts/preview",
                json={
                    "draft": {
                        "header": {
                            "order_number": "PO-PREVIEW",
                            "order_date": "2026/6/18",
                            "customer_name": "深圳客户",
                            "product_size": "4.3寸",
                            "product_model": "LC043011SBI1",
                            "order_type": "总成",
                            "order_quantity": "150",
                            "delivery_date": "2026/7/3",
                        },
                        "line_items": [
                            {
                                "index": "1",
                                "product_name": "液晶显示屏",
                                "description": "LC043011SBI1",
                                "unit": "pcs",
                                "quantity": "150",
                                "unit_price": "33.00",
                                "amount": "4950.00",
                                "delivery_date": "2026/7/3",
                            }
                        ],
                        "remark": "预览备注",
                        "package_remark": "预览包装",
                        "total_amount": "4950.00",
                        "output_filename": "preview-source",
                    }
                },
            )

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload["generated_files"]["docx"].endswith(".docx"))
            self.assertIn("preview", payload["generated_files"]["docx"])
            self.assertEqual(store.list_orders(), [])

    def test_generate_order_names_files_from_output_filename_and_saves_editable_draft(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)

                response = client.post(
                    "/api/contracts/generate",
                    json={"draft": self._draft_payload(order_number="PO-NOT-FILENAME", output_filename="客户订单 文件A")},
                )

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["generated_files"]["docx"], "/downloads/客户订单_文件A.docx")
            self.assertNotIn("pdf_export_available", payload)
            self.assertNotIn("pdf", payload["generated_files"])

            detail = client.get(f"/api/contracts/orders/{payload['record']['id']}")

            self.assertEqual(detail.status_code, 200)
            detail_payload = detail.json()
            self.assertTrue(detail_payload["editable"])
            self.assertEqual(detail_payload["draft"]["output_filename"], "客户订单 文件A")
            self.assertEqual(detail_payload["draft"]["header"]["order_number"], "PO-NOT-FILENAME")

    def test_generate_order_can_name_word_file_for_manual_orders(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)

                response = client.post(
                    "/api/contracts/generate",
                    json={
                        "draft": {
                            "output_filename": "隆深-鑫品德LC043011SBI1-150",
                            "header": {
                                "order_number": "LS--LC043011SBI1",
                                "order_date": "2026/06/16",
                                "customer_name": "深圳客户",
                                "product_size": "4.3寸",
                                "product_model": "LC043011SBI1",
                                "order_type": "总成",
                                "order_quantity": "150",
                                "delivery_date": "2026/7/2",
                            },
                            "line_items": [
                                {
                                    "index": "1",
                                    "product_name": "总成加工",
                                    "description": "LC043011SBI1",
                                    "unit": "PCS",
                                    "quantity": "150",
                                    "unit_price": "5.50",
                                    "delivery_date": "2026/7/2",
                                    "remark": "切割贴片",
                                }
                            ],
                            "remark": "BOE4.3incell；IC：ST7102-G5；上防静电下光片；全贴合盖板；注意是新盖板",
                        }
                    },
                )

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["generated_files"]["docx"], "/downloads/隆深-鑫品德LC043011SBI1-150.docx")

    def test_generate_order_requires_complete_header_fields(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)
                draft = self._draft_payload()
                draft["header"]["customer_name"] = ""

                response = client.post("/api/contracts/generate", json={"draft": draft})

            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["error"], "请填写客户。")

    def test_generate_order_requires_complete_line_item_fields(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)
                draft = self._draft_payload()
                draft["line_items"][0]["delivery_date"] = ""

                response = client.post("/api/contracts/generate", json={"draft": draft})

            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["error"], "第1行请填写交期。")

    def test_save_word_requires_complete_draft_fields(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)
                created = client.post("/api/contracts/generate", json={"draft": self._draft_payload()}).json()["record"]
                draft = self._draft_payload()
                draft["header"]["product_model"] = ""

                response = client.post(
                    f"/api/contracts/orders/{created['id']}/save-word",
                    json={"draft": draft, "apply_buyer_stamp": False},
                )

            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["error"], "请填写型号。")

    def test_order_history_includes_summary_fields_and_masks_restricted_values(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            accounts_db = Path(tmpdir) / "accounts.sqlite3"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                admin = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist", accounts_db_path=accounts_db))
                self._login(admin)
                created = admin.post(
                    "/api/contracts/generate",
                    json={
                        "draft": {
                            "output_filename": "历史摘要",
                            "header": {
                                "order_number": "PO-SUMMARY",
                                "order_date": "2026/06/28",
                                "customer_name": "客户A",
                                "product_size": "4.3寸",
                                "product_model": "LC043011SBI1",
                                "order_type": "总成",
                                "order_quantity": "150",
                                "delivery_date": "2026/07/10",
                            },
                            "line_items": [
                                {
                                    "index": "1",
                                    "product_name": "总成加工",
                                    "description": "LC043011SBI1",
                                    "unit": "PCS",
                                    "quantity": "150",
                                    "unit_price": "5.50",
                                    "delivery_date": "2026/7/10",
                                }
                            ],
                        }
                    },
                )
                self.assertEqual(created.status_code, 200)

                admin_payload = admin.get("/api/contracts/orders").json()["orders"][0]
                self.assertEqual(admin_payload["customer_name"], "客户A")
                self.assertEqual(admin_payload["product_size"], "4.3寸")
                self.assertEqual(admin_payload["product_model"], "LC043011SBI1")
                self.assertEqual(admin_payload["order_type"], "总成")
                self.assertEqual(admin_payload["order_quantity"], "150")
                self.assertEqual(admin_payload["delivery_date"], "2026/07/10")
                self.assertEqual(admin_payload["total_amount"], "825.00")
                self.assertEqual(admin.get("/api/contracts/orders").json()["restricted_fields"], [])

                role_id = admin.post("/api/accounts/roles", json={"name": "历史无敏感", "is_active": True}).json()["role"]["id"]
                admin.put(f"/api/accounts/roles/{role_id}/permissions", json={"permissions": ["nav_contract_history"]})
                admin.post(
                    "/api/accounts/users",
                    json={"username": "history_masked", "password": "history-password", "name": "历史无敏感", "role_id": role_id},
                )

                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist", accounts_db_path=accounts_db))
                self.assertEqual(client.post("/api/auth/login", json={"username": "history_masked", "password": "history-password"}).status_code, 200)
                masked = client.get("/api/contracts/orders").json()["orders"][0]
                self.assertEqual(masked["customer_name"], "")
                self.assertEqual(masked["total_amount"], "")
                self.assertEqual(masked["product_model"], "LC043011SBI1")
                self.assertEqual(client.get("/api/contracts/orders").json()["restricted_fields"], ["customer_name", "total_amount"])

    def test_order_attachments_can_be_uploaded_and_listed_by_kind(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            attachment_dir = Path(tmpdir) / "attachments"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir), patch("backend.app.features.contracts.router.ATTACHMENT_DIR", attachment_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)
                created = client.post("/api/contracts/generate", json={"draft": self._draft_payload(order_number="PO-FILE", output_filename="附件测试")})
                order_id = created.json()["record"]["id"]

                bom = client.post(
                    f"/api/contracts/orders/{order_id}/attachments",
                    data={"kind": "bom"},
                    files={"file": ("bom.xlsx", b"bom-content", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                )
                self.assertEqual(bom.status_code, 200)
                self.assertEqual(bom.json()["attachment"]["kind"], "bom")
                self.assertEqual(bom.json()["attachment"]["filename"], "bom.xlsx")

                regular = client.post(
                    f"/api/contracts/orders/{order_id}/attachments",
                    data={"kind": "file"},
                    files={"file": ("drawing.pdf", b"file-content", "application/pdf")},
                )
                self.assertEqual(regular.status_code, 200)

                bom_list = client.get(f"/api/contracts/orders/{order_id}/attachments?kind=bom").json()["items"]
                self.assertEqual([item["filename"] for item in bom_list], ["bom.xlsx"])
                file_list = client.get(f"/api/contracts/orders/{order_id}/attachments?kind=file").json()["items"]
                self.assertEqual([item["filename"] for item in file_list], ["drawing.pdf"])

    def test_generated_word_matches_new_company_letterhead_template_fields(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)

                response = client.post(
                    "/api/contracts/generate",
                    json={
                        "draft": {
                            "header": {
                                "order_number": "LS--LC043011SBI1",
                                "contract_title": "委外加工订单",
                                "order_date": "2026/06/16",
                                "customer_name": "深圳客户",
                                "product_size": "4.3寸",
                                "product_model": "LC043011SBI1",
                                "order_type": "总成",
                                "order_quantity": "150",
                                "delivery_date": "2026/7/2",
                            },
                            "line_items": [
                                {
                                    "index": "1",
                                    "product_name": "总成加工",
                                    "description": "LC043011SBI1",
                                    "unit": "PCS",
                                    "quantity": "150",
                                    "unit_price": "5.50",
                                    "amount": "825",
                                    "delivery_date": "2026/7/2",
                                    "remark": "切割贴片",
                                }
                            ],
                            "remark": "BOE4.3incell；IC：ST7102-G5；上防静电下光片；全贴合盖板；注意是新盖板",
                            "package_remark": "",
                            "output_filename": "新模板",
                        }
                    },
                )

            self.assertEqual(response.status_code, 200)
            doc = Document(output_dir / "新模板.docx")
            paragraphs = [paragraph.text for paragraph in doc.paragraphs]
            self.assertIn("深圳市隆深显示科技有限公司", paragraphs)
            self.assertIn("委外加工订单", paragraphs)
            self.assertIn("供方：深圳市鑫品德电子科技有限公司", paragraphs)
            self.assertIn("需方：深圳市隆深显示科技有限公司", paragraphs)
            self.assertIn("联系人：刘亿良", paragraphs)
            self.assertIn("联系人：戴晓文", paragraphs)
            self.assertIn("订单编号：LS--LC043011SBI1", paragraphs)
            self.assertIn("下单日期：2026/06/16", paragraphs)

            table = doc.tables[0]
            self.assertEqual([cell.text.strip() for cell in table.rows[0].cells], ["序号", "物料名称", "规格", "单位", "数量", "单价/ 含税", "金额/元", "交期", "备注"])
            self.assertEqual([cell.text.strip() for cell in table.rows[1].cells], ["1", "总成加工", "LC043011SBI1", "PCS", "150", "5.50", "825", "2026/7/2", "切割贴片"])
            self.assertEqual(table.rows[2].cells[0].text.strip(), "注意事项")
            self.assertIn("BOE4.3incell", table.rows[2].cells[2].text)
            self.assertEqual(table.rows[3].cells[0].text.strip(), "合计金额(大写)")
            self.assertIn("捌佰贰拾伍元整", table.rows[3].cells[2].text)
            self.assertEqual(table.rows[3].cells[6].text.strip(), "825")

    def test_generated_word_uses_template_table_layout(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)

                response = client.post(
                    "/api/contracts/generate",
                    json={
                        "draft": {
                            "header": {
                                "order_number": "LS--LC043011SBI1",
                                "order_date": "2026/06/16",
                                "customer_name": "深圳客户",
                                "product_size": "4.3寸",
                                "product_model": "LC043011SBI1",
                                "order_type": "总成",
                                "order_quantity": "150",
                                "delivery_date": "2026/7/2",
                            },
                            "line_items": [
                                {
                                    "index": "1",
                                    "product_name": "总成加工",
                                    "description": "LC043011SBI1",
                                    "unit": "PCS",
                                    "quantity": "150",
                                    "unit_price": "5.50",
                                    "delivery_date": "2026/7/2",
                                    "remark": "切割贴片",
                                }
                            ],
                            "remark": "BOE4.3incell；IC：ST7102-G5；上防静电下光片；全贴合盖板；注意是新盖板",
                            "output_filename": "紧凑表格",
                        }
                    },
                )

            self.assertEqual(response.status_code, 200)
            doc = Document(output_dir / "紧凑表格.docx")
            template = Document("隆深-鑫品德LC043011SBI1-150.docx")
            self.assertIn("委外加工订单", [paragraph.text for paragraph in doc.paragraphs])
            table = doc.tables[0]
            template_table = template.tables[0]
            self.assertEqual(
                [column.get(qn("w:w")) for column in table._tbl.tblGrid.gridCol_lst],
                [column.get(qn("w:w")) for column in template_table._tbl.tblGrid.gridCol_lst],
            )
            section = doc.sections[0]
            template_section = template.sections[0]
            self.assertAlmostEqual(section.left_margin.inches, template_section.left_margin.inches, places=2)
            self.assertAlmostEqual(section.right_margin.inches, template_section.right_margin.inches, places=2)
            for row, template_row in zip(table.rows, template_table.rows):
                height = row._tr.trPr.find(qn("w:trHeight"))
                template_height = template_row._tr.trPr.find(qn("w:trHeight"))
                self.assertIsNotNone(height)
                self.assertEqual(height.get(qn("w:val")), template_height.get(qn("w:val")))
            detail_cell_run = table.rows[1].cells[2].paragraphs[0].runs[0]
            template_detail_cell_run = template_table.rows[1].cells[2].paragraphs[0].runs[0]
            self.assertEqual(detail_cell_run.font.size, template_detail_cell_run.font.size)
            self.assertEqual(
                table.rows[1].cells[2].paragraphs[0].paragraph_format.line_spacing,
                template_table.rows[1].cells[2].paragraphs[0].paragraph_format.line_spacing,
            )
            remark_cell = table.rows[1].cells[8]
            template_remark_cell = template_table.rows[1].cells[8]
            self.assertEqual(
                [paragraph.text for paragraph in remark_cell.paragraphs],
                [paragraph.text for paragraph in template_remark_cell.paragraphs],
            )
            self.assertEqual(
                remark_cell.paragraphs[1].runs[0].font.size,
                template_remark_cell.paragraphs[1].runs[0].font.size,
            )
            total_upper = table.rows[3].cells[2].paragraphs[0]
            self.assertEqual([run.text for run in total_upper.runs[:3]], ["捌佰贰拾伍", "元", "整"])

    def test_generated_word_lays_out_supplier_and_buyer_side_by_side(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)

                response = client.post(
                    "/api/contracts/generate",
                    json={
                        "draft": {
                            "header": {
                                "order_number": "LS--LC043011SBI1",
                                "order_date": "2026/06/16",
                                "customer_name": "深圳客户",
                                "product_size": "4.3寸",
                                "product_model": "LC043011SBI1",
                                "order_type": "总成",
                                "order_quantity": "150",
                                "delivery_date": "2026/7/2",
                            },
                            "line_items": [
                                {
                                    "index": "1",
                                    "product_name": "总成加工",
                                    "description": "LC043011SBI1",
                                    "unit": "PCS",
                                    "quantity": "150",
                                    "unit_price": "5.50",
                                    "delivery_date": "2026/7/2",
                                    "remark": "切割贴片",
                                }
                            ],
                            "remark": "BOE4.3incell；IC：ST7102-G5；上防静电下光片；全贴合盖板；注意是新盖板",
                            "output_filename": "左右排列",
                        }
                    },
                )

            self.assertEqual(response.status_code, 200)
            doc = Document(output_dir / "左右排列.docx")
            template = Document("隆深-鑫品德LC043011SBI1-150.docx")
            self.assertEqual(len(doc.tables), len(template.tables))
            self.assertEqual(len(doc.paragraphs), len(template.paragraphs))
            self.assertTrue(any(paragraph._p.xpath(".//w:br[@w:type='column']") for paragraph in doc.paragraphs))
            self.assertEqual(doc.sections[1]._sectPr.xpath("./w:cols")[0].get(qn("w:num")), "2")
            self.assertIn("供方：深圳市鑫品德电子科技有限公司", [paragraph.text for paragraph in doc.paragraphs])
            self.assertIn("需方：深圳市隆深显示科技有限公司", [paragraph.text for paragraph in doc.paragraphs])
            self.assertEqual([cell.text.strip() for cell in doc.tables[0].rows[0].cells], ["序号", "物料名称", "规格", "单位", "数量", "单价/ 含税", "金额/元", "交期", "备注"])

    def test_generated_word_preserves_template_spacing_for_one_page_layout(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)

                response = client.post(
                    "/api/contracts/generate",
                    json={
                        "draft": {
                            "header": {
                                "order_number": "LS--LC043011SBI1",
                                "order_date": "2026/06/16",
                                "customer_name": "深圳客户",
                                "product_size": "4.3寸",
                                "product_model": "LC043011SBI1",
                                "order_type": "总成",
                                "order_quantity": "150",
                                "delivery_date": "2026/7/2",
                            },
                            "line_items": [
                                {
                                    "index": "1",
                                    "product_name": "总成加工",
                                    "description": "LC043011SBI1",
                                    "unit": "PCS",
                                    "quantity": "150",
                                    "unit_price": "5.50",
                                    "delivery_date": "2026/7/2",
                                    "remark": "切割贴片",
                                }
                            ],
                            "remark": "BOE4.3incell；IC：ST7102-G5；上防静电下光片；全贴合盖板；注意是新盖板",
                            "output_filename": "一页版式",
                        }
                    },
                )

            self.assertEqual(response.status_code, 200)
            doc = Document(output_dir / "一页版式.docx")
            template = Document("隆深-鑫品德LC043011SBI1-150.docx")
            self.assertEqual(len(doc.paragraphs), len(template.paragraphs))
            self.assertEqual(
                [index for index, paragraph in enumerate(doc.paragraphs) if not paragraph.text.strip()],
                [index for index, paragraph in enumerate(template.paragraphs) if not paragraph.text.strip()],
            )
            self.assertEqual(len(doc.sections), 3)
            column_section = doc.sections[1]._sectPr.xpath("./w:cols")[0]
            self.assertEqual(column_section.get(qn("w:num")), "2")
            title = doc.paragraphs[0]
            self.assertTrue(any(run.bold for run in title.runs))
            contract_terms = next(paragraph for paragraph in doc.paragraphs if paragraph.text.startswith("一 、本采购订单"))
            template_terms = next(paragraph for paragraph in template.paragraphs if paragraph.text.startswith("一 、本采购订单"))
            self.assertAlmostEqual(contract_terms.paragraph_format.line_spacing, template_terms.paragraph_format.line_spacing, places=2)

    def test_order_detail_marks_legacy_record_without_draft_as_not_editable(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            saved = store.save_order(
                OrderRecord(
                    order_number="PO-OLD",
                    total_amount="1280.00",
                    source_pdf="old.pdf",
                    header=OrderHeader(order_number="PO-OLD"),
                    generated_files=GeneratedFiles(docx="/downloads/old.docx"),
                )
            )
            client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
            self._login(client)

            response = client.get(f"/api/contracts/orders/{saved.id}")

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertFalse(payload["editable"])
            self.assertIsNone(payload["draft"])

    def test_save_word_overwrites_word_updates_draft_and_overlays_stamps(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            draft = OrderDraft(
                header=OrderHeader(
                    order_number="PO-STAMP",
                    order_date="2026/6/19",
                    customer_name="深圳客户",
                    product_size="4.3寸",
                    product_model="LC043011SBI1",
                    order_type="总成",
                    order_quantity="150",
                    delivery_date="2026/7/3",
                    buyer_signature_date="2026/6/20",
                ),
                line_items=[
                    LineItem(
                        index="1",
                        product_name="液晶显示屏",
                        description="LC043011SBI1",
                        unit="pcs",
                        quantity="150",
                        unit_price="33.00",
                        amount="4950.00",
                        delivery_date="2026/7/3",
                    )
                ],
                remark="盖章前备注",
                total_amount="4950.00",
                output_filename="盖章测试",
            )
            with patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                client = TestClient(create_app(contract_store=store, frontend_dist=Path(tmpdir) / "dist"))
                self._login(client)
                created = client.post("/api/contracts/generate", json={"draft": draft.to_dict()}).json()["record"]
                updated_draft = draft.to_dict()
                updated_draft["remark"] = "盖章后备注"

                response = client.post(
                    f"/api/contracts/orders/{created['id']}/save-word",
                    json={"draft": updated_draft, "apply_buyer_stamp": True},
                )

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["record"]["generated_files"]["docx"], "/downloads/盖章测试.docx")
            self.assertEqual(payload["record"]["source_pdf"], "")

            docx_file = output_dir / "盖章测试.docx"
            doc = Document(docx_file)
            self.assertFalse(
                any(paragraph.text.startswith("需方：") and "签名(盖章)" in paragraph.text for paragraph in doc.paragraphs)
            )
            with docx_file.open("rb") as handle:
                package = BytesIO(handle.read())
            import zipfile

            with zipfile.ZipFile(package) as archive:
                document_xml = archive.read("word/document.xml").decode("utf-8")
                media_files = [name for name in archive.namelist() if name.startswith("word/media/")]
            self.assertGreaterEqual(document_xml.count("<wp:anchor"), 2)
            self.assertIn('relativeFrom="page"><wp:posOffset>1500000</wp:posOffset>', document_xml)
            self.assertIn('relativeFrom="page"><wp:posOffset>4450000</wp:posOffset>', document_xml)
            self.assertIn('relativeFrom="paragraph"><wp:posOffset>-520000</wp:posOffset>', document_xml)
            self.assertIn('relativeFrom="paragraph"><wp:posOffset>-900000</wp:posOffset>', document_xml)
            self.assertIn('<wp:extent cx="1051560"', document_xml)
            self.assertIn('<wp:extent cx="1444752"', document_xml)
            self.assertGreaterEqual(len(media_files), 2)
            detail = client.get(f"/api/contracts/orders/{created['id']}").json()
            self.assertEqual(detail["draft"]["remark"], "盖章后备注")
            self.assertTrue(detail["editable"])

    def _draft_payload(self, order_number: str = "PO-001", output_filename: str = "source") -> dict:
        return {
            "header": {
                "order_number": order_number,
                "order_date": "2026/6/19",
                "customer_name": "深圳客户",
                "product_size": "4.3寸",
                "product_model": "LC043011SBI1",
                "order_type": "总成",
                "order_quantity": "150",
                "delivery_date": "2026/7/3",
                "buyer_signature_date": "2026/6/19",
                "supplier_signature_date": "",
            },
            "line_items": [
                {
                    "index": "1",
                    "product_name": "液晶显示屏",
                    "description": "LC043011SBI1",
                    "unit": "pcs",
                    "quantity": "150",
                    "unit_price": "33.00",
                    "amount": "4950.00",
                    "delivery_date": "2026/7/3",
                }
            ],
            "remark": "测试备注",
            "package_remark": "包装备注",
            "total_amount": "4950.00",
            "output_filename": output_filename,
        }

    def test_contract_history_material_tracking_stays_manual_when_bom_model_matches(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            draft = OrderDraft.from_dict(self._draft_payload(order_number="PO-BOM-TRACE"))
            saved = store.save_order(
                OrderRecord(
                    order_number=draft.header.order_number,
                    total_amount=draft.total_amount,
                    source_pdf=draft.source_pdf,
                    header=draft.header,
                    generated_files=GeneratedFiles(docx="/downloads/trace.docx"),
                    draft=draft,
                )
            )
            client = TestClient(
                create_app(
                    contract_store=store,
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)
            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "追踪供应商",
                    "contact_name": "李四",
                    "phone": "13900000000",
                    "address": "深圳市",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            ).json()["supplier"]

            def create_inventory(name: str, code: str) -> dict[str, Any]:
                return client.post(
                    "/api/production/inventory-items",
                    json={
                        "name": name,
                        "code": code,
                        "specification": f"{code}-规格",
                        "supplier_id": supplier["id"],
                        "unit": "PCS",
                        "quantity": "0",
                        "remark": "",
                    },
                ).json()["item"]

            lcm = create_inventory("LCM", "LC043011SBI1")
            fog = create_inventory("FOG", "FOG-TRACE")
            cog = create_inventory("COG", "COG-TRACE")
            pog = create_inventory("POG", "POG-TRACE")
            bl = create_inventory("BL", "BL-TRACE")
            fpc = create_inventory("FPC", "FPC-TRACE")
            lcd = create_inventory("LCD", "LCD-TRACE")
            ic = create_inventory("IC", "IC-TRACE")
            bom = client.post(
                "/api/production/boms",
                json={
                    "parent_item_id": lcm["id"],
                    "product_model": "LC043011SBI1",
                    "remark": "历史加工单追踪BOM",
                    "components": [
                        {"section": "LCM", "parent_item_id": lcm["id"], "component_item_id": fog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "LCM", "parent_item_id": lcm["id"], "component_item_id": bl["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "FOG", "parent_item_id": fog["id"], "component_item_id": cog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "FOG", "parent_item_id": fog["id"], "component_item_id": fpc["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "COG", "parent_item_id": cog["id"], "component_item_id": pog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "COG", "parent_item_id": cog["id"], "component_item_id": ic["id"], "quantity": "2", "loss_rate": "5", "remark": ""},
                        {"section": "POG", "parent_item_id": pog["id"], "component_item_id": lcd["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                    ],
                },
            )
            self.assertEqual(bom.status_code, 200)

            response = client.get(f"/api/contracts/orders/{saved.id}/material-tracking")

            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertEqual(payload["order_id"], saved.id)
            self.assertIsNone(payload["bom"])
            self.assertEqual(payload["quantity"], "150")
            self.assertEqual(payload["items"], [])
            self.assertEqual(payload["message"], "请手动填写需要追踪的物料和数量。")

    def test_contract_history_manual_bom_link_overrides_model_matching(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            draft = OrderDraft.from_dict(self._draft_payload(order_number="PO-BOM-LINK"))
            saved = store.save_order(
                OrderRecord(
                    order_number=draft.header.order_number,
                    total_amount=draft.total_amount,
                    source_pdf=draft.source_pdf,
                    header=draft.header,
                    generated_files=GeneratedFiles(docx="/downloads/link.docx"),
                    draft=draft,
                )
            )
            client = TestClient(
                create_app(
                    contract_store=store,
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)
            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "手动关联供应商",
                    "contact_name": "王五",
                    "phone": "13700000000",
                    "address": "深圳市",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            ).json()["supplier"]

            def create_inventory(name: str, code: str) -> dict[str, Any]:
                return client.post(
                    "/api/production/inventory-items",
                    json={
                        "name": name,
                        "code": code,
                        "specification": f"{code}-规格",
                        "supplier_id": supplier["id"],
                        "unit": "PCS",
                        "quantity": "0",
                        "remark": "",
                    },
                ).json()["item"]

            auto_lcm = create_inventory("LCM", "LC043011SBI1")
            manual_lcm = create_inventory("LCM", "MANUAL-LCM")
            auto_bl = create_inventory("BL", "AUTO-BL")
            manual_bl = create_inventory("BL", "MANUAL-BL")
            auto_bom = client.post(
                "/api/production/boms",
                json={
                    "parent_item_id": auto_lcm["id"],
                    "product_model": "LC043011SBI1",
                    "remark": "自动匹配BOM",
                    "components": [
                        {"section": "LCM", "parent_item_id": auto_lcm["id"], "component_item_id": auto_bl["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                    ],
                },
            ).json()["bom"]
            manual_bom = client.post(
                "/api/production/boms",
                json={
                    "parent_item_id": manual_lcm["id"],
                    "product_model": "MANUAL-LCM",
                    "remark": "手动关联BOM",
                    "components": [
                        {"section": "LCM", "parent_item_id": manual_lcm["id"], "component_item_id": manual_bl["id"], "quantity": "3", "loss_rate": "0", "remark": ""},
                    ],
                },
            ).json()["bom"]

            linked = client.put(f"/api/contracts/orders/{saved.id}/bom", json={"bom_id": manual_bom["id"]})
            self.assertEqual(linked.status_code, 200)
            self.assertEqual(linked.json()["record"]["bom_id"], manual_bom["id"])
            options = client.get(f"/api/contracts/orders/{saved.id}/bom-options?q=MANUAL")
            self.assertEqual(options.status_code, 200)
            self.assertEqual(options.json()["items"][0]["id"], manual_bom["id"])
            linked_detail = client.get(f"/api/contracts/orders/{saved.id}/bom")
            self.assertEqual(linked_detail.status_code, 200)
            self.assertEqual(linked_detail.json()["bom"]["id"], manual_bom["id"])

            saved_tracking = client.put(
                f"/api/contracts/orders/{saved.id}/material-tracking",
                json={
                    "items": [
                        {
                            "material_name": "LCD",
                            "material_model": "手填LCD型号",
                            "supplier_part_number": "MANUAL-LCD-PN",
                            "supplier_name": "手填供应商",
                            "quantity": "155",
                            "unit": "PCS",
                            "remark": "按实际追踪",
                        }
                    ]
                },
            )
            self.assertEqual(saved_tracking.status_code, 200)

            response = client.get(f"/api/contracts/orders/{saved.id}/material-tracking")
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertIsNone(payload["bom"])
            self.assertEqual(payload["items"][0]["supplier_part_number"], "MANUAL-LCD-PN")
            self.assertEqual(payload["items"][0]["quantity"], "155")
            self.assertEqual(payload["items"][0]["supplier_name"], "手填供应商")

            unlinked = client.put(f"/api/contracts/orders/{saved.id}/bom", json={"bom_id": None})
            self.assertEqual(unlinked.status_code, 200)
            fallback = client.get(f"/api/contracts/orders/{saved.id}/material-tracking").json()
            self.assertIsNone(fallback["bom"])
            self.assertEqual(fallback["items"][0]["material_model"], "手填LCD型号")

    def test_reconciliation_status_is_reserved(self):
        with TemporaryDirectory() as tmpdir:
            client = TestClient(create_app(frontend_dist=Path(tmpdir) / "dist"))
            self._login(client)

            response = client.get("/api/reconciliation/status")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"module": "供应商管理", "status": "ready"})

    def test_supplier_management_requires_login_and_crud_persists(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            client = TestClient(create_app(frontend_dist=Path(tmpdir) / "dist", suppliers_db_path=suppliers_db))

            self.assertEqual(client.get("/api/reconciliation/suppliers").status_code, 401)
            self._login(client)

            missing = client.post("/api/reconciliation/suppliers", json={"company_name": "深圳测试供应商"})
            self.assertEqual(missing.status_code, 422)
            self.assertEqual(missing.json()["detail"], "请填写公司名、联系人、联系电话和地址")

            created = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "深圳测试供应商",
                    "contact_name": "张三",
                    "phone": "13800000000",
                    "address": "深圳市宝安区",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            )

            self.assertEqual(created.status_code, 200)
            supplier = created.json()["supplier"]
            self.assertEqual(supplier["id"], 1)
            self.assertEqual(supplier["company_name"], "深圳测试供应商")
            self.assertEqual(supplier["bank_branch"], "")

            listed = client.get("/api/reconciliation/suppliers")
            self.assertEqual(listed.status_code, 200)
            self.assertEqual(len(listed.json()["items"]), 1)

            updated = client.patch(
                f"/api/reconciliation/suppliers/{supplier['id']}",
                json={
                    "company_name": "深圳测试供应商二厂",
                    "contact_name": "李四",
                    "phone": "13900000000",
                    "address": "深圳市龙岗区",
                    "tax_number": "TAX-001",
                    "account_number": "622200000000",
                    "bank_branch": "开户行",
                },
            )
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["supplier"]["company_name"], "深圳测试供应商二厂")
            self.assertEqual(updated.json()["supplier"]["bank_branch"], "开户行")

            deleted = client.delete(f"/api/reconciliation/suppliers/{supplier['id']}")
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(deleted.json(), {"ok": True})
            self.assertEqual(client.get("/api/reconciliation/suppliers").json()["items"], [])

    def test_inventory_management_crud_persists_supplier_id_and_resolves_current_name(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)
            names = client.get("/api/production/inventory-names")
            self.assertEqual(names.status_code, 200)
            self.assertEqual(names.json()["items"], ["ZC", "LCM", "FOG", "COG", "POG", "LCD", "上POL", "下POL", "IC", "FPC", "BL", "OCA", "盖板", "硅胶", "辅料"])
            self.assertNotIn("模组（LCM）", names.json()["items"])
            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "深圳测试供应商",
                    "contact_name": "张三",
                    "phone": "13800000000",
                    "address": "深圳市宝安区",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            ).json()["supplier"]

            created = client.post(
                "/api/production/inventory-items",
                json={
                    "name": "LCM",
                    "code": "INV-LCM-001",
                    "specification": "LC0688L02FBI0",
                    "supplier_id": supplier["id"],
                    "unit": "PCS",
                    "remark": "首批物料",
                },
            )

            self.assertEqual(created.status_code, 200)
            item = created.json()["item"]
            self.assertNotIn("category", item)
            self.assertEqual(item["name"], "LCM")
            self.assertEqual(item["code"], "INV-LCM-001")
            self.assertEqual(item["supplier_name"], "深圳测试供应商")
            self.assertEqual(item["quantity"], "0")

            duplicate = client.post(
                "/api/production/inventory-items",
                json={
                    "name": "LCM",
                    "code": "INV-LCM-001",
                    "specification": "LC0688L02FBI0-B",
                    "supplier_id": supplier["id"],
                    "unit": "瓶",
                    "quantity": "1",
                    "remark": "",
                },
            )
            self.assertEqual(duplicate.status_code, 422)
            self.assertEqual(duplicate.json()["detail"], "存货编码已存在")

            listed = client.get("/api/production/inventory-items")
            self.assertEqual(listed.status_code, 200)
            self.assertEqual([row["code"] for row in listed.json()["items"]], ["INV-LCM-001"])
            page_payload = client.get("/api/production/inventory-items?page=1&page_size=1&q=深圳测试").json()
            self.assertEqual(page_payload["total"], 1)
            self.assertEqual(page_payload["page"], 1)
            self.assertEqual(page_payload["page_size"], 1)
            self.assertEqual(page_payload["items"][0]["code"], "INV-LCM-001")

            client.patch(
                f"/api/reconciliation/suppliers/{supplier['id']}",
                json={
                    "company_name": "改名后的供应商",
                    "contact_name": "张三",
                    "phone": "13800000000",
                    "address": "深圳市宝安区",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            )
            renamed = client.get("/api/production/inventory-items").json()["items"][0]
            self.assertEqual(renamed["supplier_name"], "改名后的供应商")
            with sqlite3.connect(inventory_db) as conn:
                columns = {row[1] for row in conn.execute("PRAGMA table_info(inventory_items)")}
                stored_supplier_id = conn.execute(
                    "SELECT supplier_id FROM inventory_items WHERE id = ?", (item["id"],)
                ).fetchone()[0]
            self.assertNotIn("supplier_name", columns)
            self.assertEqual(stored_supplier_id, supplier["id"])

            updated = client.patch(
                f"/api/production/inventory-items/{item['id']}",
                json={
                    "name": "LCD",
                    "code": "INV-LCD-001",
                    "specification": "6.88",
                    "supplier_id": supplier["id"],
                    "unit": "卷",
                    "quantity": "0",
                    "remark": "更新规格",
                },
            )
            self.assertEqual(updated.status_code, 200)
            self.assertNotIn("category", updated.json()["item"])
            self.assertEqual(updated.json()["item"]["name"], "LCD")
            self.assertEqual(updated.json()["item"]["unit"], "卷")
            self.assertEqual(updated.json()["item"]["quantity"], "0")

            deleted = client.delete(f"/api/production/inventory-items/{item['id']}")
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(deleted.json(), {"ok": True})
            self.assertEqual(client.get("/api/production/inventory-items").json()["items"], [])

    def test_purchase_order_defaults_supplier_endpoint_and_generate_flow(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            purchase_store = PurchaseOrderStore(Path(tmpdir) / "purchase.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            with patch("backend.app.features.purchase_orders.router.OUTPUT_DIR", output_dir), patch("backend.app.features.contracts.router.OUTPUT_DIR", output_dir):
                admin = TestClient(
                    create_app(
                        frontend_dist=Path(tmpdir) / "dist",
                        suppliers_db_path=suppliers_db,
                        purchase_order_store=purchase_store,
                    )
                )
                self._login(admin)
                supplier = admin.post(
                    "/api/reconciliation/suppliers",
                    json={
                        "company_name": "深圳测试供应商",
                        "contact_name": "张三",
                        "phone": "13800000000",
                        "address": "深圳市宝安区",
                    },
                ).json()["supplier"]

                defaults = admin.get("/api/purchase-orders/defaults?business_date=2026-07-23")
                self.assertEqual(defaults.status_code, 200)
                self.assertEqual(defaults.json()["draft"]["order_number"], "LS20260723001")
                self.assertEqual(defaults.json()["buyer"]["phone"], "18928414874")

                preview = admin.post("/api/purchase-orders/preview", json={"draft": self._purchase_payload(supplier["id"])})
                self.assertEqual(preview.status_code, 200)
                self.assertIn("preview-purchase-LS20260723001", preview.json()["generated_files"]["docx"])
                self.assertEqual(purchase_store.list_orders(), [])

                forged = self._purchase_payload(supplier["id"])
                forged["buyer"] = {"company_name": "伪造公司"}
                generated = admin.post("/api/purchase-orders/generate", json={"draft": forged})
                self.assertEqual(generated.status_code, 200)
                payload = generated.json()
                self.assertEqual(payload["record"]["generated_files"]["docx"], "/downloads/purchase-LS20260723001.docx")
                self.assertEqual(payload["draft"]["total_amount"], "4500.00")
                self.assertNotIn("伪造公司", Document(output_dir / "purchase-LS20260723001.docx").paragraphs[6].text)

                detail = admin.get(f"/api/purchase-orders/{payload['record']['id']}")
                self.assertEqual(detail.status_code, 200)
                self.assertEqual(detail.json()["draft"]["line_items"][0]["amount"], "4500.00")
                self.assertEqual(detail.json()["supplier"]["company_name"], "深圳测试供应商")

                updated_draft = detail.json()["draft"]
                updated_draft["remark"] = "覆盖后的备注"
                updated = admin.post(f"/api/purchase-orders/{payload['record']['id']}/save-word", json={"draft": updated_draft})
                self.assertEqual(updated.status_code, 200)
                self.assertEqual(updated.json()["record"]["generated_files"]["docx"], "/downloads/purchase-LS20260723001.docx")
                self.assertEqual(admin.get("/downloads/purchase-LS20260723001.docx").status_code, 200)

    def test_purchase_order_permissions_and_validation_errors(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            accounts_db = Path(tmpdir) / "accounts.sqlite3"
            purchase_store = PurchaseOrderStore(Path(tmpdir) / "purchase.sqlite3")
            admin = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    accounts_db_path=accounts_db,
                    suppliers_db_path=suppliers_db,
                    purchase_order_store=purchase_store,
                )
            )
            self._login(admin)
            supplier = admin.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "采购专用供应商",
                    "contact_name": "李四",
                    "phone": "13900000000",
                    "address": "深圳市龙岗区",
                },
            ).json()["supplier"]
            role_id = admin.post("/api/accounts/roles", json={"name": "采购只读", "is_active": True}).json()["role"]["id"]
            admin.put(f"/api/accounts/roles/{role_id}/permissions", json={"permissions": ["nav_purchase_orders"]})
            admin.post(
                "/api/accounts/users",
                json={"username": "purchase_reader", "password": "purchase-password", "name": "采购只读", "role_id": role_id},
            )

            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    accounts_db_path=accounts_db,
                    suppliers_db_path=suppliers_db,
                    purchase_order_store=purchase_store,
                )
            )
            self.assertEqual(client.post("/api/auth/login", json={"username": "purchase_reader", "password": "purchase-password"}).status_code, 200)
            self.assertEqual(client.get("/api/purchase-orders/suppliers").status_code, 200)
            self.assertEqual(client.get("/api/reconciliation/suppliers").status_code, 403)
            self.assertEqual(client.post("/api/purchase-orders/generate", json={"draft": self._purchase_payload(supplier["id"])}).status_code, 403)

            bad_supplier = admin.post("/api/purchase-orders/generate", json={"draft": self._purchase_payload(999)})
            self.assertEqual(bad_supplier.status_code, 422)
            self.assertEqual(bad_supplier.json()["error"], "供应商不存在")
            four_lines = self._purchase_payload(supplier["id"])
            four_lines["line_items"] = four_lines["line_items"] * 4
            self.assertEqual(admin.post("/api/purchase-orders/generate", json={"draft": four_lines}).status_code, 422)
            self.assertEqual(admin.post("/api/purchase-orders/generate", json={"draft": self._purchase_payload(supplier["id"])}).status_code, 200)
            duplicate = admin.post("/api/purchase-orders/generate", json={"draft": self._purchase_payload(supplier["id"])})
            self.assertEqual(duplicate.status_code, 422)
            self.assertEqual(duplicate.json()["error"], "采购订单编号已存在")

    def _purchase_payload(self, supplier_id: int) -> dict:
        return {
            "order_number": "LS20260723001",
            "supplier_id": supplier_id,
            "buyer_signature": "戴晓文",
            "buyer_signature_date": "2026-07-23",
            "supplier_signature_date": "2026-07-23",
            "remark": "采购备注",
            "attention": "注意到货品质",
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

    def test_sample_suppliers_store_ids_and_validate_associations(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)
            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "样品供应商",
                    "contact_name": "李四",
                    "phone": "13900000000",
                    "address": "深圳",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            ).json()["supplier"]
            payload = {
                "start_date": "2026-07-13",
                "customer": "测试客户",
                "size": "4.3",
                "model": "SAMPLE-001",
                "category": "LCM",
                "quantity": "2",
                "customer_required_date": "2026-07-20",
                "sample_status": "跟进中",
                "production_note": "",
                "materials": [
                    {
                        "material_name": "LCD",
                        "material_model": "LCD-001",
                        "supplier_part_number": "P-001",
                        "supplier_id": supplier["id"],
                        "supplier_name": "客户端伪造名称",
                        "delivery_status": "跟进中",
                    },
                    {
                        "material_name": "盖板",
                        "material_model": "",
                        "supplier_part_number": "",
                        "supplier_id": None,
                        "delivery_status": "已完成",
                    },
                ],
            }

            created = client.post("/api/production/samples", json=payload)
            self.assertEqual(created.status_code, 200)
            materials = created.json()["sample"]["materials"]
            self.assertEqual(materials[0]["supplier_name"], "样品供应商")
            self.assertIsNone(materials[1]["supplier_id"])
            with sqlite3.connect(inventory_db) as conn:
                columns = {row[1] for row in conn.execute("PRAGMA table_info(sample_materials)")}
                stored = conn.execute(
                    "SELECT supplier_id FROM sample_materials ORDER BY id"
                ).fetchall()
            self.assertNotIn("supplier", columns)
            self.assertEqual(stored, [(supplier["id"],), (None,)])

            client.patch(
                f"/api/reconciliation/suppliers/{supplier['id']}",
                json={
                    "company_name": "样品供应商新名称",
                    "contact_name": "李四",
                    "phone": "13900000000",
                    "address": "深圳",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            )
            listed = client.get("/api/production/samples").json()["items"]
            self.assertEqual(listed[0]["materials"][0]["supplier_name"], "样品供应商新名称")
            pending_page = client.get("/api/production/samples?page=1&page_size=1&q=样品供应商新名称&status=未到齐").json()
            self.assertEqual(pending_page["total"], 1)
            self.assertEqual(pending_page["page_size"], 1)
            self.assertEqual(pending_page["items"][0]["completion_status"], "未到齐")

            invalid_payload = {**payload, "model": "SAMPLE-002", "materials": [{**payload["materials"][0], "supplier_id": 999}]}
            invalid = client.post("/api/production/samples", json=invalid_payload)
            self.assertEqual(invalid.status_code, 422)
            self.assertEqual(invalid.json()["detail"], "供应商不存在")

    def test_inventory_management_validates_required_fields_quantity_name_unit_and_supplier(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)

            missing = client.post("/api/production/inventory-items", json={"name": "LCM"})
            self.assertEqual(missing.status_code, 422)
            self.assertEqual(missing.json()["detail"], "请填写存货名称、存货编码、供应商和单位")

            invalid_name = client.post(
                "/api/production/inventory-items",
                json={
                    "name": "未知名称",
                    "code": "INV-001",
                    "specification": "",
                    "supplier_id": 999,
                    "unit": "PCS",
                    "quantity": "1",
                    "remark": "",
                },
            )
            self.assertEqual(invalid_name.status_code, 422)
            self.assertEqual(invalid_name.json()["detail"], "存货名称不在允许范围内")

            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "深圳测试供应商",
                    "contact_name": "张三",
                    "phone": "13800000000",
                    "address": "深圳市宝安区",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            ).json()["supplier"]
            negative_quantity = client.post(
                "/api/production/inventory-items",
                json={
                    "name": "LCM",
                    "code": "INV-002",
                    "specification": "",
                    "supplier_id": supplier["id"],
                    "unit": "PCS",
                    "quantity": "-1",
                    "remark": "",
                },
            )
            self.assertEqual(negative_quantity.status_code, 422)
            self.assertEqual(negative_quantity.json()["detail"], "存货数量不能为负数")

            invalid_unit = client.post(
                "/api/production/inventory-items",
                json={
                    "name": "上POL",
                    "code": "INV-003",
                    "specification": "",
                    "supplier_id": supplier["id"],
                    "unit": "箱",
                    "quantity": "1",
                    "remark": "",
                },
            )
            self.assertEqual(invalid_unit.status_code, 422)
            self.assertEqual(invalid_unit.json()["detail"], "单位不在允许范围内")

    def test_inventory_initial_quantity_creates_traceable_movement_and_cannot_be_edited(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)
            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "期初库存供应商",
                    "contact_name": "张三",
                    "phone": "13800000000",
                    "address": "深圳市宝安区",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            ).json()["supplier"]
            payload = {
                "name": "LCD",
                "code": "LCD-OPENING-001",
                "specification": "4.3寸",
                "supplier_id": supplier["id"],
                "unit": "PCS",
                "quantity": "12",
                "remark": "期初库存",
            }

            created = client.post("/api/production/inventory-items", json=payload)

            self.assertEqual(created.status_code, 200)
            self.assertEqual(created.json()["item"]["quantity"], "12")
            movement = client.get("/api/production/inventory-movements").json()["items"][0]
            self.assertEqual(movement["movement_type"], "入库")
            self.assertEqual(movement["business_type"], "期初入库")
            self.assertEqual(movement["before_quantity"], "0")
            self.assertEqual(movement["after_quantity"], "12")

            changed = client.patch(
                f"/api/production/inventory-items/{created.json()['item']['id']}",
                json={**payload, "quantity": "99"},
            )

            self.assertEqual(changed.status_code, 422)
            self.assertEqual(changed.json()["detail"], "存货数量不能直接修改，请使用出入库或盘点功能")

            metadata_only = {key: value for key, value in payload.items() if key != "quantity"}
            metadata_only["remark"] = "仅更新基础资料"
            updated = client.patch(f"/api/production/inventory-items/{created.json()['item']['id']}", json=metadata_only)

            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.json()["item"]["quantity"], "12")
            self.assertEqual(updated.json()["item"]["remark"], "仅更新基础资料")

    def test_finished_goods_records_track_customer_flow_without_inventory_changes(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)
            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "成品供应商",
                    "contact_name": "张三",
                    "phone": "13800000000",
                    "address": "深圳",
                },
            ).json()["supplier"]
            inventory = client.post(
                "/api/production/inventory-items",
                json={
                    "name": "ZC",
                    "code": "ZC-FIN-001",
                    "specification": "LCM总成",
                    "supplier_id": supplier["id"],
                    "unit": "PCS",
                    "quantity": "30",
                    "remark": "",
                },
            ).json()["item"]

            payload = {
                "business_type": "出货",
                "status": "草稿",
                "business_date": "2026-08-04",
                "document_no": "SH20260804001",
                "customer_name": "深圳客户A",
                "contact_name": "王五",
                "contact_phone": "13900000000",
                "operator": "戴晓文",
                "remark": "首批出货",
                "issue_reason": "客户项目出货",
                "items": [
                    {
                        "inventory_item_id": inventory["id"],
                        "product_name": "ZC",
                        "product_model": "ZC-FIN-001",
                        "product_category": "总成",
                        "quantity": "12",
                        "unit": "PCS",
                        "remark": "从存货选择",
                    },
                    {
                        "inventory_item_id": None,
                        "product_name": "LCM",
                        "product_model": "LCM-MANUAL-001",
                        "product_category": "模组",
                        "quantity": "3",
                        "unit": "PCS",
                        "remark": "手填型号",
                    },
                ],
            }
            created = client.post("/api/production/finished-goods-records", json=payload)
            self.assertEqual(created.status_code, 200)
            record = created.json()["record"]
            self.assertEqual(record["total_quantity"], "15")
            self.assertEqual(record["item_count"], 2)
            self.assertEqual(record["attachment_count"], 0)
            self.assertEqual(client.get("/api/production/inventory-items?all=true").json()["items"][0]["quantity"], "30")

            filtered = client.get("/api/production/finished-goods-records?q=深圳客户A&product=MANUAL&business_type=出货")
            self.assertEqual(filtered.status_code, 200)
            self.assertEqual(filtered.json()["total"], 1)
            self.assertEqual(filtered.json()["summary"]["month_shipment_quantity"], "15")
            self.assertEqual(filtered.json()["summary"]["draft_count"], 1)
            self.assertEqual(filtered.json()["customer_summary"][0]["customer_name"], "深圳客户A")
            self.assertIn("LCM-MANUAL-001", [row["product_model"] for row in filtered.json()["product_summary"]])
            self.assertEqual(filtered.json()["reason_summary"][0]["issue_reason"], "客户项目出货")

            names = client.get("/api/production/finished-goods-records/customer-names?q=客户")
            self.assertEqual(names.json()["items"], ["深圳客户A"])

            upload = client.post(
                f"/api/production/finished-goods-records/{record['id']}/attachments",
                files={"file": ("送货单.txt", b"delivery", "text/plain")},
            )
            self.assertEqual(upload.status_code, 200)
            attachment_id = upload.json()["attachment"]["id"]
            self.assertEqual(upload.json()["attachment"]["filename"], "送货单.txt")
            self.assertEqual(len(client.get(f"/api/production/finished-goods-records/{record['id']}/attachments").json()["items"]), 1)
            download = client.get(f"/api/production/finished-goods-records/{record['id']}/attachments/{attachment_id}/download")
            self.assertEqual(download.status_code, 200)
            self.assertEqual(download.content, b"delivery")

            confirmed = client.post(f"/api/production/finished-goods-records/{record['id']}/confirm")
            self.assertEqual(confirmed.status_code, 200)
            self.assertEqual(confirmed.json()["record"]["status"], "已确认")
            self.assertEqual(client.delete(f"/api/production/finished-goods-records/{record['id']}").status_code, 422)

            exported = client.get("/api/production/finished-goods-records/export?q=客户A")
            self.assertEqual(exported.status_code, 200)
            self.assertIn("finished-goods-records", exported.headers["content-disposition"])

            voided = client.post(f"/api/production/finished-goods-records/{record['id']}/void")
            self.assertEqual(voided.status_code, 200)
            self.assertEqual(voided.json()["record"]["status"], "已作废")
            default_list = client.get("/api/production/finished-goods-records").json()
            self.assertEqual(default_list["total"], 0)
            self.assertEqual(client.get("/api/production/inventory-items?all=true").json()["items"][0]["quantity"], "30")

    def test_bom_management_crud_validates_levels_expands_and_downloads_workbook(self):
        with TemporaryDirectory() as tmpdir:
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(client)
            names = client.get("/api/production/inventory-names")
            self.assertIn("FOG", names.json()["items"])
            self.assertIn("硅胶", names.json()["items"])
            supplier = client.post(
                "/api/reconciliation/suppliers",
                json={
                    "company_name": "深圳测试供应商",
                    "contact_name": "张三",
                    "phone": "13800000000",
                    "address": "深圳市宝安区",
                    "tax_number": "",
                    "account_number": "",
                    "bank_branch": "",
                },
            ).json()["supplier"]

            def create_inventory(name: str, code: str) -> dict[str, Any]:
                return client.post(
                    "/api/production/inventory-items",
                    json={
                        "name": name,
                        "code": code,
                        "specification": code,
                        "supplier_id": supplier["id"],
                        "unit": "PCS",
                        "quantity": "0",
                        "remark": "",
                    },
                ).json()["item"]

            zc = create_inventory("ZC", "ZC-001")
            lcm = create_inventory("LCM", "LCM-001")
            oca = create_inventory("OCA", "OCA-001")
            cover = create_inventory("盖板", "TP-001")
            fog = create_inventory("FOG", "FOG-001")
            bl = create_inventory("BL", "BL-001")
            cog = create_inventory("COG", "COG-001")
            fpc = create_inventory("FPC", "FPC-001")
            silicone = create_inventory("硅胶", "SIL-001")
            pog = create_inventory("POG", "POG-001")
            ic = create_inventory("IC", "IC-001")
            lcd = create_inventory("LCD", "LCD-001")
            upper_pol = create_inventory("上POL", "UPOL-001")
            lower_pol = create_inventory("下POL", "LPOL-001")

            created = client.post(
                "/api/production/boms",
                json={
                    "parent_item_id": zc["id"],
                    "product_model": "LC043011SBI1",
                    "remark": "总成BOM",
                    "components": [
                        {
                            "section": "ZC",
                            "parent_item_id": zc["id"],
                            "component_item_id": lcm["id"],
                            "quantity": "1",
                            "loss_rate": "2",
                            "remark": "主模组",
                        },
                        {"section": "ZC", "parent_item_id": zc["id"], "component_item_id": oca["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "ZC", "parent_item_id": zc["id"], "component_item_id": cover["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "LCM", "parent_item_id": lcm["id"], "component_item_id": fog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "LCM", "parent_item_id": lcm["id"], "component_item_id": bl["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "FOG", "parent_item_id": fog["id"], "component_item_id": cog["id"], "quantity": "1", "loss_rate": "5", "remark": ""},
                        {"section": "FOG", "parent_item_id": fog["id"], "component_item_id": fpc["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "FOG", "parent_item_id": fog["id"], "component_item_id": silicone["id"], "quantity": "0.5", "loss_rate": "0", "remark": ""},
                        {"section": "COG", "parent_item_id": cog["id"], "component_item_id": pog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "COG", "parent_item_id": cog["id"], "component_item_id": ic["id"], "quantity": "2", "loss_rate": "0", "remark": ""},
                        {"section": "POG", "parent_item_id": pog["id"], "component_item_id": lcd["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "POG", "parent_item_id": pog["id"], "component_item_id": upper_pol["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "POG", "parent_item_id": pog["id"], "component_item_id": lower_pol["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                    ],
                },
            )
            self.assertEqual(created.status_code, 200)
            bom = created.json()["bom"]
            self.assertEqual(bom["parent_item"]["code"], "ZC-001")
            self.assertEqual(bom["component_count"], 3)
            self.assertEqual(bom["components"][0]["component_item"]["name"], "LCM")
            self.assertEqual(bom["components"][3]["parent_item"]["name"], "LCM")
            self.assertEqual([section["section"] for section in bom["sections"]], ["ZC", "LCM", "FOG", "COG", "POG"])

            duplicate = client.post(
                "/api/production/boms",
                json={"parent_item_id": zc["id"], "product_model": "LC043011SBI1", "components": []},
            )
            self.assertEqual(duplicate.status_code, 422)
            self.assertEqual(duplicate.json()["detail"], "BOM已存在")

            invalid_level = client.patch(
                f"/api/production/boms/{bom['id']}",
                json={
                    "parent_item_id": zc["id"],
                    "product_model": "LC043011SBI1",
                    "components": [
                        {"section": "ZC", "parent_item_id": zc["id"], "component_item_id": ic["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                    ],
                },
            )
            self.assertEqual(invalid_level.status_code, 422)
            self.assertEqual(invalid_level.json()["detail"], "ZC不能包含IC")

            expanded = client.get(f"/api/production/boms/{bom['id']}/expand?quantity=10")
            self.assertEqual(expanded.status_code, 200)
            by_code = {row["item"]["code"]: row for row in expanded.json()["items"]}
            self.assertEqual(by_code["LCM-001"]["gross_quantity"], "10.2")
            self.assertEqual(by_code["COG-001"]["gross_quantity"], "10.71")
            self.assertEqual(by_code["IC-001"]["gross_quantity"], "21.42")
            self.assertEqual(by_code["SIL-001"]["gross_quantity"], "5.1")
            self.assertEqual(by_code["LCD-001"]["level"], 5)

            listed = client.get("/api/production/boms")
            self.assertEqual(listed.status_code, 200)
            self.assertEqual(len(listed.json()["items"]), 1)

            lcm_created = client.post(
                "/api/production/boms",
                json={
                    "parent_item_id": lcm["id"],
                    "product_model": "LCM-STANDALONE",
                    "remark": "单独LCM BOM",
                    "components": [
                        {"section": "LCM", "parent_item_id": lcm["id"], "component_item_id": fog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        {"section": "LCM", "parent_item_id": lcm["id"], "component_item_id": bl["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                    ],
                },
            )
            self.assertEqual(lcm_created.status_code, 200)
            listed = client.get("/api/production/boms")
            self.assertEqual([item["parent_item"]["name"] for item in listed.json()["items"]], ["LCM", "ZC"])

            ls_001 = create_inventory("LCM", "LS-001")
            ls_010 = create_inventory("LCM", "LS-010")
            ls_002 = create_inventory("LCM", "LS-002")
            for item in [ls_001, ls_010, ls_002]:
                created_ls = client.post(
                    "/api/production/boms",
                    json={
                        "parent_item_id": item["id"],
                        "product_model": item["code"],
                        "remark": "LS排序测试",
                        "components": [
                            {"section": "LCM", "parent_item_id": item["id"], "component_item_id": fog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                        ],
                    },
                )
                self.assertEqual(created_ls.status_code, 200)
            ls_list = client.get("/api/production/boms?q=LS-").json()["items"]
            self.assertEqual([item["parent_item"]["code"] for item in ls_list[:3]], ["LS-010", "LS-002", "LS-001"])

            first_page = client.get("/api/production/boms?page=1&page_size=1")
            self.assertEqual(first_page.status_code, 200)
            first_page_payload = first_page.json()
            self.assertEqual(first_page_payload["total"], 5)
            self.assertEqual(first_page_payload["page"], 1)
            self.assertEqual(first_page_payload["page_size"], 1)
            self.assertEqual(len(first_page_payload["items"]), 1)
            self.assertNotIn("components", first_page_payload["items"][0])

            downloaded = client.get(f"/api/production/boms/{bom['id']}/download?quantity=10")
            self.assertEqual(downloaded.status_code, 200)
            self.assertEqual(downloaded.headers["content-type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.assertIn("BOM_ZC-001_LC043011SBI1", downloaded.headers["content-disposition"])
            self.assertTrue(downloaded.content.startswith(b"PK"))
            repeated_name_item = create_inventory("LCM", "LCM-REPEAT")
            repeated_bom = client.post(
                "/api/production/boms",
                json={
                    "parent_item_id": repeated_name_item["id"],
                    "product_model": "LCM-REPEAT",
                    "remark": "重复命名BOM",
                    "components": [
                        {"section": "LCM", "parent_item_id": repeated_name_item["id"], "component_item_id": fog["id"], "quantity": "1", "loss_rate": "0", "remark": ""},
                    ],
                },
            ).json()["bom"]
            repeated_download = client.get(f"/api/production/boms/{repeated_bom['id']}/download?quantity=1")
            self.assertIn("BOM_LCM-REPEAT.xlsx", repeated_download.headers["content-disposition"])
            self.assertNotIn("BOM_LCM-REPEAT_LCM-REPEAT", repeated_download.headers["content-disposition"])
            from openpyxl import load_workbook

            workbook = load_workbook(BytesIO(downloaded.content))
            self.assertEqual(workbook.sheetnames, ["BOM明细", "展开需求"])
            self.assertIn("A4:A6", [str(range_item) for range_item in workbook["BOM明细"].merged_cells.ranges])
            self.assertIn("B4:B6", [str(range_item) for range_item in workbook["BOM明细"].merged_cells.ranges])
            self.assertEqual(workbook["BOM明细"]["A3"].value, "父项编码")
            self.assertEqual(workbook["BOM明细"]["B3"].value, "父项类别")
            self.assertEqual(workbook["BOM明细"]["C3"].value, "子件编码")
            self.assertEqual(workbook["BOM明细"]["D3"].value, "子件规格")
            self.assertEqual(workbook["BOM明细"]["A4"].value, "ZC-001")
            self.assertEqual(workbook["BOM明细"]["C7"].value, "    FOG-001")
            self.assertEqual(workbook["展开需求"]["B2"].value, "ZC · ZC-001")
            self.assertEqual(workbook["展开需求"]["C3"].value, "物料规格")
            self.assertEqual(workbook["展开需求"]["G6"].value, 10.71)
            self.assertEqual(workbook["展开需求"]["B6"].value, "        COG-001")

            deleted = client.delete(f"/api/production/boms/{bom['id']}")
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(deleted.json(), {"ok": True})

    def test_bom_management_requires_permissions(self):
        with TemporaryDirectory() as tmpdir, patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "test-admin-password"}):
            accounts_db = Path(tmpdir) / "accounts.sqlite3"
            suppliers_db = Path(tmpdir) / "suppliers.sqlite3"
            inventory_db = Path(tmpdir) / "inventory.sqlite3"
            admin = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    accounts_db_path=accounts_db,
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self._login(admin)
            role_id = admin.post("/api/accounts/roles", json={"name": "BOM只读", "is_active": True}).json()["role"]["id"]
            admin.put(f"/api/accounts/roles/{role_id}/permissions", json={"permissions": ["nav_production_bom"]})
            admin.post(
                "/api/accounts/users",
                json={"username": "bom_reader", "password": "reader-password", "name": "BOM只读", "role_id": role_id},
            )

            client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    accounts_db_path=accounts_db,
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self.assertEqual(client.post("/api/auth/login", json={"username": "bom_reader", "password": "reader-password"}).status_code, 200)
            self.assertEqual(client.get("/api/production/boms").status_code, 200)
            self.assertEqual(client.get("/api/production/boms/1/download").status_code, 404)
            self.assertEqual(client.post("/api/production/boms", json={}).status_code, 403)
            self.assertEqual(client.delete("/api/production/boms/1").status_code, 403)

            no_bom_role_id = admin.post("/api/accounts/roles", json={"name": "无BOM权限", "is_active": True}).json()["role"]["id"]
            admin.put(f"/api/accounts/roles/{no_bom_role_id}/permissions", json={"permissions": ["nav_contract_history"]})
            admin.post(
                "/api/accounts/users",
                json={"username": "no_bom", "password": "no-bom-password", "name": "无BOM权限", "role_id": no_bom_role_id},
            )
            no_bom_client = TestClient(
                create_app(
                    frontend_dist=Path(tmpdir) / "dist",
                    accounts_db_path=accounts_db,
                    suppliers_db_path=suppliers_db,
                    inventory_db_path=inventory_db,
                )
            )
            self.assertEqual(no_bom_client.post("/api/auth/login", json={"username": "no_bom", "password": "no-bom-password"}).status_code, 200)
            self.assertEqual(no_bom_client.get("/api/production/boms/1/download").status_code, 403)

    def test_order_header_ignores_submitted_company_info(self):
        header = OrderHeader.from_dict(
            {
                "order_number": "PO-001",
                "order_date": "2026/6/18",
                "buyer_name": "错误采购方",
                "buyer_contact": "错误联系人",
                "buyer_tel": "000",
                "buyer_address": "错误地址",
                "supplier_name": "错误供货方",
                "supplier_contact": "错误联系人",
                "supplier_tel": "111",
                "supplier_address": "错误地址",
            }
        )

        self.assertEqual(header.order_number, "PO-001")
        self.assertEqual(header.order_date, "2026/6/18")
        self.assertEqual(header.buyer_name, BUYER_INFO["name"])
        self.assertEqual(header.buyer_contact, BUYER_INFO["contact"])
        self.assertEqual(header.buyer_tel, BUYER_INFO["tel"])
        self.assertEqual(header.buyer_address, BUYER_INFO["address"])
        self.assertEqual(header.supplier_name, SUPPLIER_INFO["name"])
        self.assertEqual(header.supplier_contact, SUPPLIER_INFO["contact"])
        self.assertEqual(header.supplier_tel, SUPPLIER_INFO["tel"])
        self.assertEqual(header.supplier_address, SUPPLIER_INFO["address"])


if __name__ == "__main__":
    unittest.main()
