from __future__ import annotations

import sqlite3
from pathlib import Path

from ...core.database import DatabaseConfig, mysql_connection, normalize_database_config
from ...shared.pagination import normalized_page
from .models import Supplier


class SupplierStore:
    def __init__(self, db_path: str | Path | DatabaseConfig):
        self.database = normalize_database_config(db_path)
        self.db_path = self.database.sqlite_path
        if self.database.backend == "sqlite" and self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def list_suppliers(self) -> list[Supplier]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, company_name, contact_name, phone, address, tax_number, account_number, bank_branch
                FROM suppliers
                ORDER BY id DESC
                """
            ).fetchall()
        return [self._row_to_supplier(row) for row in rows]

    def list_suppliers_page(self, page: int = 1, page_size: int = 50, query: str = "") -> tuple[list[Supplier], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[str] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            conditions.append(
                "(company_name LIKE ? OR contact_name LIKE ? OR phone LIKE ? OR address LIKE ? OR tax_number LIKE ? OR account_number LIKE ? OR bank_branch LIKE ?)"
            )
            params.extend([like, like, like, like, like, like, like])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS total FROM suppliers {where}", params).fetchone()
            rows = conn.execute(
                f"""
                SELECT id, created_at, company_name, contact_name, phone, address, tax_number, account_number, bank_branch
                FROM suppliers
                {where}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
        return [self._row_to_supplier(row) for row in rows], int(total_row["total"] if total_row else 0)

    def create_supplier(self, supplier: Supplier) -> Supplier:
        supplier.validate_required()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO suppliers (
                    company_name, contact_name, phone, address, tax_number, account_number, bank_branch
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    supplier.company_name,
                    supplier.contact_name,
                    supplier.phone,
                    supplier.address,
                    supplier.tax_number,
                    supplier.account_number,
                    supplier.bank_branch,
                ),
            )
            conn.commit()
            row = conn.execute(
                """
                SELECT id, created_at, company_name, contact_name, phone, address, tax_number, account_number, bank_branch
                FROM suppliers
                WHERE id = ?
                """,
                (int(cursor.lastrowid),),
            ).fetchone()
        return self._row_to_supplier(row)

    def get_supplier(self, supplier_id: int) -> Supplier | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, created_at, company_name, contact_name, phone, address, tax_number, account_number, bank_branch
                FROM suppliers
                WHERE id = ?
                """,
                (supplier_id,),
            ).fetchone()
        return self._row_to_supplier(row) if row else None

    def names_by_ids(self, supplier_ids: set[int]) -> dict[int, str]:
        ids = sorted({int(value) for value in supplier_ids if int(value) > 0})
        if not ids:
            return {}
        placeholders = ",".join("?" for _ in ids)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT id, company_name FROM suppliers WHERE id IN ({placeholders})",
                ids,
            ).fetchall()
        return {int(row["id"]): str(row["company_name"]) for row in rows}

    def update_supplier(self, supplier_id: int, supplier: Supplier) -> Supplier | None:
        supplier.validate_required()
        with self._connect() as conn:
            result = conn.execute(
                """
                UPDATE suppliers
                SET company_name = ?,
                    contact_name = ?,
                    phone = ?,
                    address = ?,
                    tax_number = ?,
                    account_number = ?,
                    bank_branch = ?
                WHERE id = ?
                """,
                (
                    supplier.company_name,
                    supplier.contact_name,
                    supplier.phone,
                    supplier.address,
                    supplier.tax_number,
                    supplier.account_number,
                    supplier.bank_branch,
                    supplier_id,
                ),
            )
            if result.rowcount != 1:
                return None
            conn.commit()
            row = conn.execute(
                """
                SELECT id, created_at, company_name, contact_name, phone, address, tax_number, account_number, bank_branch
                FROM suppliers
                WHERE id = ?
                """,
                (supplier_id,),
            ).fetchone()
        return self._row_to_supplier(row)

    def delete_supplier(self, supplier_id: int) -> bool:
        with self._connect() as conn:
            result = conn.execute("DELETE FROM suppliers WHERE id = ?", (supplier_id,))
            conn.commit()
        return result.rowcount == 1

    def _init_db(self) -> None:
        with self._connect() as conn:
            if self.database.backend == "mysql":
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS suppliers (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        company_name VARCHAR(255) NOT NULL,
                        contact_name VARCHAR(255) NOT NULL,
                        phone VARCHAR(64) NOT NULL,
                        address VARCHAR(512) NOT NULL,
                        tax_number VARCHAR(128) NOT NULL DEFAULT '',
                        account_number VARCHAR(128) NOT NULL DEFAULT '',
                        bank_branch VARCHAR(255) NOT NULL DEFAULT '',
                        PRIMARY KEY (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.commit()
                return
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS suppliers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    company_name TEXT NOT NULL,
                    contact_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    address TEXT NOT NULL,
                    tax_number TEXT NOT NULL DEFAULT '',
                    account_number TEXT NOT NULL DEFAULT '',
                    bank_branch TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        if self.database.backend == "mysql":
            return mysql_connection(self.database)  # type: ignore[return-value]
        if self.db_path is None:
            raise ValueError("SQLite database path is required")
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _row_to_supplier(self, row: sqlite3.Row) -> Supplier:
        return Supplier(
            id=row["id"],
            created_at=row["created_at"],
            company_name=row["company_name"],
            contact_name=row["contact_name"],
            phone=row["phone"],
            address=row["address"],
            tax_number=row["tax_number"],
            account_number=row["account_number"],
            bank_branch=row["bank_branch"],
        )
