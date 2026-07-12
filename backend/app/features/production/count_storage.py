from __future__ import annotations

import sqlite3
from pathlib import Path

from ...core.database import DatabaseConfig, mysql_connection, normalize_database_config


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
        actual_quantity VARCHAR(64) NOT NULL DEFAULT '',
        counted_at VARCHAR(64) NOT NULL DEFAULT '',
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
    actual_quantity TEXT NOT NULL DEFAULT '',
    counted_at TEXT NOT NULL DEFAULT '',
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
    def __init__(self, db_path: str | Path | DatabaseConfig):
        self.database = normalize_database_config(db_path)
        self.db_path = self.database.sqlite_path
        if self.database.backend == "sqlite" and self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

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
