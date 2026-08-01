from __future__ import annotations

import sqlite3
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from ...core.database import DatabaseConfig, mysql_connection, normalize_database_config
from ...shared.pagination import normalized_page
from .count_models import InventoryCountDraft, InventoryCountRecord


MYSQL_COUNT_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS inventory_counts (
        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
        count_no VARCHAR(32) NOT NULL,
        title VARCHAR(255) NOT NULL,
        mode VARCHAR(16) NOT NULL,
        status VARCHAR(16) NOT NULL DEFAULT '草稿',
        version BIGINT UNSIGNED NOT NULL DEFAULT 1,
        categories_json TEXT NOT NULL,
        supplier_ids_json TEXT NOT NULL,
        stock_status VARCHAR(16) NOT NULL DEFAULT 'all',
        keyword VARCHAR(255) NOT NULL DEFAULT '',
        remark VARCHAR(1024) NOT NULL DEFAULT '',
        creator_user_id BIGINT UNSIGNED NOT NULL,
        creator_name VARCHAR(255) NOT NULL,
        assignee_user_id BIGINT UNSIGNED NOT NULL,
        assignee_name VARCHAR(255) NOT NULL,
        created_at VARCHAR(64) NOT NULL,
        started_at VARCHAR(64) NOT NULL DEFAULT '',
        submitted_at VARCHAR(64) NOT NULL DEFAULT '',
        reviewer_user_id BIGINT UNSIGNED NULL,
        reviewer_name VARCHAR(255) NOT NULL DEFAULT '',
        reviewed_at VARCHAR(64) NOT NULL DEFAULT '',
        review_note VARCHAR(1024) NOT NULL DEFAULT '',
        voided_by_user_id BIGINT UNSIGNED NULL,
        voided_by_name VARCHAR(255) NOT NULL DEFAULT '',
        voided_at VARCHAR(64) NOT NULL DEFAULT '',
        void_reason VARCHAR(1024) NOT NULL DEFAULT '',
        PRIMARY KEY (id),
        UNIQUE KEY uq_inventory_counts_count_no (count_no),
        KEY idx_inventory_counts_status_created (status, created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS inventory_count_items (
        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
        count_id BIGINT UNSIGNED NOT NULL,
        item_id BIGINT UNSIGNED NOT NULL,
        item_name VARCHAR(255) NOT NULL,
        item_code VARCHAR(255) NOT NULL,
        item_specification VARCHAR(512) NOT NULL DEFAULT '',
        supplier_id BIGINT UNSIGNED NOT NULL,
        supplier_name VARCHAR(255) NOT NULL,
        item_unit VARCHAR(64) NOT NULL,
        snapshot_quantity VARCHAR(64) NOT NULL,
        snapshot_at VARCHAR(64) NOT NULL,
        snapshot_movement_id BIGINT UNSIGNED NOT NULL DEFAULT 0,
        actual_quantity VARCHAR(64) NOT NULL DEFAULT '',
        counted_at VARCHAR(64) NOT NULL DEFAULT '',
        counted_movement_id BIGINT UNSIGNED NOT NULL DEFAULT 0,
        counted_by_user_id BIGINT UNSIGNED NULL,
        counted_by_name VARCHAR(255) NOT NULL DEFAULT '',
        is_uncounted TINYINT(1) NOT NULL DEFAULT 0,
        uncounted_reason VARCHAR(1024) NOT NULL DEFAULT '',
        count_note VARCHAR(1024) NOT NULL DEFAULT '',
        book_quantity_at_count VARCHAR(64) NOT NULL DEFAULT '',
        difference_quantity VARCHAR(64) NOT NULL DEFAULT '',
        PRIMARY KEY (id),
        UNIQUE KEY uq_inventory_count_items_count_item (count_id, item_id),
        KEY idx_inventory_count_items_item_id (item_id),
        CONSTRAINT fk_inventory_count_items_count_id FOREIGN KEY (count_id) REFERENCES inventory_counts (id) ON DELETE CASCADE,
        CONSTRAINT fk_inventory_count_items_item_id FOREIGN KEY (item_id) REFERENCES inventory_items (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS inventory_count_events (
        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
        count_id BIGINT UNSIGNED NOT NULL,
        event_type VARCHAR(32) NOT NULL,
        from_status VARCHAR(16) NOT NULL DEFAULT '',
        to_status VARCHAR(16) NOT NULL DEFAULT '',
        operator_user_id BIGINT UNSIGNED NOT NULL,
        operator_name VARCHAR(255) NOT NULL,
        note VARCHAR(1024) NOT NULL DEFAULT '',
        created_at VARCHAR(64) NOT NULL,
        PRIMARY KEY (id),
        KEY idx_inventory_count_events_count_id (count_id, id),
        CONSTRAINT fk_inventory_count_events_count_id FOREIGN KEY (count_id) REFERENCES inventory_counts (id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """,
)


SQLITE_COUNT_SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory_counts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    count_no TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '草稿',
    version INTEGER NOT NULL DEFAULT 1,
    categories_json TEXT NOT NULL,
    supplier_ids_json TEXT NOT NULL,
    stock_status TEXT NOT NULL DEFAULT 'all',
    keyword TEXT NOT NULL DEFAULT '',
    remark TEXT NOT NULL DEFAULT '',
    creator_user_id INTEGER NOT NULL,
    creator_name TEXT NOT NULL,
    assignee_user_id INTEGER NOT NULL,
    assignee_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL DEFAULT '',
    reviewer_user_id INTEGER,
    reviewer_name TEXT NOT NULL DEFAULT '',
    reviewed_at TEXT NOT NULL DEFAULT '',
    review_note TEXT NOT NULL DEFAULT '',
    voided_by_user_id INTEGER,
    voided_by_name TEXT NOT NULL DEFAULT '',
    voided_at TEXT NOT NULL DEFAULT '',
    void_reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_inventory_counts_status_created ON inventory_counts(status, created_at);
CREATE TABLE IF NOT EXISTS inventory_count_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    count_id INTEGER NOT NULL REFERENCES inventory_counts(id) ON DELETE CASCADE,
    item_id INTEGER NOT NULL,
    item_name TEXT NOT NULL,
    item_code TEXT NOT NULL,
    item_specification TEXT NOT NULL DEFAULT '',
    supplier_id INTEGER NOT NULL,
    supplier_name TEXT NOT NULL,
    item_unit TEXT NOT NULL,
    snapshot_quantity TEXT NOT NULL,
    snapshot_at TEXT NOT NULL,
    snapshot_movement_id INTEGER NOT NULL DEFAULT 0,
    actual_quantity TEXT NOT NULL DEFAULT '',
    counted_at TEXT NOT NULL DEFAULT '',
    counted_movement_id INTEGER NOT NULL DEFAULT 0,
    counted_by_user_id INTEGER,
    counted_by_name TEXT NOT NULL DEFAULT '',
    is_uncounted INTEGER NOT NULL DEFAULT 0,
    uncounted_reason TEXT NOT NULL DEFAULT '',
    count_note TEXT NOT NULL DEFAULT '',
    book_quantity_at_count TEXT NOT NULL DEFAULT '',
    difference_quantity TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_inventory_count_items_count_item ON inventory_count_items(count_id, item_id);
CREATE INDEX IF NOT EXISTS idx_inventory_count_items_item_id ON inventory_count_items(item_id);
CREATE TABLE IF NOT EXISTS inventory_count_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    count_id INTEGER NOT NULL REFERENCES inventory_counts(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    from_status TEXT NOT NULL DEFAULT '',
    to_status TEXT NOT NULL DEFAULT '',
    operator_user_id INTEGER NOT NULL,
    operator_name TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inventory_count_events_count_id ON inventory_count_events(count_id, id);
"""


class InventoryCountStore:
    def __init__(
        self,
        db_path: str | Path | DatabaseConfig,
        supplier_names: Callable[[], dict[int, str]] | None = None,
    ):
        self.database = normalize_database_config(db_path)
        self.db_path = self.database.sqlite_path
        self._supplier_names = supplier_names or (lambda: {})
        if self.database.backend == "sqlite" and self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def inventory_dashboard(
        self,
        keyword: str = "",
        stock_status: str = "positive",
        categories: list[str] | None = None,
        supplier_ids: list[int] | None = None,
        page: int = 1,
        page_size: int = 50,
        paginate: bool = True,
    ) -> dict[str, Any]:
        if paginate:
            page, page_size, offset = normalized_page(page, page_size)
        else:
            page, page_size, offset = 1, 0, 0
        categories = categories or []
        supplier_ids = supplier_ids or []
        supplier_names = self._supplier_names()
        with self._connect() as conn:
            all_rows = conn.execute("SELECT unit, quantity FROM inventory_items").fetchall()
            totals: dict[str, Decimal] = {}
            positive_item_count = 0
            for row in all_rows:
                quantity = Decimal(str(row["quantity"]))
                if quantity > 0:
                    positive_item_count += 1
                    totals[row["unit"]] = totals.get(row["unit"], Decimal("0")) + quantity

            conditions: list[str] = []
            params: list[Any] = []
            numeric_quantity = "CAST(i.quantity AS DECIMAL(30, 6))" if self.database.backend == "mysql" else "CAST(i.quantity AS REAL)"
            if stock_status == "positive":
                conditions.append(f"{numeric_quantity} > 0")
            elif stock_status == "zero":
                conditions.append(f"{numeric_quantity} = 0")
            elif stock_status != "all":
                raise ValueError("库存状态筛选不在允许范围内")
            if keyword.strip():
                value = f"%{keyword.strip()}%"
                matching_supplier_ids = [
                    supplier_id
                    for supplier_id, name in supplier_names.items()
                    if keyword.strip().lower() in name.lower()
                ]
                supplier_clause = ""
                if matching_supplier_ids:
                    supplier_clause = f" OR i.supplier_id IN ({','.join('?' for _ in matching_supplier_ids)})"
                conditions.append(f"(i.name LIKE ? OR i.code LIKE ? OR i.specification LIKE ?{supplier_clause})")
                params.extend([value, value, value, *matching_supplier_ids])
            if categories:
                conditions.append(f"i.name IN ({','.join('?' for _ in categories)})")
                params.extend(categories)
            if supplier_ids:
                conditions.append(f"i.supplier_id IN ({','.join('?' for _ in supplier_ids)})")
                params.extend(supplier_ids)
            where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            total_row = conn.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM inventory_items i
                {where}
                """,
                params,
            ).fetchone()
            limit_clause = "LIMIT ? OFFSET ?" if paginate else ""
            row_params = [*params, page_size, offset] if paginate else params
            rows = conn.execute(
                f"""
                SELECT i.id, i.name, i.code, i.specification, i.supplier_id,
                       i.unit, i.quantity, i.remark,
                       COALESCE((SELECT MAX(m.created_at) FROM inventory_movements m WHERE m.item_id = i.id), '') AS last_movement_at
                FROM inventory_items i
                {where}
                ORDER BY i.name ASC, i.code ASC
                {limit_clause}
                """,
                row_params,
            ).fetchall()
            pending_row = conn.execute(
                "SELECT COUNT(*) AS count FROM inventory_counts WHERE status IN ('草稿', '盘点中', '已退回', '待审核')"
            ).fetchone()
        items = [dict(row) for row in rows]
        for item in items:
            item["supplier_name"] = supplier_names.get(int(item["supplier_id"]), "")
        return {
            "items": items,
            "total": int(total_row["total"] if total_row else 0),
            "page": page,
            "page_size": page_size or int(total_row["total"] if total_row else 0),
            "summary": {
                "positive_item_count": positive_item_count,
                "totals_by_unit": {unit: self._format_decimal(value) for unit, value in sorted(totals.items())},
                "pending_count_count": int(pending_row["count"] if pending_row else 0),
            },
        }

    def filter_options(self) -> dict[str, Any]:
        supplier_names = self._supplier_names()
        with self._connect() as conn:
            categories = [row["name"] for row in conn.execute("SELECT DISTINCT name FROM inventory_items ORDER BY name").fetchall()]
            supplier_ids = [
                int(row["supplier_id"])
                for row in conn.execute("SELECT DISTINCT supplier_id FROM inventory_items ORDER BY supplier_id").fetchall()
            ]
            suppliers = [
                {"id": supplier_id, "company_name": supplier_names.get(supplier_id, "")}
                for supplier_id in supplier_ids
            ]
            suppliers.sort(key=lambda item: (item["company_name"], item["id"]))
        return {"categories": categories, "suppliers": suppliers}

    def create_count(
        self,
        draft: InventoryCountDraft,
        creator_user_id: int,
        creator_name: str,
        assignee_name: str,
    ) -> InventoryCountRecord:
        draft.validate_required()
        now = self._now()
        prefix = f"PD{now[:10].replace('-', '')}"
        with self._connect() as conn:
            lock_suffix = " FOR UPDATE" if self.database.backend == "mysql" else ""
            row = conn.execute(
                f"SELECT count_no FROM inventory_counts WHERE count_no LIKE ? ORDER BY count_no DESC LIMIT 1{lock_suffix}",
                (f"{prefix}%",),
            ).fetchone()
            sequence = int(str(row["count_no"])[-4:]) + 1 if row else 1
            count_no = f"{prefix}{sequence:04d}"
            cursor = conn.execute(
                """
                INSERT INTO inventory_counts (
                    count_no, title, mode, status, version, categories_json, supplier_ids_json, stock_status, keyword,
                    remark, creator_user_id, creator_name, assignee_user_id, assignee_name, created_at
                ) VALUES (?, ?, ?, '草稿', 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    count_no,
                    draft.title,
                    draft.mode,
                    json.dumps(draft.categories, ensure_ascii=False),
                    json.dumps(draft.supplier_ids),
                    draft.stock_status,
                    draft.keyword,
                    draft.remark,
                    creator_user_id,
                    creator_name,
                    draft.assignee_user_id,
                    assignee_name,
                    now,
                ),
            )
            count_id = int(cursor.lastrowid)
            self._insert_event(conn, count_id, "创建盘点", "", "草稿", creator_user_id, creator_name, "")
            conn.commit()
        record = self.get_count(count_id)
        if record is None:
            raise RuntimeError("盘点单创建失败")
        return record

    def list_counts(self) -> list[InventoryCountRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM inventory_counts ORDER BY created_at DESC, id DESC").fetchall()
            return [self._row_to_count(conn, row, include_detail=False) for row in rows]

    def list_counts_page(self, page: int = 1, page_size: int = 50, query: str = "", status: str = "") -> tuple[list[InventoryCountRecord], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[str] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            conditions.append("(count_no LIKE ? OR title LIKE ? OR creator_name LIKE ? OR assignee_name LIKE ? OR remark LIKE ?)")
            params.extend([like, like, like, like, like])
        if status:
            conditions.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS total FROM inventory_counts {where}", params).fetchone()
            rows = conn.execute(
                f"SELECT * FROM inventory_counts {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                [*params, page_size, offset],
            ).fetchall()
            return [self._row_to_count(conn, row, include_detail=False) for row in rows], int(total_row["total"] if total_row else 0)

    def get_count(self, count_id: int) -> InventoryCountRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM inventory_counts WHERE id = ?", (count_id,)).fetchone()
            return self._row_to_count(conn, row, include_detail=True) if row else None

    def start_count(
        self,
        count_id: int,
        version: int,
        operator_user_id: int,
        operator_name: str,
    ) -> InventoryCountRecord:
        now = self._now()
        supplier_names = self._supplier_names()
        with self._connect() as conn:
            lock_suffix = " FOR UPDATE" if self.database.backend == "mysql" else ""
            count = conn.execute(f"SELECT * FROM inventory_counts WHERE id = ?{lock_suffix}", (count_id,)).fetchone()
            if count is None:
                raise ValueError("盘点单不存在")
            if count["status"] != "草稿":
                raise ValueError("只有草稿盘点单可以开始")
            if int(count["version"]) != version:
                raise ValueError("盘点单已被其他用户更新，请刷新后重试")
            categories = json.loads(count["categories_json"] or "[]")
            supplier_ids = json.loads(count["supplier_ids_json"] or "[]")
            conditions: list[str] = []
            params: list[Any] = []
            if categories:
                conditions.append(f"name IN ({','.join('?' for _ in categories)})")
                params.extend(categories)
            if supplier_ids:
                conditions.append(f"supplier_id IN ({','.join('?' for _ in supplier_ids)})")
                params.extend(supplier_ids)
            if count["keyword"]:
                value = f"%{count['keyword']}%"
                matching_supplier_ids = [
                    supplier_id
                    for supplier_id, name in supplier_names.items()
                    if str(count["keyword"]).lower() in name.lower()
                ]
                supplier_clause = ""
                if matching_supplier_ids:
                    supplier_clause = f" OR supplier_id IN ({','.join('?' for _ in matching_supplier_ids)})"
                conditions.append(f"(name LIKE ? OR code LIKE ? OR specification LIKE ?{supplier_clause})")
                params.extend([value, value, value, *matching_supplier_ids])
            quantity = "CAST(quantity AS DECIMAL(30, 6))" if self.database.backend == "mysql" else "CAST(quantity AS REAL)"
            if count["stock_status"] == "positive":
                conditions.append(f"{quantity} > 0")
            elif count["stock_status"] == "zero":
                conditions.append(f"{quantity} = 0")
            where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            items = conn.execute(
                f"""
                SELECT id, name, code, specification, supplier_id, unit, quantity,
                       COALESCE((SELECT MAX(m.id) FROM inventory_movements m WHERE m.item_id = inventory_items.id), 0) AS snapshot_movement_id
                FROM inventory_items {where} ORDER BY name ASC, code ASC
                """,
                params,
            ).fetchall()
            if not items:
                raise ValueError("盘点范围内没有物料")
            conn.executemany(
                """
                INSERT INTO inventory_count_items (
                    count_id, item_id, item_name, item_code, item_specification,
                    supplier_id, supplier_name, item_unit, snapshot_quantity, snapshot_at
                    , snapshot_movement_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        count_id,
                        row["id"],
                        row["name"],
                        row["code"],
                        row["specification"],
                        row["supplier_id"],
                        supplier_names.get(int(row["supplier_id"]), ""),
                        row["unit"],
                        row["quantity"],
                        now,
                        row["snapshot_movement_id"],
                    )
                    for row in items
                ],
            )
            result = conn.execute(
                "UPDATE inventory_counts SET status = '盘点中', started_at = ?, version = version + 1 WHERE id = ? AND version = ?",
                (now, count_id, version),
            )
            if result.rowcount != 1:
                raise ValueError("盘点单已被其他用户更新，请刷新后重试")
            self._insert_event(conn, count_id, "开始盘点", "草稿", "盘点中", operator_user_id, operator_name, "")
            conn.commit()
        record = self.get_count(count_id)
        if record is None:
            raise RuntimeError("盘点单读取失败")
        return record

    def save_entries(
        self,
        count_id: int,
        version: int,
        operator_user_id: int,
        operator_name: str,
        entries: list,
    ) -> InventoryCountRecord:
        if not entries:
            raise ValueError("请填写盘点明细")
        now = self._now()
        with self._connect() as conn:
            count = self._lock_count(conn, count_id)
            if count is None:
                raise ValueError("盘点单不存在")
            if count["status"] not in ("盘点中", "已退回"):
                raise ValueError("当前状态不能录入盘点数量")
            self._require_version(count, version)
            known = {
                int(row["item_id"]): row
                for row in conn.execute("SELECT id, item_id FROM inventory_count_items WHERE count_id = ?", (count_id,)).fetchall()
            }
            seen: set[int] = set()
            for entry in entries:
                entry.validate_required()
                if entry.item_id in seen:
                    raise ValueError("盘点明细包含重复物料")
                seen.add(entry.item_id)
                if entry.item_id not in known:
                    raise ValueError("盘点物料不在本盘点单范围内")
                movement = conn.execute(
                    "SELECT COALESCE(MAX(id), 0) AS id FROM inventory_movements WHERE item_id = ?",
                    (entry.item_id,),
                ).fetchone()
                counted_movement_id = int(movement["id"] if movement else 0)
                conn.execute(
                    """
                    UPDATE inventory_count_items
                    SET actual_quantity = ?, counted_at = ?, counted_movement_id = ?,
                        counted_by_user_id = ?, counted_by_name = ?, is_uncounted = ?,
                        uncounted_reason = ?, count_note = ?,
                        book_quantity_at_count = '', difference_quantity = ''
                    WHERE count_id = ? AND item_id = ?
                    """,
                    (
                        entry.actual_quantity,
                        now,
                        counted_movement_id,
                        operator_user_id,
                        operator_name,
                        1 if entry.is_uncounted else 0,
                        entry.uncounted_reason,
                        entry.count_note,
                        count_id,
                        entry.item_id,
                    ),
                )
            result = conn.execute(
                "UPDATE inventory_counts SET version = version + 1 WHERE id = ? AND version = ?",
                (count_id, version),
            )
            if result.rowcount != 1:
                raise ValueError("盘点单已被其他用户更新，请刷新后重试")
            conn.commit()
        return self._require_count(count_id)

    def submit_count(
        self,
        count_id: int,
        version: int,
        operator_user_id: int,
        operator_name: str,
    ) -> InventoryCountRecord:
        now = self._now()
        with self._connect() as conn:
            count = self._lock_count(conn, count_id)
            if count is None:
                raise ValueError("盘点单不存在")
            if count["status"] not in ("盘点中", "已退回"):
                raise ValueError("当前状态不能提交审核")
            self._require_version(count, version)
            items = conn.execute("SELECT * FROM inventory_count_items WHERE count_id = ? ORDER BY id", (count_id,)).fetchall()
            if not items or any(bool(row["is_uncounted"]) or row["actual_quantity"] == "" for row in items):
                raise ValueError("仍有未完成盘点的物料，不能提交审核")
            for row in items:
                movements = conn.execute(
                    """
                    SELECT change_quantity FROM inventory_movements
                    WHERE item_id = ? AND id > ? AND id <= ?
                    """,
                    (row["item_id"], row["snapshot_movement_id"], row["counted_movement_id"]),
                ).fetchall()
                period_change = sum((Decimal(str(item["change_quantity"])) for item in movements), Decimal("0"))
                book_quantity = Decimal(str(row["snapshot_quantity"])) + period_change
                difference = Decimal(str(row["actual_quantity"])) - book_quantity
                conn.execute(
                    "UPDATE inventory_count_items SET book_quantity_at_count = ?, difference_quantity = ? WHERE id = ?",
                    (self._format_decimal(book_quantity), self._format_decimal(difference), row["id"]),
                )
            from_status = count["status"]
            result = conn.execute(
                """
                UPDATE inventory_counts SET status = '待审核', submitted_at = ?, version = version + 1
                WHERE id = ? AND version = ?
                """,
                (now, count_id, version),
            )
            if result.rowcount != 1:
                raise ValueError("盘点单已被其他用户更新，请刷新后重试")
            self._insert_event(conn, count_id, "提交审核", from_status, "待审核", operator_user_id, operator_name, "")
            conn.commit()
        return self._require_count(count_id)

    def return_count(
        self,
        count_id: int,
        version: int,
        reviewer_user_id: int,
        reviewer_name: str,
        reason: str,
    ) -> InventoryCountRecord:
        reason = reason.strip()
        if not reason:
            raise ValueError("请填写退回原因")
        with self._connect() as conn:
            count = self._lock_count(conn, count_id)
            if count is None:
                raise ValueError("盘点单不存在")
            if count["status"] != "待审核":
                raise ValueError("只有待审核盘点单可以退回")
            self._require_version(count, version)
            result = conn.execute(
                "UPDATE inventory_counts SET status = '已退回', review_note = ?, version = version + 1 WHERE id = ? AND version = ?",
                (reason, count_id, version),
            )
            if result.rowcount != 1:
                raise ValueError("盘点单已被其他用户更新，请刷新后重试")
            self._insert_event(conn, count_id, "退回重盘", "待审核", "已退回", reviewer_user_id, reviewer_name, reason)
            conn.commit()
        return self._require_count(count_id)

    def approve_count(
        self,
        count_id: int,
        version: int,
        reviewer_user_id: int,
        reviewer_name: str,
        note: str,
    ) -> InventoryCountRecord:
        now = self._now()
        with self._connect() as conn:
            count = self._lock_count(conn, count_id)
            if count is None:
                raise ValueError("盘点单不存在")
            if count["status"] == "已完成":
                return self._row_to_count(conn, count, include_detail=True)
            if count["status"] != "待审核":
                raise ValueError("只有待审核盘点单可以审核")
            self._require_version(count, version)
            counters = {
                int(row["counted_by_user_id"])
                for row in conn.execute(
                    "SELECT DISTINCT counted_by_user_id FROM inventory_count_items WHERE count_id = ? AND counted_by_user_id IS NOT NULL",
                    (count_id,),
                ).fetchall()
            }
            if reviewer_user_id in counters:
                raise ValueError("审核人不能是盘点录入人")
            items = conn.execute("SELECT * FROM inventory_count_items WHERE count_id = ? ORDER BY id", (count_id,)).fetchall()
            for row in items:
                difference = Decimal(str(row["difference_quantity"] or "0"))
                if difference == 0:
                    continue
                item = conn.execute(
                    f"SELECT * FROM inventory_items WHERE id = ?{' FOR UPDATE' if self.database.backend == 'mysql' else ''}",
                    (row["item_id"],),
                ).fetchone()
                if item is None:
                    raise ValueError("盘点物料不存在")
                before = Decimal(str(item["quantity"]))
                after = before + difference
                if after < 0:
                    raise ValueError(f"物料{row['item_code']}应用盘点差异后库存不能为负数")
                conn.execute("UPDATE inventory_items SET quantity = ? WHERE id = ?", (self._format_decimal(after), row["item_id"]))
                movement_type = "入库" if difference > 0 else "出库"
                business_type = "盘盈" if difference > 0 else "盘亏"
                cursor = conn.execute(
                    """
                    INSERT INTO inventory_movements (
                        movement_no, movement_type, business_type, source_type, source_id,
                        item_id, item_name, item_code, item_specification, item_unit,
                        quantity, change_quantity, before_quantity, after_quantity,
                        business_date, operator, remark, created_at
                    ) VALUES ('', ?, ?, 'inventory_count_item', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        movement_type,
                        business_type,
                        row["id"],
                        row["item_id"],
                        row["item_name"],
                        row["item_code"],
                        row["item_specification"],
                        row["item_unit"],
                        self._format_decimal(abs(difference)),
                        self._format_decimal(difference),
                        self._format_decimal(before),
                        self._format_decimal(after),
                        now[:10],
                        reviewer_name,
                        f"盘点单{count['count_no']}审核调整",
                        now,
                    ),
                )
                movement_id = int(cursor.lastrowid)
                conn.execute("UPDATE inventory_movements SET movement_no = ? WHERE id = ?", (f"IM{movement_id:08d}", movement_id))
            result = conn.execute(
                """
                UPDATE inventory_counts
                SET status = '已完成', reviewer_user_id = ?, reviewer_name = ?, reviewed_at = ?,
                    review_note = ?, version = version + 1
                WHERE id = ? AND version = ?
                """,
                (reviewer_user_id, reviewer_name, now, note.strip(), count_id, version),
            )
            if result.rowcount != 1:
                raise ValueError("盘点单已被其他用户更新，请刷新后重试")
            self._insert_event(conn, count_id, "审核通过", "待审核", "已完成", reviewer_user_id, reviewer_name, note.strip())
            conn.commit()
        return self._require_count(count_id)

    def void_count(
        self,
        count_id: int,
        version: int,
        operator_user_id: int,
        operator_name: str,
        reason: str,
    ) -> InventoryCountRecord:
        reason = reason.strip()
        if not reason:
            raise ValueError("请填写作废原因")
        now = self._now()
        with self._connect() as conn:
            count = self._lock_count(conn, count_id)
            if count is None:
                raise ValueError("盘点单不存在")
            if count["status"] not in ("草稿", "盘点中", "已退回"):
                raise ValueError("当前状态不能作废")
            self._require_version(count, version)
            result = conn.execute(
                """
                UPDATE inventory_counts
                SET status = '已作废', voided_by_user_id = ?, voided_by_name = ?,
                    voided_at = ?, void_reason = ?, version = version + 1
                WHERE id = ? AND version = ?
                """,
                (operator_user_id, operator_name, now, reason, count_id, version),
            )
            if result.rowcount != 1:
                raise ValueError("盘点单已被其他用户更新，请刷新后重试")
            self._insert_event(conn, count_id, "作废盘点", count["status"], "已作废", operator_user_id, operator_name, reason)
            conn.commit()
        return self._require_count(count_id)

    def _lock_count(self, conn, count_id: int):
        suffix = " FOR UPDATE" if self.database.backend == "mysql" else ""
        return conn.execute(f"SELECT * FROM inventory_counts WHERE id = ?{suffix}", (count_id,)).fetchone()

    @staticmethod
    def _require_version(count, version: int) -> None:
        if int(count["version"]) != int(version):
            raise ValueError("盘点单已被其他用户更新，请刷新后重试")

    def _require_count(self, count_id: int) -> InventoryCountRecord:
        record = self.get_count(count_id)
        if record is None:
            raise ValueError("盘点单不存在")
        return record

    def _row_to_count(self, conn, row, include_detail: bool) -> InventoryCountRecord:
        items: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        if include_detail:
            items = [dict(item) for item in conn.execute("SELECT * FROM inventory_count_items WHERE count_id = ? ORDER BY item_name, item_code", (row["id"],)).fetchall()]
            events = [dict(event) for event in conn.execute("SELECT * FROM inventory_count_events WHERE count_id = ? ORDER BY id", (row["id"],)).fetchall()]
        return InventoryCountRecord(
            id=int(row["id"]),
            count_no=row["count_no"],
            title=row["title"],
            mode=row["mode"],
            status=row["status"],
            version=int(row["version"]),
            categories=json.loads(row["categories_json"] or "[]"),
            supplier_ids=json.loads(row["supplier_ids_json"] or "[]"),
            stock_status=row["stock_status"],
            keyword=row["keyword"],
            remark=row["remark"],
            creator_user_id=int(row["creator_user_id"]),
            creator_name=row["creator_name"],
            assignee_user_id=int(row["assignee_user_id"]),
            assignee_name=row["assignee_name"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            submitted_at=row["submitted_at"],
            reviewer_user_id=row["reviewer_user_id"],
            reviewer_name=row["reviewer_name"],
            reviewed_at=row["reviewed_at"],
            review_note=row["review_note"],
            voided_by_user_id=row["voided_by_user_id"],
            voided_by_name=row["voided_by_name"],
            voided_at=row["voided_at"],
            void_reason=row["void_reason"],
            items=items,
            events=events,
        )

    def _insert_event(
        self,
        conn,
        count_id: int,
        event_type: str,
        from_status: str,
        to_status: str,
        operator_user_id: int,
        operator_name: str,
        note: str,
    ) -> None:
        conn.execute(
            """
            INSERT INTO inventory_count_events (
                count_id, event_type, from_status, to_status, operator_user_id, operator_name, note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (count_id, event_type, from_status, to_status, operator_user_id, operator_name, note, self._now()),
        )

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    @staticmethod
    def _format_decimal(value: Decimal) -> str:
        return format(value.normalize(), "f")

    def _connect(self):
        if self.database.backend == "mysql":
            return mysql_connection(self.database)
        if self.db_path is None:
            raise ValueError("SQLite test database path is required")
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            if self.database.backend == "mysql":
                for statement in MYSQL_COUNT_SCHEMA:
                    conn.execute(statement)
            else:
                conn.executescript(SQLITE_COUNT_SCHEMA)
            conn.commit()
