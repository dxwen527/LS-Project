from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from ...core.database import DatabaseConfig, is_integrity_error, mysql_connection, normalize_database_config
from ...shared.pagination import normalized_page
from .models import BomComponent, BomRecord, InventoryItem, InventoryMovement, SampleMaterial, SampleRecord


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

    @staticmethod
    def legacy_supplier_ids(suppliers: list[dict[str, Any]]) -> dict[str, int | None]:
        grouped: dict[str, list[int]] = {}
        for supplier in suppliers:
            name = str(supplier.get("company_name", ""))
            supplier_id = int(supplier.get("id") or 0)
            if name and supplier_id:
                grouped.setdefault(name, []).append(supplier_id)
        return {name: ids[0] if len(ids) == 1 else None for name, ids in grouped.items()}

    def migrate_mysql_supplier_ids(self, suppliers: list[dict[str, Any]]) -> None:
        if self.database.backend != "mysql":
            return
        with self._connect() as conn:
            database_row = conn.execute("SELECT DATABASE() AS database_name").fetchone()
            database_name = database_row["database_name"] if database_row else ""
            has_sample_name = self._mysql_column_exists(conn, database_name, "sample_materials", "supplier")
            has_sample_id = self._mysql_column_exists(conn, database_name, "sample_materials", "supplier_id")
            if not has_sample_id:
                conn.execute("ALTER TABLE sample_materials ADD COLUMN supplier_id BIGINT UNSIGNED NULL AFTER supplier_part_number")
            if has_sample_name:
                conn.execute("UPDATE sample_materials SET supplier_id = NULL")
                for supplier_name, supplier_id in self.legacy_supplier_ids(suppliers).items():
                    if supplier_id is not None:
                        conn.execute(
                            "UPDATE sample_materials SET supplier_id = ? WHERE supplier = ?",
                            (supplier_id, supplier_name),
                        )
                conn.execute("ALTER TABLE sample_materials DROP COLUMN supplier")
            if self._mysql_column_exists(conn, database_name, "inventory_items", "supplier_name"):
                conn.execute("ALTER TABLE inventory_items DROP COLUMN supplier_name")
            conn.commit()

    def list_items(self) -> list[InventoryItem]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, name, code, specification, supplier_id, unit, quantity, remark
                FROM inventory_items
                ORDER BY id DESC
                """
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def list_items_page(self, page: int = 1, page_size: int = 50, query: str = "", supplier_ids: list[int] | None = None) -> tuple[list[InventoryItem], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[Any] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            supplier_clause = ""
            if supplier_ids:
                supplier_clause = f" OR supplier_id IN ({', '.join(['?'] * len(supplier_ids))})"
            conditions.append(f"(name LIKE ? OR code LIKE ? OR specification LIKE ? OR remark LIKE ?{supplier_clause})")
            params.extend([like, like, like, like])
            params.extend(supplier_ids or [])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS total FROM inventory_items {where}", params).fetchone()
            rows = conn.execute(
                f"""
                SELECT id, created_at, name, code, specification, supplier_id, unit, quantity, remark
                FROM inventory_items
                {where}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
        return [self._row_to_item(row) for row in rows], int(total_row["total"] if total_row else 0)

    def get_item(self, item_id: int) -> InventoryItem | None:
        with self._connect() as conn:
            row = self._get_item_row(conn, item_id)
        return self._row_to_item(row) if row else None

    def create_item(self, item: InventoryItem) -> InventoryItem:
        item.validate_required()
        opening_quantity = item.quantity
        with self._connect() as conn:
            try:
                if self._has_category_column(conn):
                    cursor = conn.execute(
                        """
                        INSERT INTO inventory_items (
                            category, name, code, specification, supplier_id, unit, quantity, remark
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item.name,
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.unit,
                            "0",
                            item.remark,
                        ),
                    )
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO inventory_items (
                            name, code, specification, supplier_id, unit, quantity, remark
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.unit,
                            "0",
                            item.remark,
                        ),
                    )
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                if "inventory_items.code" in str(exc) or "UNIQUE" in str(exc):
                    raise DuplicateInventoryCodeError("存货编码已存在") from exc
                raise DuplicateInventoryCodeError("存货编码已存在") from exc
            item_id = int(cursor.lastrowid)
            if Decimal(opening_quantity) > 0:
                self._insert_inventory_movement(
                    conn,
                    InventoryMovement(
                        movement_type="入库",
                        item_id=item_id,
                        quantity=opening_quantity,
                        business_date=self._today(conn),
                        operator="系统",
                        remark="新建存货期初数量",
                        business_type="期初入库",
                        source_type="inventory_item",
                        source_id=item_id,
                    ),
                )
            conn.commit()
            row = conn.execute(
                """
                SELECT id, created_at, name, code, specification, supplier_id, unit, quantity, remark
                FROM inventory_items
                WHERE id = ?
                """,
                (item_id,),
            ).fetchone()
        return self._row_to_item(row)

    def update_item(self, item_id: int, item: InventoryItem) -> InventoryItem | None:
        item.validate_required()
        with self._connect() as conn:
            current = self._get_item_row(conn, item_id)
            if current is None:
                return None
            if item.quantity != str(current["quantity"]):
                raise ValueError("存货数量不能直接修改，请使用出入库或盘点功能")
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
                            unit = ?,
                            remark = ?
                        WHERE id = ?
                        """,
                        (
                            item.name,
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.unit,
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
                            unit = ?,
                            remark = ?
                        WHERE id = ?
                        """,
                        (
                            item.name,
                            item.code,
                            item.specification,
                            item.supplier_id,
                            item.unit,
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
                SELECT id, created_at, name, code, specification, supplier_id, unit, quantity, remark
                FROM inventory_items
                WHERE id = ?
                """,
                (item_id,),
            ).fetchone()
        return self._row_to_item(row)

    def delete_item(self, item_id: int) -> bool:
        with self._connect() as conn:
            if self._table_exists(conn, "inventory_count_items"):
                pending = conn.execute(
                    """
                    SELECT COUNT(*) AS count
                    FROM inventory_count_items ci
                    JOIN inventory_counts c ON c.id = ci.count_id
                    WHERE ci.item_id = ? AND c.status IN ('草稿', '盘点中', '已退回', '待审核')
                    """,
                    (item_id,),
                ).fetchone()
                if int(pending["count"] if pending else 0) > 0:
                    raise ValueError("物料存在未完成盘点单，不能删除")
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

    def list_bom_summaries(self, page: int = 1, page_size: int = 50, query: str = "") -> tuple[list[dict], int]:
        page = max(1, page)
        page_size = min(100, max(1, page_size))
        offset = (page - 1) * page_size
        filters = ["inventory_items.name IN ('ZC', 'LCM')"]
        params: list[Any] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            filters.append(
                """
                (
                    bom_records.product_model LIKE ?
                    OR bom_records.remark LIKE ?
                    OR inventory_items.name LIKE ?
                    OR inventory_items.code LIKE ?
                    OR inventory_items.specification LIKE ?
                )
                """
            )
            params.extend([like, like, like, like, like])
        where_sql = " AND ".join(filters)
        with self._connect() as conn:
            total_row = conn.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM bom_records
                JOIN inventory_items ON inventory_items.id = bom_records.parent_item_id
                WHERE {where_sql}
                """,
                params,
            ).fetchone()
            rows = conn.execute(
                f"""
                SELECT bom_records.id,
                       bom_records.parent_item_id,
                       bom_records.product_model,
                       bom_records.remark,
                       bom_records.created_at,
                       bom_records.updated_at,
                       inventory_items.name AS parent_name,
                       inventory_items.code AS parent_code,
                       inventory_items.specification AS parent_specification,
                       inventory_items.unit AS parent_unit,
                       COUNT(direct_components.id) AS component_count
                FROM bom_records
                JOIN inventory_items ON inventory_items.id = bom_records.parent_item_id
                LEFT JOIN bom_components AS direct_components
                    ON direct_components.bom_id = bom_records.id
                    AND direct_components.parent_item_id = bom_records.parent_item_id
                WHERE {where_sql}
                GROUP BY bom_records.id,
                         bom_records.parent_item_id,
                         bom_records.product_model,
                         bom_records.remark,
                         bom_records.created_at,
                         bom_records.updated_at,
                         inventory_items.name,
                         inventory_items.code,
                         inventory_items.specification,
                         inventory_items.unit
                ORDER BY bom_records.updated_at DESC, bom_records.id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
            ids = [int(row["id"]) for row in rows]
            sections_by_bom = self._bom_section_summaries(conn, ids)
        items = []
        for row in rows:
            bom_id = int(row["id"])
            parent_item = {
                "id": row["parent_item_id"],
                "name": row["parent_name"],
                "code": row["parent_code"],
                "specification": row["parent_specification"],
                "unit": row["parent_unit"],
            }
            items.append(
                {
                    "id": bom_id,
                    "parent_item_id": row["parent_item_id"],
                    "parent_item": parent_item,
                    "product_model": row["product_model"],
                    "remark": row["remark"],
                    "sections": sections_by_bom.get(bom_id, []),
                    "component_count": int(row["component_count"] or 0),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                }
            )
        return items, int(total_row["total"] if total_row else 0)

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

    def list_samples(self) -> list[SampleRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, sequence, start_date, customer, size, model, category, quantity,
                       customer_required_date, production_note, created_at, updated_at
                       , sample_status
                FROM sample_records
                ORDER BY updated_at DESC, id DESC
                """
            ).fetchall()
            return [self._row_to_sample(conn, row, str(index)) for index, row in enumerate(rows, start=1)]

    def list_samples_page(
        self,
        page: int = 1,
        page_size: int = 50,
        query: str = "",
        status_filter: str = "",
        supplier_ids: list[int] | None = None,
    ) -> tuple[list[SampleRecord], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[Any] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            supplier_clause = ""
            if supplier_ids:
                supplier_clause = f" OR sm.supplier_id IN ({', '.join(['?'] * len(supplier_ids))})"
            conditions.append(
                """
                (
                    customer LIKE ? OR size LIKE ? OR model LIKE ? OR category LIKE ? OR production_note LIKE ?
                    OR EXISTS (
                        SELECT 1 FROM sample_materials sm
                        WHERE sm.sample_id = sample_records.id
                          AND (
                            sm.material_name LIKE ? OR sm.material_model LIKE ? OR sm.supplier_part_number LIKE ?
                            {supplier_clause}
                          )
                    )
                )
                """.format(supplier_clause=supplier_clause)
            )
            params.extend([like, like, like, like, like])
            params.extend([like, like, like])
            params.extend(supplier_ids or [])
        if status_filter in {"未到齐", "跟进中物料"}:
            conditions.append(
                """
                EXISTS (
                    SELECT 1 FROM sample_materials sm
                    WHERE sm.sample_id = sample_records.id AND sm.delivery_status = ?
                )
                """
            )
            params.append("跟进中")
        elif status_filter == "已到齐":
            conditions.append(
                """
                NOT EXISTS (
                    SELECT 1 FROM sample_materials sm
                    WHERE sm.sample_id = sample_records.id AND sm.delivery_status = ?
                )
                """
            )
            params.append("跟进中")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS total FROM sample_records {where}", params).fetchone()
            rows = conn.execute(
                f"""
                SELECT id, sequence, start_date, customer, size, model, category, quantity,
                       customer_required_date, production_note, created_at, updated_at, sample_status
                FROM sample_records
                {where}
                ORDER BY updated_at DESC, id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
            sequence_offset = offset + 1
            return [self._row_to_sample(conn, row, str(index)) for index, row in enumerate(rows, start=sequence_offset)], int(total_row["total"] if total_row else 0)

    def get_sample(self, sample_id: int) -> SampleRecord | None:
        with self._connect() as conn:
            row = self._get_sample_row(conn, sample_id)
            return self._row_to_sample(conn, row) if row else None

    def create_sample(self, sample: SampleRecord) -> SampleRecord:
        sample.validate_required()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO sample_records (
                    sequence, start_date, customer, size, model, category, quantity,
                    customer_required_date, sample_status, production_note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'), datetime('now', 'localtime'))
                """,
                (
                    "",
                    sample.start_date,
                    sample.customer,
                    sample.size,
                    sample.model,
                    sample.category,
                    sample.quantity,
                    sample.customer_required_date,
                    sample.sample_status,
                    sample.production_note,
                ),
            )
            sample_id = int(cursor.lastrowid)
            self._replace_sample_materials(conn, sample_id, sample.materials)
            conn.commit()
            row = self._get_sample_row(conn, sample_id)
            return self._row_to_sample(conn, row, self._sample_display_sequence(conn, sample_id))

    def update_sample(self, sample_id: int, sample: SampleRecord) -> SampleRecord | None:
        sample.validate_required()
        with self._connect() as conn:
            if self._get_sample_row(conn, sample_id) is None:
                return None
            result = conn.execute(
                """
                UPDATE sample_records
                SET sequence = ?,
                    start_date = ?,
                    customer = ?,
                    size = ?,
                    model = ?,
                    category = ?,
                    quantity = ?,
                    customer_required_date = ?,
                    sample_status = ?,
                    production_note = ?,
                    updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (
                    "",
                    sample.start_date,
                    sample.customer,
                    sample.size,
                    sample.model,
                    sample.category,
                    sample.quantity,
                    sample.customer_required_date,
                    sample.sample_status,
                    sample.production_note,
                    sample_id,
                ),
            )
            if result.rowcount != 1:
                return None
            self._replace_sample_materials(conn, sample_id, sample.materials)
            conn.commit()
            row = self._get_sample_row(conn, sample_id)
            return self._row_to_sample(conn, row, self._sample_display_sequence(conn, sample_id))

    def delete_sample(self, sample_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM sample_materials WHERE sample_id = ?", (sample_id,))
            result = conn.execute("DELETE FROM sample_records WHERE id = ?", (sample_id,))
            conn.commit()
        return result.rowcount == 1

    def list_inventory_movements(self) -> list[InventoryMovement]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, movement_no, movement_type, item_id, item_name, item_code,
                       business_type, source_type, source_id,
                       item_specification, item_unit, quantity, change_quantity,
                       before_quantity, after_quantity, business_date, operator, remark, created_at
                FROM inventory_movements
                ORDER BY id DESC
                """
            ).fetchall()
            return [self._row_to_inventory_movement(row) for row in rows]

    def list_inventory_movements_page(
        self,
        page: int = 1,
        page_size: int = 50,
        query: str = "",
        movement_type: str = "",
        business_date: str = "",
    ) -> tuple[list[InventoryMovement], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[Any] = []
        if movement_type:
            conditions.append("movement_type = ?")
            params.append(movement_type)
        if business_date:
            conditions.append("business_date = ?")
            params.append(business_date)
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            conditions.append("(movement_no LIKE ? OR item_name LIKE ? OR item_code LIKE ? OR item_specification LIKE ? OR operator LIKE ? OR remark LIKE ?)")
            params.extend([like, like, like, like, like, like])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS total FROM inventory_movements {where}", params).fetchone()
            rows = conn.execute(
                f"""
                SELECT id, movement_no, movement_type, item_id, item_name, item_code,
                       business_type, source_type, source_id,
                       item_specification, item_unit, quantity, change_quantity,
                       before_quantity, after_quantity, business_date, operator, remark, created_at
                FROM inventory_movements
                {where}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
            return [self._row_to_inventory_movement(row) for row in rows], int(total_row["total"] if total_row else 0)

    def create_inventory_movement(self, movement: InventoryMovement) -> InventoryMovement:
        movement.validate_required()
        with self._connect() as conn:
            movement_id = self._insert_inventory_movement(conn, movement)
            conn.commit()
            row = self._get_inventory_movement_row(conn, movement_id)
            return self._row_to_inventory_movement(row)

    def _insert_inventory_movement(self, conn: sqlite3.Connection, movement: InventoryMovement) -> int:
        movement.validate_required()
        item = self._get_item_row(conn, movement.item_id, for_update=True)
        if item is None:
            raise ValueError("存货不存在")
        change_quantity, before_quantity, after_quantity = movement.apply_to(str(item["quantity"]))
        conn.execute("UPDATE inventory_items SET quantity = ? WHERE id = ?", (after_quantity, movement.item_id))
        created_at_sql = "CURRENT_TIMESTAMP" if self.database.backend == "mysql" else "datetime('now', 'localtime')"
        cursor = conn.execute(
            f"""
            INSERT INTO inventory_movements (
                movement_no, movement_type, business_type, source_type, source_id,
                item_id, item_name, item_code, item_specification, item_unit,
                quantity, change_quantity, before_quantity, after_quantity,
                business_date, operator, remark, created_at
            ) VALUES ('', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {created_at_sql})
            """,
            (
                movement.movement_type,
                movement.business_type,
                movement.source_type,
                movement.source_id,
                movement.item_id,
                item["name"],
                item["code"],
                item["specification"],
                item["unit"],
                movement.quantity,
                change_quantity,
                before_quantity,
                after_quantity,
                movement.business_date,
                movement.operator,
                movement.remark,
            ),
        )
        movement_id = int(cursor.lastrowid)
        conn.execute("UPDATE inventory_movements SET movement_no = ? WHERE id = ?", (f"IM{movement_id:08d}", movement_id))
        return movement_id

    @staticmethod
    def _today(conn: sqlite3.Connection) -> str:
        return date.today().isoformat()

    def delete_inventory_movement(self, movement_id: int) -> bool:
        with self._connect() as conn:
            movement = self._get_inventory_movement_row(conn, movement_id)
            if movement is None:
                return False
            if movement["source_type"]:
                raise ValueError("系统生成的库存流水不能删除")
            latest = conn.execute("SELECT id FROM inventory_movements ORDER BY id DESC LIMIT 1").fetchone()
            if latest is not None and int(latest["id"]) != movement_id:
                raise ValueError("只能删除最新一条出入库流水")
            item = self._get_item_row(conn, int(movement["item_id"]))
            if item is None:
                raise ValueError("存货不存在")
            current = Decimal(str(item["quantity"]))
            change = Decimal(str(movement["change_quantity"]))
            restored = current - change
            if restored < 0:
                raise ValueError("删除后库存不能为负数")
            conn.execute("UPDATE inventory_items SET quantity = ? WHERE id = ?", (self._format_decimal(restored), int(movement["item_id"])))
            result = conn.execute("DELETE FROM inventory_movements WHERE id = ?", (movement_id,))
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
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sample_records (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        sequence VARCHAR(64) NOT NULL,
                        start_date VARCHAR(64) NOT NULL,
                        customer VARCHAR(255) NOT NULL,
                        size VARCHAR(255) NOT NULL DEFAULT '',
                        model VARCHAR(255) NOT NULL,
                        category VARCHAR(64) NOT NULL,
                        quantity VARCHAR(64) NOT NULL,
                        customer_required_date VARCHAR(64) NOT NULL DEFAULT '',
                        sample_status VARCHAR(64) NOT NULL DEFAULT '跟进中',
                        production_note VARCHAR(1024) NOT NULL DEFAULT '',
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        updated_at VARCHAR(64) NOT NULL DEFAULT '',
                        PRIMARY KEY (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sample_materials (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        sample_id BIGINT UNSIGNED NOT NULL,
                        material_name VARCHAR(64) NOT NULL,
                        material_model VARCHAR(255) NOT NULL DEFAULT '',
                        supplier_part_number VARCHAR(255) NOT NULL DEFAULT '',
                        supplier_id BIGINT UNSIGNED NULL,
                        delivery_status VARCHAR(64) NOT NULL,
                        PRIMARY KEY (id),
                        KEY idx_sample_materials_sample_id (sample_id),
                        CONSTRAINT fk_sample_materials_sample_id FOREIGN KEY (sample_id) REFERENCES sample_records (id) ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS inventory_movements (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        movement_no VARCHAR(64) NOT NULL DEFAULT '',
                        movement_type VARCHAR(64) NOT NULL,
                        business_type VARCHAR(64) NOT NULL DEFAULT '普通收发',
                        source_type VARCHAR(64) NOT NULL DEFAULT '',
                        source_id BIGINT UNSIGNED NULL,
                        item_id BIGINT UNSIGNED NOT NULL,
                        item_name VARCHAR(255) NOT NULL,
                        item_code VARCHAR(255) NOT NULL,
                        item_specification VARCHAR(512) NOT NULL DEFAULT '',
                        item_unit VARCHAR(64) NOT NULL,
                        quantity VARCHAR(64) NOT NULL,
                        change_quantity VARCHAR(64) NOT NULL,
                        before_quantity VARCHAR(64) NOT NULL,
                        after_quantity VARCHAR(64) NOT NULL,
                        business_date VARCHAR(64) NOT NULL,
                        operator VARCHAR(255) NOT NULL DEFAULT '',
                        remark VARCHAR(1024) NOT NULL DEFAULT '',
                        created_at VARCHAR(64) NOT NULL DEFAULT '',
                        PRIMARY KEY (id),
                        KEY idx_inventory_movements_item_id (item_id),
                        KEY idx_inventory_movements_business_date (business_date),
                        CONSTRAINT fk_inventory_movements_item_id FOREIGN KEY (item_id) REFERENCES inventory_items (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                self._ensure_mysql_sample_columns(conn)
                self._ensure_mysql_inventory_movement_columns(conn)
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
                CREATE TABLE IF NOT EXISTS sample_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sequence TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    customer TEXT NOT NULL,
                    size TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL,
                    category TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    customer_required_date TEXT NOT NULL DEFAULT '',
                    sample_status TEXT NOT NULL DEFAULT '跟进中',
                    production_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                );
                CREATE TABLE IF NOT EXISTS sample_materials (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sample_id INTEGER NOT NULL REFERENCES sample_records(id) ON DELETE CASCADE,
                    material_name TEXT NOT NULL,
                    material_model TEXT NOT NULL DEFAULT '',
                    supplier_part_number TEXT NOT NULL DEFAULT '',
                    supplier_id INTEGER,
                    delivery_status TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS inventory_movements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    movement_no TEXT NOT NULL DEFAULT '',
                    movement_type TEXT NOT NULL,
                    business_type TEXT NOT NULL DEFAULT '普通收发',
                    source_type TEXT NOT NULL DEFAULT '',
                    source_id INTEGER,
                    item_id INTEGER NOT NULL REFERENCES inventory_items(id),
                    item_name TEXT NOT NULL,
                    item_code TEXT NOT NULL,
                    item_specification TEXT NOT NULL DEFAULT '',
                    item_unit TEXT NOT NULL,
                    quantity TEXT NOT NULL,
                    change_quantity TEXT NOT NULL,
                    before_quantity TEXT NOT NULL,
                    after_quantity TEXT NOT NULL,
                    business_date TEXT NOT NULL,
                    operator TEXT NOT NULL DEFAULT '',
                    remark TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                );
                """
            )
            self._ensure_sqlite_inventory_movement_columns(conn)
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

    def _table_exists(self, conn: sqlite3.Connection, table_name: str) -> bool:
        if self.database.backend == "mysql":
            row = conn.execute(
                """
                SELECT COUNT(*) AS count FROM information_schema.tables
                WHERE table_schema = DATABASE() AND table_name = ?
                """,
                (table_name,),
            ).fetchone()
            return int(row["count"] if row else 0) > 0
        row = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table_name,)).fetchone()
        return row is not None

    def _mysql_column_exists(self, conn, database_name: str, table_name: str, column_name: str) -> bool:
        row = conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ? AND column_name = ?
            """,
            (database_name, table_name, column_name),
        ).fetchone()
        return int(row["count"] if row else 0) > 0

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

    def _ensure_mysql_sample_columns(self, conn: sqlite3.Connection) -> None:
        database_row = conn.execute("SELECT DATABASE() AS database_name").fetchone()
        database_name = database_row["database_name"] if database_row else ""
        row = conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ? AND column_name = ?
            """,
            (database_name, "sample_records", "sample_status"),
        ).fetchone()
        if int(row["count"] if row else 0) == 0:
            conn.execute("ALTER TABLE sample_records ADD COLUMN sample_status VARCHAR(64) NOT NULL DEFAULT '跟进中' AFTER customer_required_date")

    def _ensure_mysql_inventory_movement_columns(self, conn: sqlite3.Connection) -> None:
        database_row = conn.execute("SELECT DATABASE() AS database_name").fetchone()
        database_name = database_row["database_name"] if database_row else ""
        for column, definition in (
            ("business_type", "VARCHAR(64) NOT NULL DEFAULT '普通收发'"),
            ("source_type", "VARCHAR(64) NOT NULL DEFAULT ''"),
            ("source_id", "BIGINT UNSIGNED NULL"),
        ):
            row = conn.execute(
                """
                SELECT COUNT(*) AS count FROM information_schema.columns
                WHERE table_schema = ? AND table_name = 'inventory_movements' AND column_name = ?
                """,
                (database_name, column),
            ).fetchone()
            if int(row["count"] if row else 0) == 0:
                conn.execute(f"ALTER TABLE inventory_movements ADD COLUMN {column} {definition}")
        index_row = conn.execute(
            """
            SELECT COUNT(*) AS count FROM information_schema.statistics
            WHERE table_schema = ? AND table_name = 'inventory_movements'
              AND index_name = 'uq_inventory_movements_count_source'
            """,
            (database_name,),
        ).fetchone()
        if int(index_row["count"] if index_row else 0) == 0:
            conn.execute(
                "CREATE UNIQUE INDEX uq_inventory_movements_count_source ON inventory_movements (source_type, source_id)"
            )

    def _ensure_sqlite_inventory_movement_columns(self, conn: sqlite3.Connection) -> None:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(inventory_movements)").fetchall()}
        for column, definition in (
            ("business_type", "TEXT NOT NULL DEFAULT '普通收发'"),
            ("source_type", "TEXT NOT NULL DEFAULT ''"),
            ("source_id", "INTEGER"),
        ):
            if column not in columns:
                conn.execute(f"ALTER TABLE inventory_movements ADD COLUMN {column} {definition}")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_inventory_movements_count_source
            ON inventory_movements(source_type, source_id)
            WHERE source_id IS NOT NULL
            """
        )

    def _get_item_row(self, conn: sqlite3.Connection, item_id: int, for_update: bool = False) -> sqlite3.Row | None:
        lock = " FOR UPDATE" if for_update and self.database.backend == "mysql" else ""
        return conn.execute(
            f"""
            SELECT id, created_at, name, code, specification, supplier_id, unit, quantity, remark
            FROM inventory_items
            WHERE id = ?
            {lock}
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

    def _get_sample_row(self, conn: sqlite3.Connection, sample_id: int) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT id, sequence, start_date, customer, size, model, category, quantity,
                   customer_required_date, production_note, created_at, updated_at,
                   sample_status
            FROM sample_records
            WHERE id = ?
            """,
            (sample_id,),
        ).fetchone()

    def _get_inventory_movement_row(self, conn: sqlite3.Connection, movement_id: int):
        return conn.execute(
            """
            SELECT id, movement_no, movement_type, item_id, item_name, item_code,
                   business_type, source_type, source_id,
                   item_specification, item_unit, quantity, change_quantity,
                   before_quantity, after_quantity, business_date, operator, remark, created_at
            FROM inventory_movements
            WHERE id = ?
            """,
            (movement_id,),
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

    def _replace_sample_materials(self, conn: sqlite3.Connection, sample_id: int, materials: list[SampleMaterial]) -> None:
        conn.execute("DELETE FROM sample_materials WHERE sample_id = ?", (sample_id,))
        conn.executemany(
            """
            INSERT INTO sample_materials (
                sample_id, material_name, material_model, supplier_part_number, supplier_id, delivery_status
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    sample_id,
                    item.material_name,
                    item.material_model,
                    item.supplier_part_number,
                    item.supplier_id,
                    item.delivery_status,
                )
                for item in materials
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

    def _bom_section_summaries(self, conn: sqlite3.Connection, bom_ids: list[int]) -> dict[int, list[dict]]:
        if not bom_ids:
            return {}
        placeholders = ", ".join(["?"] * len(bom_ids))
        rows = conn.execute(
            f"""
            SELECT bom_components.bom_id,
                   bom_components.section,
                   bom_components.parent_item_id,
                   inventory_items.name AS parent_name,
                   inventory_items.code AS parent_code,
                   inventory_items.specification AS parent_specification,
                   inventory_items.unit AS parent_unit,
                   MIN(bom_components.id) AS first_component_id
            FROM bom_components
            LEFT JOIN inventory_items ON inventory_items.id = bom_components.parent_item_id
            WHERE bom_components.bom_id IN ({placeholders})
            GROUP BY bom_components.bom_id,
                     bom_components.section,
                     bom_components.parent_item_id,
                     inventory_items.name,
                     inventory_items.code,
                     inventory_items.specification,
                     inventory_items.unit
            ORDER BY first_component_id ASC
            """,
            bom_ids,
        ).fetchall()
        sections_by_bom: dict[int, list[dict]] = {}
        for row in rows:
            bom_id = int(row["bom_id"])
            parent_item = None
            if row["parent_item_id"]:
                parent_item = {
                    "id": row["parent_item_id"],
                    "name": row["parent_name"],
                    "code": row["parent_code"],
                    "specification": row["parent_specification"],
                    "unit": row["parent_unit"],
                }
            sections_by_bom.setdefault(bom_id, []).append(
                {
                    "section": row["section"] or (row["parent_name"] if parent_item else ""),
                    "parent_item_id": row["parent_item_id"],
                    "parent_item": parent_item,
                    "components": [],
                }
            )
        return sections_by_bom

    def _sample_display_sequence(self, conn: sqlite3.Connection, sample_id: int) -> str:
        rows = conn.execute(
            """
            SELECT id
            FROM sample_records
            ORDER BY updated_at DESC, id DESC
            """
        ).fetchall()
        for index, row in enumerate(rows, start=1):
            if int(row["id"]) == sample_id:
                return str(index)
        return ""

    def _row_to_sample(self, conn: sqlite3.Connection, row: sqlite3.Row, sequence: str | None = None) -> SampleRecord:
        return SampleRecord(
            id=row["id"],
            sequence=sequence if sequence is not None else row["sequence"],
            start_date=row["start_date"],
            customer=row["customer"],
            size=row["size"],
            model=row["model"],
            category=row["category"],
            quantity=row["quantity"],
            customer_required_date=row["customer_required_date"],
            sample_status=row["sample_status"],
            production_note=row["production_note"],
            materials=self._list_sample_materials(conn, int(row["id"])),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def _list_sample_materials(self, conn: sqlite3.Connection, sample_id: int) -> list[SampleMaterial]:
        rows = conn.execute(
            """
            SELECT id, sample_id, material_name, material_model, supplier_part_number, supplier_id, delivery_status
            FROM sample_materials
            WHERE sample_id = ?
            ORDER BY id ASC
            """,
            (sample_id,),
        ).fetchall()
        return [
            SampleMaterial(
                id=row["id"],
                sample_id=row["sample_id"],
                material_name=row["material_name"],
                material_model=row["material_model"],
                supplier_part_number=row["supplier_part_number"],
                supplier_id=row["supplier_id"],
                supplier_name="",
                delivery_status=row["delivery_status"],
            )
            for row in rows
        ]

    def _row_to_inventory_movement(self, row) -> InventoryMovement:
        return InventoryMovement(
            id=row["id"],
            movement_no=row["movement_no"],
            movement_type=row["movement_type"],
            business_type=row["business_type"],
            source_type=row["source_type"],
            source_id=row["source_id"],
            item_id=row["item_id"],
            item_name=row["item_name"],
            item_code=row["item_code"],
            item_specification=row["item_specification"],
            item_unit=row["item_unit"],
            quantity=row["quantity"],
            change_quantity=row["change_quantity"],
            before_quantity=row["before_quantity"],
            after_quantity=row["after_quantity"],
            business_date=row["business_date"],
            operator=row["operator"],
            remark=row["remark"],
            created_at=row["created_at"],
        )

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
            supplier_name="",
            unit=row["unit"],
            quantity=row["quantity"],
            remark=row["remark"],
        )
