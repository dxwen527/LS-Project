from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ...core.database import DatabaseConfig, is_integrity_error, mysql_connection, normalize_database_config
from ...shared.pagination import normalized_page
from .models import PurchaseOrderDraft, PurchaseOrderRecord


class DuplicatePurchaseOrderNumberError(ValueError):
    pass


class PurchaseOrderStore:
    def __init__(self, db_path: str | Path | DatabaseConfig):
        self.database = normalize_database_config(db_path)
        self.db_path = self.database.sqlite_path
        if self.database.backend == "sqlite" and self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @staticmethod
    def mysql_schema() -> str:
        return """
        CREATE TABLE IF NOT EXISTS purchase_orders (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            created_at VARCHAR(64) NOT NULL DEFAULT '',
            updated_at VARCHAR(64) NOT NULL DEFAULT '',
            order_number VARCHAR(255) NOT NULL,
            supplier_id BIGINT UNSIGNED NOT NULL,
            total_amount VARCHAR(64) NOT NULL,
            draft_json LONGTEXT NOT NULL,
            word_filename VARCHAR(512) NOT NULL,
            PRIMARY KEY (id),
            UNIQUE KEY uq_purchase_orders_order_number (order_number),
            KEY idx_purchase_orders_supplier_id (supplier_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """

    def suggest_order_number(self, business_date: str) -> str:
        date_part = business_date.replace("-", "")
        prefix = f"LS{date_part}"
        with self._connect() as conn:
            row = conn.execute(
                "SELECT order_number FROM purchase_orders WHERE order_number LIKE ? ORDER BY order_number DESC LIMIT 1",
                (f"{prefix}___",),
            ).fetchone()
        if row is None:
            return f"{prefix}001"
        return f"{prefix}{int(str(row['order_number'])[-3:]) + 1:03d}"

    def create_order(self, record: PurchaseOrderRecord) -> PurchaseOrderRecord:
        record.draft.validate_and_recalculate()
        with self._connect() as conn:
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO purchase_orders (
                        order_number, supplier_id, total_amount, draft_json, word_filename
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        record.draft.order_number,
                        record.draft.supplier_id,
                        record.draft.total_amount,
                        json.dumps(record.draft.to_dict(), ensure_ascii=False),
                        record.word_filename,
                    ),
                )
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                raise DuplicatePurchaseOrderNumberError("采购订单编号已存在") from exc
            conn.commit()
            saved_id = int(cursor.lastrowid)
        return self.get_order(saved_id)  # type: ignore[return-value]

    def get_order(self, order_id: int | None) -> PurchaseOrderRecord | None:
        if order_id is None:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, created_at, updated_at, order_number, supplier_id, total_amount, draft_json, word_filename
                FROM purchase_orders
                WHERE id = ?
                """,
                (order_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def list_orders(self) -> list[PurchaseOrderRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, updated_at, order_number, supplier_id, total_amount, draft_json, word_filename
                FROM purchase_orders
                ORDER BY id DESC
                """
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def list_orders_page(self, page: int = 1, page_size: int = 50, query: str = "") -> tuple[list[PurchaseOrderRecord], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[str] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            conditions.append("(order_number LIKE ? OR draft_json LIKE ?)")
            params.extend([like, like])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS total FROM purchase_orders {where}", params).fetchone()
            rows = conn.execute(
                f"""
                SELECT id, created_at, updated_at, order_number, supplier_id, total_amount, draft_json, word_filename
                FROM purchase_orders
                {where}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
        return [self._row_to_record(row) for row in rows], int(total_row["total"] if total_row else 0)

    def update_order(self, order_id: int, draft: PurchaseOrderDraft) -> PurchaseOrderRecord:
        existing = self.get_order(order_id)
        if existing is None:
            raise ValueError("采购订单不存在")
        draft.validate_and_recalculate()
        with self._connect() as conn:
            try:
                conn.execute(
                    """
                    UPDATE purchase_orders
                    SET updated_at = datetime('now', 'localtime'),
                        order_number = ?,
                        supplier_id = ?,
                        total_amount = ?,
                        draft_json = ?
                    WHERE id = ?
                    """,
                    (
                        draft.order_number,
                        draft.supplier_id,
                        draft.total_amount,
                        json.dumps(draft.to_dict(), ensure_ascii=False),
                        order_id,
                    ),
                )
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                raise DuplicatePurchaseOrderNumberError("采购订单编号已存在") from exc
            conn.commit()
        return self.get_order(order_id)  # type: ignore[return-value]

    def _init_db(self) -> None:
        with self._connect() as conn:
            if self.database.backend == "mysql":
                conn.execute(self.mysql_schema())
                conn.commit()
                return
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS purchase_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    order_number TEXT NOT NULL UNIQUE,
                    supplier_id INTEGER NOT NULL,
                    total_amount TEXT NOT NULL,
                    draft_json TEXT NOT NULL,
                    word_filename TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_purchase_orders_supplier_id ON purchase_orders (supplier_id)")
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        if self.database.backend == "mysql":
            return mysql_connection(self.database)  # type: ignore[return-value]
        if self.db_path is None:
            raise ValueError("SQLite database path is required")
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _row_to_record(self, row: sqlite3.Row) -> PurchaseOrderRecord:
        draft = PurchaseOrderDraft.from_dict(json.loads(row["draft_json"]))
        draft.validate_and_recalculate()
        return PurchaseOrderRecord(
            id=int(row["id"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            order_number=row["order_number"],
            supplier_id=int(row["supplier_id"]),
            total_amount=row["total_amount"],
            draft=draft,
            word_filename=row["word_filename"],
        )
