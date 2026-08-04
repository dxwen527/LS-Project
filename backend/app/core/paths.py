from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
TEMPLATE_DOCX = ROOT / "隆深-鑫品德LC043011SBI1-150.docx"
SUPPLIER_STAMP_IMAGE = ROOT / "backend" / "app" / "assets" / "鑫品德印章.png"
STAMP_IMAGE = ROOT / "backend" / "app" / "assets" / "隆深印章.png"
APP_DATA = ROOT / "app_data"
OUTPUT_DIR = APP_DATA / "generated"
ATTACHMENT_DIR = APP_DATA / "attachments"
DB_PATH = APP_DATA / "orders.sqlite3"
SUPPLIERS_DB_PATH = APP_DATA / "suppliers.sqlite3"
INVENTORY_DB_PATH = APP_DATA / "inventory.sqlite3"
PURCHASE_ORDERS_DB_PATH = APP_DATA / "purchase_orders.sqlite3"
ACCOUNTS_DB_PATH = APP_DATA / "accounts.sqlite3"
FRONTEND_DIST = ROOT / "frontend" / "dist"
PURCHASE_TEMPLATE_DOCX = ROOT / "backend" / "app" / "assets" / "material_purchase_order_template.docx"
