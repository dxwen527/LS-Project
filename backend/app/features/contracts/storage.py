from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ...core.database import DatabaseConfig, mysql_connection, normalize_database_config
from ...shared.pagination import normalized_page
from .models import GeneratedFiles, OrderAttachment, OrderDraft, OrderHeader, OrderRecord


class OrderStore:
    def __init__(self, db_path: str | Path | DatabaseConfig):
        self.database = normalize_database_config(db_path)
        self.db_path = self.database.sqlite_path
        if self.database.backend == "sqlite" and self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def save_order(self, record: OrderRecord) -> OrderRecord:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO orders (
                    order_number, total_amount, source_pdf, header_json, generated_files_json, draft_json, bom_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.order_number,
                    record.total_amount,
                    record.source_pdf,
                    json.dumps(record.header.__dict__, ensure_ascii=False),
                    json.dumps(record.generated_files.__dict__, ensure_ascii=False),
                    json.dumps(record.draft.to_dict(), ensure_ascii=False) if record.draft else None,
                    record.bom_id,
                ),
            )
            conn.commit()
            record.id = int(cursor.lastrowid)
            row = conn.execute("SELECT created_at FROM orders WHERE id = ?", (record.id,)).fetchone()
            record.created_at = row["created_at"]
            return record

    def get_order(self, order_id: int) -> OrderRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, created_at, order_number, total_amount, source_pdf, header_json, generated_files_json, draft_json, bom_id
                FROM orders
                WHERE id = ?
                """,
                (order_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def update_order(self, record: OrderRecord) -> OrderRecord:
        if record.id is None:
            raise ValueError("更新订单需要订单 ID")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE orders
                SET order_number = ?,
                    total_amount = ?,
                    source_pdf = ?,
                    header_json = ?,
                    generated_files_json = ?,
                    draft_json = ?,
                    bom_id = ?
                WHERE id = ?
                """,
                (
                    record.order_number,
                    record.total_amount,
                    record.source_pdf,
                    json.dumps(record.header.__dict__, ensure_ascii=False),
                    json.dumps(record.generated_files.__dict__, ensure_ascii=False),
                    json.dumps(record.draft.to_dict(), ensure_ascii=False) if record.draft else None,
                    record.bom_id,
                    record.id,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT created_at FROM orders WHERE id = ?", (record.id,)).fetchone()
            record.created_at = row["created_at"]
        return record

    def list_orders(self) -> list[OrderRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, order_number, total_amount, source_pdf, header_json, generated_files_json, draft_json, bom_id
                FROM orders
                ORDER BY id DESC
                """
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def list_orders_page(self, page: int = 1, page_size: int = 50, query: str = "") -> tuple[list[OrderRecord], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[str] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            conditions.append("(order_number LIKE ? OR source_pdf LIKE ? OR header_json LIKE ?)")
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS total FROM orders {where}", params).fetchone()
            rows = conn.execute(
                f"""
                SELECT id, created_at, order_number, total_amount, source_pdf, header_json, generated_files_json, draft_json, bom_id
                FROM orders
                {where}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
        return [self._row_to_record(row) for row in rows], int(total_row["total"] if total_row else 0)

    def set_order_bom(self, order_id: int, bom_id: int | None) -> OrderRecord | None:
        with self._connect() as conn:
            result = conn.execute(
                "UPDATE orders SET bom_id = ? WHERE id = ?",
                (bom_id, order_id),
            )
            if result.rowcount != 1:
                return None
            conn.commit()
            row = conn.execute(
                """
                SELECT id, created_at, order_number, total_amount, source_pdf, header_json, generated_files_json, draft_json, bom_id
                FROM orders
                WHERE id = ?
                """,
                (order_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def list_material_tracking_items(self, order_id: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, order_id, material_name, material_model, supplier_part_number,
                       supplier_name, quantity, unit, remark, created_at
                FROM order_material_tracking_items
                WHERE order_id = ?
                ORDER BY id ASC
                """,
                (order_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def replace_material_tracking_items(self, order_id: int, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized = [_normalize_material_tracking_item(item) for item in items]
        with self._connect() as conn:
            exists = conn.execute("SELECT id FROM orders WHERE id = ?", (order_id,)).fetchone()
            if exists is None:
                return []
            conn.execute("DELETE FROM order_material_tracking_items WHERE order_id = ?", (order_id,))
            conn.executemany(
                """
                INSERT INTO order_material_tracking_items (
                    order_id, material_name, material_model, supplier_part_number,
                    supplier_name, quantity, unit, remark
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        order_id,
                        item["material_name"],
                        item["material_model"],
                        item["supplier_part_number"],
                        item["supplier_name"],
                        item["quantity"],
                        item["unit"],
                        item["remark"],
                    )
                    for item in normalized
                ],
            )
            conn.commit()
        return self.list_material_tracking_items(order_id)

    def save_attachment(self, attachment: OrderAttachment) -> OrderAttachment:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO order_attachments (
                    order_id, kind, filename, stored_filename
                ) VALUES (?, ?, ?, ?)
                """,
                (attachment.order_id, attachment.kind, attachment.filename, attachment.stored_filename),
            )
            conn.commit()
            row = conn.execute(
                """
                SELECT id, created_at, order_id, kind, filename, stored_filename
                FROM order_attachments
                WHERE id = ?
                """,
                (int(cursor.lastrowid),),
            ).fetchone()
        return self._row_to_attachment(row)

    def list_attachments(self, order_id: int, kind: str | None = None) -> list[OrderAttachment]:
        with self._connect() as conn:
            if kind:
                rows = conn.execute(
                    """
                    SELECT id, created_at, order_id, kind, filename, stored_filename
                    FROM order_attachments
                    WHERE order_id = ? AND kind = ?
                    ORDER BY id DESC
                    """,
                    (order_id, kind),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, created_at, order_id, kind, filename, stored_filename
                    FROM order_attachments
                    WHERE order_id = ?
                    ORDER BY id DESC
                    """,
                    (order_id,),
                ).fetchall()
        return [self._row_to_attachment(row) for row in rows]

    def get_attachment(self, order_id: int, attachment_id: int) -> OrderAttachment | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, created_at, order_id, kind, filename, stored_filename
                FROM order_attachments
                WHERE order_id = ? AND id = ?
                """,
                (order_id, attachment_id),
            ).fetchone()
        return self._row_to_attachment(row) if row else None

    def delete_attachment(self, order_id: int, attachment_id: int) -> OrderAttachment | None:
        attachment = self.get_attachment(order_id, attachment_id)
        if attachment is None:
            return None
        with self._connect() as conn:
            conn.execute("DELETE FROM order_attachments WHERE order_id = ? AND id = ?", (order_id, attachment_id))
            conn.commit()
        return attachment

    def _init_db(self) -> None:
        with self._connect() as conn:
            if self.database.backend == "mysql":
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS orders (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        order_number VARCHAR(255) NOT NULL,
                        total_amount VARCHAR(64) NOT NULL,
                        source_pdf VARCHAR(512) NOT NULL,
                        header_json LONGTEXT NOT NULL,
                        generated_files_json LONGTEXT NOT NULL,
                        draft_json LONGTEXT NULL,
                        bom_id BIGINT UNSIGNED NULL,
                        PRIMARY KEY (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                if not self._mysql_column_exists(conn, "orders", "bom_id"):
                    conn.execute("ALTER TABLE orders ADD COLUMN bom_id BIGINT UNSIGNED NULL AFTER draft_json")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS order_attachments (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        order_id BIGINT UNSIGNED NOT NULL,
                        kind VARCHAR(64) NOT NULL,
                        filename VARCHAR(512) NOT NULL,
                        stored_filename VARCHAR(512) NOT NULL,
                        PRIMARY KEY (id),
                        KEY idx_order_attachments_order_id (order_id),
                        CONSTRAINT fk_order_attachments_order_id
                            FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS order_material_tracking_items (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        order_id BIGINT UNSIGNED NOT NULL,
                        material_name VARCHAR(255) NOT NULL,
                        material_model VARCHAR(512) NOT NULL DEFAULT '',
                        supplier_part_number VARCHAR(255) NOT NULL DEFAULT '',
                        supplier_name VARCHAR(255) NOT NULL DEFAULT '',
                        quantity VARCHAR(64) NOT NULL DEFAULT '',
                        unit VARCHAR(64) NOT NULL DEFAULT 'PCS',
                        remark VARCHAR(1024) NOT NULL DEFAULT '',
                        PRIMARY KEY (id),
                        KEY idx_order_material_tracking_order_id (order_id),
                        CONSTRAINT fk_order_material_tracking_order_id
                            FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.commit()
                return
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    order_number TEXT NOT NULL,
                    total_amount TEXT NOT NULL,
                    source_pdf TEXT NOT NULL,
                    header_json TEXT NOT NULL,
                    generated_files_json TEXT NOT NULL,
                    draft_json TEXT,
                    bom_id INTEGER
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS order_attachments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    order_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS order_material_tracking_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    order_id INTEGER NOT NULL,
                    material_name TEXT NOT NULL,
                    material_model TEXT NOT NULL DEFAULT '',
                    supplier_part_number TEXT NOT NULL DEFAULT '',
                    supplier_name TEXT NOT NULL DEFAULT '',
                    quantity TEXT NOT NULL DEFAULT '',
                    unit TEXT NOT NULL DEFAULT 'PCS',
                    remark TEXT NOT NULL DEFAULT ''
                )
                """
            )
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(orders)").fetchall()}
            if "draft_json" not in columns:
                conn.execute("ALTER TABLE orders ADD COLUMN draft_json TEXT")
            if "bom_id" not in columns:
                conn.execute("ALTER TABLE orders ADD COLUMN bom_id INTEGER")
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        if self.database.backend == "mysql":
            return mysql_connection(self.database)  # type: ignore[return-value]
        if self.db_path is None:
            raise ValueError("SQLite database path is required")
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _row_to_record(self, row: sqlite3.Row) -> OrderRecord:
        return OrderRecord(
            id=row["id"],
            created_at=row["created_at"],
            order_number=row["order_number"],
            total_amount=row["total_amount"],
            source_pdf=row["source_pdf"],
            header=OrderHeader.from_dict(json.loads(row["header_json"])),
            generated_files=GeneratedFiles.from_dict(json.loads(row["generated_files_json"])),
            draft=OrderDraft.from_dict(json.loads(row["draft_json"])) if "draft_json" in row.keys() and row["draft_json"] else None,
            bom_id=row["bom_id"] if "bom_id" in row.keys() else None,
        )

    def _row_to_attachment(self, row: sqlite3.Row) -> OrderAttachment:
        return OrderAttachment(
            id=row["id"],
            created_at=row["created_at"],
            order_id=row["order_id"],
            kind=row["kind"],
            filename=row["filename"],
            stored_filename=row["stored_filename"],
        )

    def _mysql_column_exists(self, conn: sqlite3.Connection, table_name: str, column_name: str) -> bool:
        database_name = (self.database.mysql or {}).get("database", "") if self.database.mysql else ""
        row = conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? AND COLUMN_NAME = ?
            """,
            (database_name, table_name, column_name),
        ).fetchone()
        return int(row["count"] if row else 0) > 0


def _normalize_material_tracking_item(item: dict[str, Any]) -> dict[str, str]:
    material_name = str(item.get("material_name", "")).strip()
    quantity = str(item.get("quantity", "")).strip()
    if not material_name:
        raise ValueError("请填写物料名称")
    if not quantity:
        raise ValueError("请填写物料数量")
    return {
        "material_name": material_name,
        "material_model": str(item.get("material_model", "")).strip(),
        "supplier_part_number": str(item.get("supplier_part_number", "")).strip(),
        "supplier_name": str(item.get("supplier_name", "")).strip(),
        "quantity": quantity,
        "unit": str(item.get("unit", "PCS") or "PCS").strip(),
        "remark": str(item.get("remark", "")).strip(),
    }
