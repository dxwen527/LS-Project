import unittest
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docx import Document
from docx.oxml.ns import qn
from fastapi.testclient import TestClient

from backend.app.features.contracts.models import BUYER_INFO, SUPPLIER_INFO, GeneratedFiles, LineItem, OrderDraft, OrderHeader, OrderRecord
from backend.app.features.contracts.storage import OrderStore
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

    def test_save_word_overwrites_word_updates_draft_and_can_stamp(self):
        with TemporaryDirectory() as tmpdir:
            store = OrderStore(Path(tmpdir) / "orders.sqlite3")
            output_dir = Path(tmpdir) / "generated"
            draft = OrderDraft(
                header=OrderHeader(order_number="PO-STAMP", order_date="2026/6/19", buyer_signature_date="2026/6/20"),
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

            doc = Document(output_dir / "盖章测试.docx")
            signature = next(paragraph for paragraph in doc.paragraphs if paragraph.text.startswith("需方：") and "签名(盖章)" in paragraph.text)
            self.assertIn("wp:anchor", signature._p.xml)
            detail = client.get(f"/api/contracts/orders/{created['id']}").json()
            self.assertEqual(detail["draft"]["remark"], "盖章后备注")
            self.assertTrue(detail["editable"])

    def _draft_payload(self, order_number: str = "PO-001", output_filename: str = "source") -> dict:
        return {
            "header": {
                "order_number": order_number,
                "order_date": "2026/6/19",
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
