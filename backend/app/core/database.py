from __future__ import annotations

import os
import queue
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class DatabaseConfig:
    backend: str
    sqlite_path: Path | None = None
    mysql: dict[str, Any] | None = None

    @classmethod
    def from_sqlite_path(cls, path: str | Path) -> "DatabaseConfig":
        return cls(backend="sqlite", sqlite_path=Path(path), mysql=None)

    @classmethod
    def from_mysql_env(cls) -> "DatabaseConfig":
        host = os.getenv("MYSQL_HOST", "").strip()
        user = os.getenv("MYSQL_USER", "").strip()
        password = os.getenv("MYSQL_PASSWORD", "")
        database = os.getenv("MYSQL_DATABASE", "LS_Project").strip() or "LS_Project"
        if not host or not user:
            raise RuntimeError("使用 MySQL 时必须设置 MYSQL_HOST、MYSQL_USER、MYSQL_PASSWORD 和 MYSQL_DATABASE。")
        return cls(
            backend="mysql",
            mysql={
                "host": host,
                "port": int(os.getenv("MYSQL_PORT", "3306")),
                "user": user,
                "password": password,
                "database": database,
                "charset": os.getenv("MYSQL_CHARSET", "utf8mb4"),
                "pool_size": int(os.getenv("MYSQL_POOL_SIZE", "5")),
            },
        )


def database_config_from_env(default_sqlite_path: str | Path | None = None) -> DatabaseConfig:
    if os.getenv("DATABASE_BACKEND", "").strip().lower() == "mysql" or os.getenv("MYSQL_HOST"):
        return DatabaseConfig.from_mysql_env()
    if default_sqlite_path is None:
        default_sqlite_path = Path("app_data") / "orders.sqlite3"
    return DatabaseConfig.from_sqlite_path(default_sqlite_path)


def normalize_database_config(value: str | Path | DatabaseConfig) -> DatabaseConfig:
    if isinstance(value, DatabaseConfig):
        return value
    return DatabaseConfig.from_sqlite_path(value)


def mysql_connection(config: DatabaseConfig) -> "MySQLConnection":
    if config.backend != "mysql" or not config.mysql:
        raise ValueError("MySQL connection requires a MySQL database config")
    pool_size = int(config.mysql.get("pool_size", 5))
    if pool_size <= 0:
        return MySQLConnection(_open_mysql_connection(config.mysql))
    return _mysql_pool_for(config.mysql, pool_size).connection()


def is_integrity_error(exc: BaseException) -> bool:
    if exc.__class__.__name__ == "IntegrityError":
        return True
    return exc.__class__.__module__.startswith("sqlite3") and exc.__class__.__name__ == "IntegrityError"


class MySQLConnectionPool:
    def __init__(self, settings: dict[str, Any], max_size: int):
        self._settings = settings
        self._max_size = max_size
        self._idle: queue.LifoQueue[Any] = queue.LifoQueue(maxsize=max_size)
        self._created = 0
        self._lock = threading.Lock()

    def connection(self) -> "MySQLConnection":
        return MySQLConnection(self._acquire(), self)

    def _acquire(self):
        try:
            connection = self._idle.get_nowait()
        except queue.Empty:
            with self._lock:
                if self._created < self._max_size:
                    self._created += 1
                    should_create = True
                else:
                    should_create = False
            if should_create:
                try:
                    return _open_mysql_connection(self._settings)
                except Exception:
                    with self._lock:
                        self._created -= 1
                    raise
            connection = self._idle.get()
        try:
            connection.ping(reconnect=True)
        except Exception:
            _close_mysql_connection(connection)
            with self._lock:
                self._created -= 1
            return self._acquire()
        return connection

    def release(self, connection) -> None:
        try:
            self._idle.put_nowait(connection)
        except queue.Full:
            self.discard(connection)

    def discard(self, connection) -> None:
        _close_mysql_connection(connection)
        with self._lock:
            self._created = max(0, self._created - 1)


class MySQLConnection:
    def __init__(self, connection, pool: MySQLConnectionPool | None = None):
        self._connection = connection
        self._pool = pool

    def __enter__(self) -> "MySQLConnection":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is None:
                self._connection.commit()
            else:
                self._connection.rollback()
        except Exception:
            if self._pool is None:
                _close_mysql_connection(self._connection)
            else:
                self._pool.discard(self._connection)
            raise
        if self._pool is None:
            _close_mysql_connection(self._connection)
        else:
            self._pool.release(self._connection)

    def execute(self, sql: str, params: Iterable[Any] | None = None):
        cursor = self._connection.cursor()
        cursor.execute(_mysql_sql(sql), tuple(params or ()))
        return cursor

    def executemany(self, sql: str, params: Iterable[Iterable[Any]]):
        cursor = self._connection.cursor()
        cursor.executemany(_mysql_sql(sql), [tuple(item) for item in params])
        return cursor

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()


_MYSQL_POOLS: dict[tuple[Any, ...], MySQLConnectionPool] = {}
_MYSQL_POOLS_LOCK = threading.Lock()


def _mysql_pool_for(settings: dict[str, Any], pool_size: int) -> MySQLConnectionPool:
    key = (
        settings["host"],
        int(settings["port"]),
        settings["user"],
        settings["password"],
        settings["database"],
        settings.get("charset", "utf8mb4"),
        pool_size,
    )
    with _MYSQL_POOLS_LOCK:
        pool = _MYSQL_POOLS.get(key)
        if pool is None:
            pool = MySQLConnectionPool(settings, pool_size)
            _MYSQL_POOLS[key] = pool
        return pool


def _open_mysql_connection(settings: dict[str, Any]):
    try:
        import pymysql
        from pymysql.cursors import DictCursor
    except ImportError as exc:  # pragma: no cover - deployment dependency guard
        raise RuntimeError("缺少 PyMySQL 依赖，无法连接 MySQL。请先安装 requirements.txt。") from exc
    return pymysql.connect(
        host=settings["host"],
        port=int(settings["port"]),
        user=settings["user"],
        password=settings["password"],
        database=settings["database"],
        charset=settings.get("charset", "utf8mb4"),
        cursorclass=DictCursor,
        autocommit=False,
    )


def _close_mysql_connection(connection) -> None:
    try:
        connection.close()
    except Exception:
        pass


def _mysql_sql(sql: str) -> str:
    converted = sql.replace("?", "%s")
    converted = converted.replace("datetime('now', 'localtime')", "NOW()")
    converted = re.sub(r"\\bINTEGER\\b", "BIGINT", converted, flags=re.IGNORECASE)
    converted = converted.replace("AUTOINCREMENT", "AUTO_INCREMENT")
    return converted
