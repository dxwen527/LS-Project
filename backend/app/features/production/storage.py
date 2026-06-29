from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import InventoryItem


class DuplicateInventoryCodeError(ValueError):
    pass


class InventoryStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def list_items(self) -> list[InventoryItem]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, name, code, specification, supplier_id, supplier_name, unit, quantity, remark
                FROM inventory_items
                ORDER BY id DESC
                """
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def create_item(self, item: InventoryItem) -> InventoryItem:
        item.validate_required()
        with self._connect() as conn:
            try:
                if self._has_category_column(conn):
                    cursor = conn.execute(
                        """
                        INSERT INTO inventory_items (
                            category, name, code, specification, supplier_id, supplier_name, unit, quantity, remark
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item.name,
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.supplier_name,
                            item.unit,
                            item.quantity,
                            item.remark,
                        ),
                    )
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO inventory_items (
                            name, code, specification, supplier_id, supplier_name, unit, quantity, remark
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.supplier_name,
                            item.unit,
                            item.quantity,
                            item.remark,
                        ),
                    )
            except sqlite3.IntegrityError as exc:
                if "inventory_items.code" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicateInventoryCodeError("存货编码已存在") from exc
                raise
            conn.commit()
            row = conn.execute(
                """
                SELECT id, created_at, name, code, specification, supplier_id, supplier_name, unit, quantity, remark
                FROM inventory_items
                WHERE id = ?
                """,
                (int(cursor.lastrowid),),
            ).fetchone()
        return self._row_to_item(row)

    def update_item(self, item_id: int, item: InventoryItem) -> InventoryItem | None:
        item.validate_required()
        with self._connect() as conn:
            try:
                if self._has_category_column(conn):
                    result = conn.execute(
                        """
                        UPDATE inventory_items
                        SET category = ?,
                            name = ?,
                            code = ?,
                            specification = ?,
                            supplier_id = ?,
                            supplier_name = ?,
                            unit = ?,
                            quantity = ?,
                            remark = ?
                        WHERE id = ?
                        """,
                        (
                            item.name,
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.supplier_name,
                            item.unit,
                            item.quantity,
                            item.remark,
                            item_id,
                        ),
                    )
                else:
                    result = conn.execute(
                        """
                        UPDATE inventory_items
                        SET name = ?,
                            code = ?,
                            specification = ?,
                            supplier_id = ?,
                            supplier_name = ?,
                            unit = ?,
                            quantity = ?,
                            remark = ?
                        WHERE id = ?
                        """,
                        (
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.supplier_name,
                            item.unit,
                            item.quantity,
                            item.remark,
                            item_id,
                        ),
                    )
            except sqlite3.IntegrityError as exc:
                if "inventory_items.code" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicateInventoryCodeError("存货编码已存在") from exc
                raise
            if result.rowcount != 1:
                return None
            conn.commit()
            row = conn.execute(
                """
                SELECT id, created_at, name, code, specification, supplier_id, supplier_name, unit, quantity, remark
                FROM inventory_items
                WHERE id = ?
                """,
                (item_id,),
            ).fetchone()
        return self._row_to_item(row)

    def delete_item(self, item_id: int) -> bool:
        with self._connect() as conn:
            result = conn.execute("DELETE FROM inventory_items WHERE id = ?", (item_id,))
            conn.commit()
        return result.rowcount == 1

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS inventory_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    name TEXT NOT NULL,
                    code TEXT NOT NULL UNIQUE,
                    specification TEXT NOT NULL DEFAULT '',
                    supplier_id INTEGER NOT NULL,
                    supplier_name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    remark TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _has_category_column(self, conn: sqlite3.Connection) -> bool:
        return any(row["name"] == "category" for row in conn.execute("PRAGMA table_info(inventory_items)").fetchall())

    def _row_to_item(self, row: sqlite3.Row) -> InventoryItem:
        return InventoryItem(
            id=row["id"],
            created_at=row["created_at"],
            name=row["name"],
            code=row["code"],
            specification=row["specification"],
            supplier_id=row["supplier_id"],
            supplier_name=row["supplier_name"],
            unit=row["unit"],
            quantity=row["quantity"],
            remark=row["remark"],
        )
