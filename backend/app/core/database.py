from __future__ import annotations

import os
import re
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
    return MySQLConnection(config.mysql)


def is_integrity_error(exc: BaseException) -> bool:
    if exc.__class__.__name__ == "IntegrityError":
        return True
    return exc.__class__.__module__.startswith("sqlite3") and exc.__class__.__name__ == "IntegrityError"


class MySQLConnection:
    def __init__(self, settings: dict[str, Any]):
        try:
            import pymysql
            from pymysql.cursors import DictCursor
        except ImportError as exc:  # pragma: no cover - deployment dependency guard
            raise RuntimeError("缺少 PyMySQL 依赖，无法连接 MySQL。请先安装 requirements.txt。") from exc
        self._connection = pymysql.connect(
            host=settings["host"],
            port=int(settings["port"]),
            user=settings["user"],
            password=settings["password"],
            database=settings["database"],
            charset=settings.get("charset", "utf8mb4"),
            cursorclass=DictCursor,
            autocommit=False,
        )

    def __enter__(self) -> "MySQLConnection":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is None:
            self._connection.commit()
        else:
            self._connection.rollback()
        self._connection.close()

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


def _mysql_sql(sql: str) -> str:
    converted = sql.replace("?", "%s")
    converted = converted.replace("datetime('now', 'localtime')", "NOW()")
    converted = re.sub(r"\\bINTEGER\\b", "BIGINT", converted, flags=re.IGNORECASE)
    converted = converted.replace("AUTOINCREMENT", "AUTO_INCREMENT")
    return converted
