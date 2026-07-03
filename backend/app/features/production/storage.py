from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

from ...core.database import DatabaseConfig, is_integrity_error, mysql_connection, normalize_database_config
from .models import BomComponent, BomRecord, InventoryItem


class DuplicateInventoryCodeError(ValueError):
    pass


class DuplicateBomError(ValueError):
    pass


ALLOWED_COMPONENTS = {
    "ZC": {"LCM", "OCA", "盖板", "辅料"},
    "LCM": {"FOG", "BL"},
    "FOG": {"COG", "FPC", "硅胶"},
    "COG": {"POG", "IC"},
    "POG": {"LCD", "上POL", "下POL"},
}


class InventoryStore:
    def __init__(self, db_path: str | Path | DatabaseConfig):
        self.database = normalize_database_config(db_path)
        self.db_path = self.database.sqlite_path
        if self.database.backend == "sqlite" and self.db_path is not None:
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

    def get_item(self, item_id: int) -> InventoryItem | None:
        with self._connect() as conn:
            row = self._get_item_row(conn, item_id)
        return self._row_to_item(row) if row else None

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
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                if "inventory_items.code" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicateInventoryCodeError("存货编码已存在") from exc
                raise DuplicateInventoryCodeError("存货编码已存在") from exc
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
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                if "inventory_items.code" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicateInventoryCodeError("存货编码已存在") from exc
                raise DuplicateInventoryCodeError("存货编码已存在") from exc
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

    def list_boms(self) -> list[BomRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT bom_records.id,
                       bom_records.parent_item_id,
                       bom_records.product_model,
                       bom_records.remark,
                       bom_records.created_at,
                       bom_records.updated_at
                FROM bom_records
                JOIN inventory_items ON inventory_items.id = bom_records.parent_item_id
                WHERE inventory_items.name IN ('ZC', 'LCM')
                ORDER BY bom_records.updated_at DESC, bom_records.id DESC
                """
            ).fetchall()
            return [self._row_to_bom(conn, row) for row in rows]

    def get_bom(self, bom_id: int) -> BomRecord | None:
        with self._connect() as conn:
            row = self._get_bom_row(conn, bom_id)
            return self._row_to_bom(conn, row) if row else None

    def create_bom(self, bom: BomRecord) -> BomRecord:
        bom.validate_required()
        with self._connect() as conn:
            self._validate_bom(conn, bom)
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO bom_records (parent_item_id, product_model, remark, created_at, updated_at)
                    VALUES (?, ?, ?, datetime('now', 'localtime'), datetime('now', 'localtime'))
                    """,
                    (bom.parent_item_id, bom.product_model, bom.remark),
                )
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                if "bom_records.parent_item_id" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicateBomError("BOM已存在") from exc
                raise DuplicateBomError("BOM已存在") from exc
            bom_id = int(cursor.lastrowid)
            self._replace_bom_components(conn, bom_id, bom.components)
            conn.commit()
            row = self._get_bom_row(conn, bom_id)
            return self._row_to_bom(conn, row)

    def update_bom(self, bom_id: int, bom: BomRecord) -> BomRecord | None:
        bom.validate_required()
        with self._connect() as conn:
            if self._get_bom_row(conn, bom_id) is None:
                return None
            self._validate_bom(conn, bom)
            try:
                result = conn.execute(
                    """
                    UPDATE bom_records
                    SET parent_item_id = ?, product_model = ?, remark = ?, updated_at = datetime('now', 'localtime')
                    WHERE id = ?
                    """,
                    (bom.parent_item_id, bom.product_model, bom.remark, bom_id),
                )
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                if "bom_records.parent_item_id" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicateBomError("BOM已存在") from exc
                raise DuplicateBomError("BOM已存在") from exc
            if result.rowcount != 1:
                return None
            self._replace_bom_components(conn, bom_id, bom.components)
            conn.commit()
            row = self._get_bom_row(conn, bom_id)
            return self._row_to_bom(conn, row)

    def delete_bom(self, bom_id: int) -> bool:
        with self._connect() as conn:
            result = conn.execute("DELETE FROM bom_records WHERE id = ?", (bom_id,))
            conn.commit()
        return result.rowcount == 1

    def expand_bom(self, bom_id: int, quantity: str) -> list[dict]:
        try:
            root_quantity = Decimal(str(quantity).strip())
        except Exception:
            raise ValueError("展开数量必须是数字") from None
        if root_quantity <= 0:
            raise ValueError("展开数量必须大于0")
        with self._connect() as conn:
            root = self._get_bom_row(conn, bom_id)
            if root is None:
                return []
            expanded: list[dict] = []
            self._expand_components(conn, int(root["id"]), root_quantity, 1, expanded, set())
            return expanded

    def _init_db(self) -> None:
        with self._connect() as conn:
            if self.database.backend == "mysql":
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS inventory_items (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        category VARCHAR(64) NOT NULL,
                        name VARCHAR(255) NOT NULL,
                        code VARCHAR(255) NOT NULL,
                        specification VARCHAR(512) NOT NULL DEFAULT '',
                        supplier_id BIGINT UNSIGNED NOT NULL,
                        supplier_name VARCHAR(255) NOT NULL,
                        unit VARCHAR(64) NOT NULL,
                        quantity VARCHAR(64) NOT NULL,
                        remark VARCHAR(1024) NOT NULL DEFAULT '',
                        PRIMARY KEY (id),
                        UNIQUE KEY uq_inventory_items_code (code)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bom_records (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        parent_item_id BIGINT UNSIGNED NOT NULL,
                        product_model VARCHAR(255) NOT NULL,
                        remark VARCHAR(1024) NOT NULL DEFAULT '',
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        updated_at VARCHAR(64) NOT NULL DEFAULT '',
                        PRIMARY KEY (id),
                        UNIQUE KEY uq_bom_records_parent_model (parent_item_id, product_model),
                        CONSTRAINT fk_bom_records_parent_item_id FOREIGN KEY (parent_item_id) REFERENCES inventory_items (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bom_components (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        bom_id BIGINT UNSIGNED NOT NULL,
                        parent_item_id BIGINT UNSIGNED NOT NULL DEFAULT 0,
                        section VARCHAR(64) NOT NULL DEFAULT '',
                        component_item_id BIGINT UNSIGNED NOT NULL,
                        quantity VARCHAR(64) NOT NULL,
                        loss_rate VARCHAR(64) NOT NULL DEFAULT '0',
                        remark VARCHAR(1024) NOT NULL DEFAULT '',
                        PRIMARY KEY (id),
                        KEY idx_bom_components_bom_id (bom_id),
                        KEY idx_bom_components_parent_item_id (parent_item_id),
                        KEY idx_bom_components_component_item_id (component_item_id),
                        CONSTRAINT fk_bom_components_bom_id FOREIGN KEY (bom_id) REFERENCES bom_records (id) ON DELETE CASCADE,
                        CONSTRAINT fk_bom_components_parent_item_id FOREIGN KEY (parent_item_id) REFERENCES inventory_items (id),
                        CONSTRAINT fk_bom_components_component_item_id FOREIGN KEY (component_item_id) REFERENCES inventory_items (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.commit()
                return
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
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS bom_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    parent_item_id INTEGER NOT NULL REFERENCES inventory_items(id),
                    product_model TEXT NOT NULL,
                    remark TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    UNIQUE(parent_item_id, product_model)
                );
                CREATE TABLE IF NOT EXISTS bom_components (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bom_id INTEGER NOT NULL REFERENCES bom_records(id) ON DELETE CASCADE,
                    parent_item_id INTEGER NOT NULL DEFAULT 0 REFERENCES inventory_items(id),
                    section TEXT NOT NULL DEFAULT '',
                    component_item_id INTEGER NOT NULL REFERENCES inventory_items(id),
                    quantity TEXT NOT NULL,
                    loss_rate TEXT NOT NULL DEFAULT '0',
                    remark TEXT NOT NULL DEFAULT ''
                );
                """
            )
            self._ensure_bom_component_columns(conn)
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        if self.database.backend == "mysql":
            return mysql_connection(self.database)  # type: ignore[return-value]
        if self.db_path is None:
            raise ValueError("SQLite database path is required")
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _has_category_column(self, conn: sqlite3.Connection) -> bool:
        if self.database.backend == "mysql":
            return True
        return any(row["name"] == "category" for row in conn.execute("PRAGMA table_info(inventory_items)").fetchall())

    def _ensure_bom_component_columns(self, conn: sqlite3.Connection) -> None:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(bom_components)").fetchall()}
        if "parent_item_id" not in columns:
            conn.execute("ALTER TABLE bom_components ADD COLUMN parent_item_id INTEGER NOT NULL DEFAULT 0")
        if "section" not in columns:
            conn.execute("ALTER TABLE bom_components ADD COLUMN section TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """
            UPDATE bom_components
            SET parent_item_id = COALESCE((
                SELECT parent_item_id FROM bom_records WHERE bom_records.id = bom_components.bom_id
            ), 0)
            WHERE parent_item_id = 0
            """
        )

    def _get_item_row(self, conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT id, created_at, name, code, specification, supplier_id, supplier_name, unit, quantity, remark
            FROM inventory_items
            WHERE id = ?
            """,
            (item_id,),
        ).fetchone()

    def _get_bom_row(self, conn: sqlite3.Connection, bom_id: int) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT id, parent_item_id, product_model, remark, created_at, updated_at
            FROM bom_records
            WHERE id = ?
            """,
            (bom_id,),
        ).fetchone()

    def _get_bom_for_parent(self, conn: sqlite3.Connection, parent_item_id: int) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT id, parent_item_id, product_model, remark, created_at, updated_at
            FROM bom_records
            WHERE parent_item_id = ?
            ORDER BY updated_at DESC, id DESC
            LIMIT 1
            """,
            (parent_item_id,),
        ).fetchone()

    def _replace_bom_components(self, conn: sqlite3.Connection, bom_id: int, components: list[BomComponent]) -> None:
        conn.execute("DELETE FROM bom_components WHERE bom_id = ?", (bom_id,))
        conn.executemany(
            """
            INSERT INTO bom_components (bom_id, parent_item_id, section, component_item_id, quantity, loss_rate, remark)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (bom_id, item.parent_item_id, item.section, item.component_item_id, item.quantity, item.loss_rate, item.remark)
                for item in components
            ],
        )

    def _validate_bom(self, conn: sqlite3.Connection, bom: BomRecord) -> None:
        root_parent = self._get_item_row(conn, bom.parent_item_id)
        if root_parent is None:
            raise ValueError("父项存货不存在")
        for component in bom.components:
            parent = self._get_item_row(conn, component.parent_item_id or bom.parent_item_id)
            if parent is None:
                raise ValueError("分区父项存货不存在")
            component.parent_item_id = int(parent["id"])
            component.section = component.section or parent["name"]
            child = self._get_item_row(conn, component.component_item_id)
            if child is None:
                raise ValueError("子件存货不存在")
            if child["id"] == parent["id"]:
                raise ValueError("父项不能包含自身")
            allowed = ALLOWED_COMPONENTS.get(parent["name"])
            if allowed is not None and child["name"] not in allowed:
                raise ValueError(f"{parent['name']}不能包含{child['name']}")

    def _row_to_bom(self, conn: sqlite3.Connection, row: sqlite3.Row, include_components: bool = True) -> BomRecord:
        components = self._list_bom_components(conn, int(row["id"])) if include_components else []
        parent = self._get_item_row(conn, int(row["parent_item_id"]))
        return BomRecord(
            id=row["id"],
            parent_item_id=row["parent_item_id"],
            parent_item=self._item_summary(parent) if parent else None,
            product_model=row["product_model"],
            remark=row["remark"],
            components=components,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _list_bom_components(self, conn: sqlite3.Connection, bom_id: int) -> list[BomComponent]:
        rows = conn.execute(
            """
            SELECT id, parent_item_id, section, component_item_id, quantity, loss_rate, remark
            FROM bom_components
            WHERE bom_id = ?
            ORDER BY id ASC
            """,
            (bom_id,),
        ).fetchall()
        components: list[BomComponent] = []
        for row in rows:
            parent = self._get_item_row(conn, int(row["parent_item_id"]))
            item = self._get_item_row(conn, int(row["component_item_id"]))
            components.append(
                BomComponent(
                    id=row["id"],
                    parent_item_id=row["parent_item_id"],
                    parent_item=self._item_summary(parent) if parent else None,
                    section=row["section"] or (parent["name"] if parent else ""),
                    component_item_id=row["component_item_id"],
                    component_item=self._item_summary(item) if item else None,
                    quantity=row["quantity"],
                    loss_rate=row["loss_rate"],
                    remark=row["remark"],
                )
            )
        return components

    def _expand_components(
        self,
        conn: sqlite3.Connection,
        bom_id: int,
        parent_quantity: Decimal,
        level: int,
        expanded: list[dict],
        visiting: set[int],
    ) -> None:
        if bom_id in visiting:
            raise ValueError("BOM存在循环引用")
        visiting.add(bom_id)
        bom_row = self._get_bom_row(conn, bom_id)
        if bom_row is None:
            visiting.remove(bom_id)
            return
        components = self._list_bom_components(conn, bom_id)
        components_by_parent: dict[int, list[BomComponent]] = {}
        for component in components:
            components_by_parent.setdefault(component.parent_item_id, []).append(component)
        self._expand_component_rows(conn, int(bom_row["parent_item_id"]), parent_quantity, level, expanded, visiting, components_by_parent)
        visiting.remove(bom_id)

    def _expand_component_rows(
        self,
        conn: sqlite3.Connection,
        parent_item_id: int,
        parent_quantity: Decimal,
        level: int,
        expanded: list[dict],
        visiting: set[int],
        components_by_parent: dict[int, list[BomComponent]],
    ) -> None:
        for component in components_by_parent.get(parent_item_id, []):
            item = self._get_item_row(conn, component.component_item_id)
            if item is None:
                continue
            gross = parent_quantity * Decimal(component.quantity) * (Decimal("1") + Decimal(component.loss_rate) / Decimal("100"))
            expanded.append(
                {
                    "level": level,
                    "item": self._item_summary(item),
                    "quantity": component.quantity,
                    "loss_rate": component.loss_rate,
                    "gross_quantity": self._format_decimal(gross),
                    "remark": component.remark,
                }
            )
            if component.component_item_id in components_by_parent:
                self._expand_component_rows(conn, component.component_item_id, gross, level + 1, expanded, visiting, components_by_parent)
            else:
                child_bom = self._get_bom_for_parent(conn, component.component_item_id)
                if child_bom is not None:
                    self._expand_components(conn, int(child_bom["id"]), gross, level + 1, expanded, visiting)

    def _item_summary(self, row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "name": row["name"],
            "code": row["code"],
            "specification": row["specification"],
            "unit": row["unit"],
        }

    def _format_decimal(self, value: Decimal) -> str:
        normalized = value.quantize(Decimal("0.0001")).normalize()
        return format(normalized, "f")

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
