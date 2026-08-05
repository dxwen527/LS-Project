from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ...core.database import DatabaseConfig, is_integrity_error, mysql_connection, normalize_database_config
from ...shared.pagination import normalized_page


PERMISSION_CATALOG = [
    {"codename": "nav_contract_new", "name": "新建加工单", "kind": "menu", "group": "合同管理"},
    {"codename": "nav_contract_history", "name": "历史加工单", "kind": "menu", "group": "合同管理"},
    {"codename": "nav_purchase_orders", "name": "物料采购", "kind": "menu", "group": "采购管理"},
    {"codename": "nav_reconciliation", "name": "供应商管理", "kind": "menu", "group": "采购管理"},
    {"codename": "nav_production_inventory", "name": "存货明细", "kind": "menu", "group": "生产管理"},
    {"codename": "nav_production_bom", "name": "BOM管理", "kind": "menu", "group": "生产管理"},
    {"codename": "nav_production_samples", "name": "样品登记", "kind": "menu", "group": "生产管理"},
    {"codename": "nav_production_movements", "name": "出入库管理", "kind": "menu", "group": "生产管理"},
    {"codename": "nav_production_inventory_count", "name": "库存盘点", "kind": "menu", "group": "生产管理"},
    {"codename": "nav_production_finished_goods", "name": "成品流转记录", "kind": "menu", "group": "生产管理"},
    {"codename": "nav_accounts_users", "name": "用户管理", "kind": "menu", "group": "账号管理"},
    {"codename": "nav_accounts_roles", "name": "角色管理", "kind": "menu", "group": "账号管理"},
    {"codename": "nav_accounts_permissions", "name": "权限管理", "kind": "menu", "group": "账号管理"},
    {"codename": "action_users_save", "name": "新增和编辑用户", "kind": "action", "group": "用户管理"},
    {"codename": "action_users_delete", "name": "删除用户", "kind": "action", "group": "用户管理"},
    {"codename": "action_users_reset_password", "name": "重置密码", "kind": "action", "group": "用户管理"},
    {"codename": "action_roles_save", "name": "新增和编辑角色", "kind": "action", "group": "角色管理"},
    {"codename": "action_roles_delete", "name": "删除角色", "kind": "action", "group": "角色管理"},
    {"codename": "action_permissions_save", "name": "保存权限设置", "kind": "action", "group": "权限管理"},
    {"codename": "action_purchase_order_save", "name": "保存物料采购单", "kind": "action", "group": "物料采购"},
    {"codename": "action_contract_view_customer", "name": "查看客户名称", "kind": "action", "group": "历史加工单"},
    {"codename": "action_contract_view_amount", "name": "查看合计金额", "kind": "action", "group": "历史加工单"},
    {"codename": "action_inventory_save", "name": "新增和编辑存货", "kind": "action", "group": "存货明细"},
    {"codename": "action_inventory_delete", "name": "删除存货", "kind": "action", "group": "存货明细"},
    {"codename": "action_bom_save", "name": "新增和编辑BOM", "kind": "action", "group": "BOM管理"},
    {"codename": "action_bom_delete", "name": "删除BOM", "kind": "action", "group": "BOM管理"},
    {"codename": "action_sample_save", "name": "新增和编辑样品登记", "kind": "action", "group": "样品登记"},
    {"codename": "action_sample_delete", "name": "删除样品登记", "kind": "action", "group": "样品登记"},
    {"codename": "action_inventory_movement_save", "name": "新增出入库流水", "kind": "action", "group": "出入库管理"},
    {"codename": "action_inventory_movement_delete", "name": "删除出入库流水", "kind": "action", "group": "出入库管理"},
    {"codename": "action_inventory_count_create", "name": "创建、开始和作废盘点单", "kind": "action", "group": "库存盘点"},
    {"codename": "action_inventory_count_entry", "name": "录入和导入盘点数量", "kind": "action", "group": "库存盘点"},
    {"codename": "action_inventory_count_submit", "name": "提交盘点审核", "kind": "action", "group": "库存盘点"},
    {"codename": "action_inventory_count_review", "name": "退回和审核盘点单", "kind": "action", "group": "库存盘点"},
    {"codename": "action_inventory_count_export", "name": "导出库存和盘点结果", "kind": "action", "group": "库存盘点"},
    {"codename": "action_finished_goods_save", "name": "新增和编辑成品流转记录", "kind": "action", "group": "成品流转记录"},
    {"codename": "action_finished_goods_confirm", "name": "确认成品流转记录", "kind": "action", "group": "成品流转记录"},
    {"codename": "action_finished_goods_void", "name": "作废成品流转记录", "kind": "action", "group": "成品流转记录"},
    {"codename": "action_finished_goods_delete", "name": "删除草稿成品流转记录", "kind": "action", "group": "成品流转记录"},
    {"codename": "action_finished_goods_attachment", "name": "管理成品流转附件", "kind": "action", "group": "成品流转记录"},
    {"codename": "action_finished_goods_export", "name": "导出成品流转记录", "kind": "action", "group": "成品流转记录"},
]

ALL_PERMISSION_CODES = [item["codename"] for item in PERMISSION_CATALOG]
SESSION_DURATION = timedelta(days=7)
SESSION_MAX_AGE_SECONDS = int(SESSION_DURATION.total_seconds())


class AccountStore:
    def __init__(self, db_path: str | Path | DatabaseConfig, initial_admin_password: str = ""):
        self.database = normalize_database_config(db_path)
        self.db_path = self.database.sqlite_path
        if self.database.backend == "sqlite" and self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db(initial_admin_password)

    def _connect(self) -> sqlite3.Connection:
        if self.database.backend == "mysql":
            return mysql_connection(self.database)  # type: ignore[return-value]
        if self.db_path is None:
            raise ValueError("SQLite database path is required")
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _init_db(self, initial_admin_password: str) -> None:
        with self._connect() as connection:
            if self.database.backend == "mysql":
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS roles (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        name VARCHAR(255) NOT NULL,
                        is_active TINYINT(1) NOT NULL DEFAULT 1,
                        created_at VARCHAR(64) NOT NULL,
                        PRIMARY KEY (id),
                        UNIQUE KEY uq_roles_name (name)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                        username VARCHAR(255) NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        name VARCHAR(255) NOT NULL,
                        phone VARCHAR(64) NOT NULL DEFAULT '',
                        email VARCHAR(255) NOT NULL DEFAULT '',
                        role_id BIGINT UNSIGNED NOT NULL,
                        is_active TINYINT(1) NOT NULL DEFAULT 1,
                        is_superuser TINYINT(1) NOT NULL DEFAULT 0,
                        created_at VARCHAR(64) NOT NULL,
                        PRIMARY KEY (id),
                        UNIQUE KEY uq_users_username (username),
                        KEY idx_users_role_id (role_id),
                        CONSTRAINT fk_users_role_id FOREIGN KEY (role_id) REFERENCES roles (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS role_permissions (
                        role_id BIGINT UNSIGNED NOT NULL,
                        codename VARCHAR(255) NOT NULL,
                        PRIMARY KEY (role_id, codename),
                        CONSTRAINT fk_role_permissions_role_id
                            FOREIGN KEY (role_id) REFERENCES roles (id) ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        token_hash VARCHAR(64) NOT NULL,
                        user_id BIGINT UNSIGNED NOT NULL,
                        expires_at VARCHAR(64) NOT NULL,
                        PRIMARY KEY (token_hash),
                        KEY idx_sessions_user_id (user_id),
                        CONSTRAINT fk_sessions_user_id FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
                    """
                )
            else:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS roles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL UNIQUE,
                        is_active INTEGER NOT NULL DEFAULT 1,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT NOT NULL UNIQUE,
                        password_hash TEXT NOT NULL,
                        name TEXT NOT NULL,
                        phone TEXT NOT NULL DEFAULT '',
                        email TEXT NOT NULL DEFAULT '',
                        role_id INTEGER NOT NULL REFERENCES roles(id),
                        is_active INTEGER NOT NULL DEFAULT 1,
                        is_superuser INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS role_permissions (
                        role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                        codename TEXT NOT NULL,
                        PRIMARY KEY (role_id, codename)
                    );
                    CREATE TABLE IF NOT EXISTS sessions (
                        token_hash TEXT PRIMARY KEY,
                        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        expires_at TEXT NOT NULL
                    );
                    """
                )
            role = connection.execute("SELECT id FROM roles WHERE name = '管理员'").fetchone()
            if role is None:
                now = _now()
                cursor = connection.execute("INSERT INTO roles (name, is_active, created_at) VALUES (?, ?, ?)", ("管理员", 1, now))
                role_id = int(cursor.lastrowid)
                connection.executemany(
                    "INSERT INTO role_permissions (role_id, codename) VALUES (?, ?)",
                    [(role_id, code) for code in ALL_PERMISSION_CODES],
                )
            else:
                role_id = int(role["id"])
            admin = connection.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
            if admin is None:
                if not initial_admin_password:
                    raise RuntimeError("首次启动必须设置 INITIAL_ADMIN_PASSWORD 以创建 admin 账号。已有 admin 账号的数据库无需继续设置。")
                connection.execute(
                    """INSERT INTO users
                    (username, password_hash, name, phone, email, role_id, is_active, is_superuser, created_at)
                    VALUES (?, ?, ?, '', '', ?, 1, 1, ?)""",
                    ("admin", _hash_password(initial_admin_password), "系统管理员", role_id, _now()),
                )

    def authenticate(self, username: str, password: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None or not row["is_active"] or not _verify_password(password, row["password_hash"]):
            return None
        return self._public_user(row)

    def create_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._connect() as connection:
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (_now(),))
            connection.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (_token_hash(token), user_id, (_utc_now() + SESSION_DURATION).isoformat()),
            )
        return token

    def end_session(self, token: str | None) -> None:
        if not token:
            return
        with self._connect() as connection:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    def current_user(self, token: str | None) -> dict[str, Any] | None:
        if not token:
            return None
        with self._connect() as connection:
            row = connection.execute(
                """SELECT users.* FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
                (_token_hash(token), _now()),
            ).fetchone()
        if row is None or not row["is_active"]:
            return None
        return self._public_user(row)

    def list_users(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM users ORDER BY id DESC").fetchall()
        return [self._public_user(row) for row in rows]

    def list_users_page(self, page: int = 1, page_size: int = 50, query: str = "") -> tuple[list[dict[str, Any]], int]:
        page, page_size, offset = normalized_page(page, page_size)
        conditions: list[str] = []
        params: list[str] = []
        keyword = query.strip()
        if keyword:
            like = f"%{keyword}%"
            conditions.append("(username LIKE ? OR name LIKE ? OR phone LIKE ? OR email LIKE ?)")
            params.extend([like, like, like, like])
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as connection:
            total_row = connection.execute(f"SELECT COUNT(*) AS total FROM users {where}", params).fetchone()
            rows = connection.execute(
                f"SELECT * FROM users {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                [*params, page_size, offset],
            ).fetchall()
        return [self._public_user(row) for row in rows], int(total_row["total"] if total_row else 0)

    def list_active_user_summaries(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, username, name FROM users WHERE is_active = 1 ORDER BY name ASC, id ASC"
            ).fetchall()
        return [{"id": int(row["id"]), "username": row["username"], "name": row["name"]} for row in rows]

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._public_user(row) if row else None

    def create_user(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_role(payload["role_id"])
        with self._connect() as connection:
            try:
                cursor = connection.execute(
                    """INSERT INTO users
                    (username, password_hash, name, phone, email, role_id, is_active, is_superuser, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)""",
                    (
                        payload["username"], _hash_password(payload["password"]), payload["name"],
                        payload.get("phone", ""), payload.get("email", ""), payload["role_id"],
                        int(payload.get("is_active", True)), _now(),
                    ),
                )
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                raise ValueError("用户名已存在") from exc
        return self.get_user(int(cursor.lastrowid))  # type: ignore[return-value]

    def update_user(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_user(user_id)
        if existing is None:
            return None
        if "role_id" in payload:
            self._require_role(payload["role_id"])
        allowed = {"username", "name", "phone", "email", "role_id", "is_active"}
        updates = {key: value for key, value in payload.items() if key in allowed and value is not None}
        if not updates:
            return existing
        columns = ", ".join(f"{key} = ?" for key in updates)
        values = [int(value) if key == "is_active" else value for key, value in updates.items()]
        with self._connect() as connection:
            try:
                connection.execute(f"UPDATE users SET {columns} WHERE id = ?", [*values, user_id])
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                raise ValueError("用户名已存在") from exc
        return self.get_user(user_id)

    def reset_password(self, user_id: int, password: str) -> bool:
        with self._connect() as connection:
            result = connection.execute("UPDATE users SET password_hash = ? WHERE id = ?", (_hash_password(password), user_id))
        return result.rowcount == 1

    def delete_user(self, user_id: int) -> str | None:
        with self._connect() as connection:
            row = connection.execute("SELECT is_superuser FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                return "missing"
            if row["is_superuser"]:
                return "superuser"
            connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return None

    def list_roles(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM roles ORDER BY id ASC").fetchall()
        return [self._public_role(row) for row in rows]

    def list_roles_page(self, page: int = 1, page_size: int = 50, query: str = "") -> tuple[list[dict[str, Any]], int]:
        page, page_size, offset = normalized_page(page, page_size)
        params: list[str] = []
        where = ""
        keyword = query.strip()
        if keyword:
            where = "WHERE name LIKE ?"
            params.append(f"%{keyword}%")
        with self._connect() as connection:
            total_row = connection.execute(f"SELECT COUNT(*) AS total FROM roles {where}", params).fetchone()
            rows = connection.execute(
                f"SELECT * FROM roles {where} ORDER BY id ASC LIMIT ? OFFSET ?",
                [*params, page_size, offset],
            ).fetchall()
        return [self._public_role(row) for row in rows], int(total_row["total"] if total_row else 0)

    def create_role(self, name: str, is_active: bool) -> dict[str, Any]:
        try:
            with self._connect() as connection:
                cursor = connection.execute("INSERT INTO roles (name, is_active, created_at) VALUES (?, ?, ?)", (name, int(is_active), _now()))
        except Exception as exc:
            if not is_integrity_error(exc):
                raise
            raise ValueError("角色名称已存在") from exc
        return self.get_role(int(cursor.lastrowid))  # type: ignore[return-value]

    def get_role(self, role_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM roles WHERE id = ?", (role_id,)).fetchone()
        return self._public_role(row) if row else None

    def update_role(self, role_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        if self.get_role(role_id) is None:
            return None
        updates = {key: value for key, value in payload.items() if key in {"name", "is_active"} and value is not None}
        if updates:
            columns = ", ".join(f"{key} = ?" for key in updates)
            values = [int(value) if key == "is_active" else value for key, value in updates.items()]
            try:
                with self._connect() as connection:
                    connection.execute(f"UPDATE roles SET {columns} WHERE id = ?", [*values, role_id])
            except Exception as exc:
                if not is_integrity_error(exc):
                    raise
                raise ValueError("角色名称已存在") from exc
        return self.get_role(role_id)

    def delete_role(self, role_id: int) -> str | None:
        with self._connect() as connection:
            role = connection.execute("SELECT id FROM roles WHERE id = ?", (role_id,)).fetchone()
            if role is None:
                return "missing"
            in_use = connection.execute("SELECT 1 FROM users WHERE role_id = ? LIMIT 1", (role_id,)).fetchone()
            if in_use:
                return "in_use"
            connection.execute("DELETE FROM roles WHERE id = ?", (role_id,))
        return None

    def set_role_permissions(self, role_id: int, permissions: list[str]) -> dict[str, Any] | None:
        if self.get_role(role_id) is None:
            return None
        allowed = set(ALL_PERMISSION_CODES)
        selected = sorted(set(permissions) & allowed)
        with self._connect() as connection:
            connection.execute("DELETE FROM role_permissions WHERE role_id = ?", (role_id,))
            connection.executemany(
                "INSERT INTO role_permissions (role_id, codename) VALUES (?, ?)",
                [(role_id, code) for code in selected],
            )
        return self.get_role(role_id)

    def _require_role(self, role_id: int) -> None:
        if self.get_role(int(role_id)) is None:
            raise ValueError("角色不存在")

    def _public_role(self, row: sqlite3.Row) -> dict[str, Any]:
        with self._connect() as connection:
            permissions = [item["codename"] for item in connection.execute("SELECT codename FROM role_permissions WHERE role_id = ? ORDER BY codename", (row["id"],)).fetchall()]
        return {"id": row["id"], "name": row["name"], "is_active": bool(row["is_active"]), "permissions": permissions}

    def _public_user(self, row: sqlite3.Row) -> dict[str, Any]:
        role = self.get_role(int(row["role_id"]))
        permissions = ALL_PERMISSION_CODES if row["is_superuser"] else (role["permissions"] if role else [])
        return {
            "id": row["id"], "username": row["username"], "name": row["name"],
            "phone": row["phone"], "email": row["email"], "role_id": row["role_id"],
            "role_name": role["name"] if role else "", "is_active": bool(row["is_active"]),
            "is_superuser": bool(row["is_superuser"]), "permissions": permissions,
            "created_at": row["created_at"],
        }


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return _utc_now().isoformat()


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split("$", 1)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 310_000)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
