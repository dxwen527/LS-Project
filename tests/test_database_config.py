import os
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.core.database import DatabaseConfig, _mysql_sql, database_config_from_env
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


if __name__ == "__main__":
    unittest.main()
