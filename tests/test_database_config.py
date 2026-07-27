import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.core.database import DatabaseConfig, _mysql_sql, database_config_from_env, mysql_connection
from backend.app.main import _store_config


class DatabaseConfigTest(unittest.TestCase):
    def test_mysql_environment_creates_mysql_config(self):
        with patch.dict(
            os.environ,
            {
                "MYSQL_HOST": "mysql",
                "MYSQL_PORT": "3307",
                "MYSQL_USER": "ls_user",
                "MYSQL_PASSWORD": "secret",
                "MYSQL_DATABASE": "LS_Project",
            },
            clear=True,
        ):
            config = database_config_from_env()

        self.assertEqual(config.backend, "mysql")
        self.assertEqual(config.mysql["host"], "mysql")
        self.assertEqual(config.mysql["port"], 3307)
        self.assertEqual(config.mysql["user"], "ls_user")
        self.assertEqual(config.mysql["password"], "secret")
        self.assertEqual(config.mysql["database"], "LS_Project")

    def test_explicit_sqlite_path_stays_sqlite_for_tests(self):
        config = DatabaseConfig.from_sqlite_path(Path("/tmp/accounts.sqlite3"))

        self.assertEqual(config.backend, "sqlite")
        self.assertEqual(config.sqlite_path, Path("/tmp/accounts.sqlite3"))
        self.assertIsNone(config.mysql)

    def test_mysql_sql_translation_uses_pymysql_placeholders_without_percent_date_formats(self):
        sql = _mysql_sql("INSERT INTO orders (created_at, order_number) VALUES (datetime('now', 'localtime'), ?)")

        self.assertIn("NOW()", sql)
        self.assertIn("%s", sql)
        self.assertNotIn("%Y", sql)

    def test_store_config_uses_mysql_unless_a_test_path_is_explicit(self):
        mysql = DatabaseConfig(
            backend="mysql",
            mysql={"host": "mysql", "port": 3306, "user": "u", "password": "p", "database": "LS_Project", "charset": "utf8mb4"},
        )

        self.assertIs(_store_config(mysql, Path("/default.sqlite3"), None), mysql)
        self.assertEqual(_store_config(mysql, Path("/default.sqlite3"), Path("/test.sqlite3")), Path("/test.sqlite3"))

    def test_mysql_connections_are_reused_for_same_settings(self):
        class FakeCursor:
            def execute(self, sql, params=()):
                self.sql = sql
                self.params = params

        class FakeConnection:
            def __init__(self):
                self.commits = 0
                self.rollbacks = 0
                self.closes = 0
                self.open = True

            def cursor(self):
                return FakeCursor()

            def commit(self):
                self.commits += 1

            def rollback(self):
                self.rollbacks += 1

            def close(self):
                self.closes += 1
                self.open = False

            def ping(self, reconnect=False):
                if reconnect and not self.open:
                    self.open = True

        connections: list[FakeConnection] = []
        fake_pymysql = types.ModuleType("pymysql")
        fake_cursors = types.ModuleType("pymysql.cursors")
        fake_cursors.DictCursor = object

        def connect(**_settings):
            connection = FakeConnection()
            connections.append(connection)
            return connection

        fake_pymysql.connect = connect
        config = DatabaseConfig(
            backend="mysql",
            mysql={"host": "pool-test", "port": 3306, "user": "u", "password": "p", "database": "LS_Project", "charset": "utf8mb4"},
        )

        with patch.dict(sys.modules, {"pymysql": fake_pymysql, "pymysql.cursors": fake_cursors}):
            with mysql_connection(config) as connection:
                connection.execute("SELECT ?", [1])
            with mysql_connection(config) as connection:
                connection.execute("SELECT ?", [2])

        self.assertEqual(len(connections), 1)
        self.assertEqual(connections[0].commits, 2)
        self.assertEqual(connections[0].closes, 0)


if __name__ == "__main__":
    unittest.main()
