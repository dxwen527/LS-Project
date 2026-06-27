import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import create_app


class AccountAuthenticationTest(unittest.TestCase):
    def _client(self, tmpdir: str) -> TestClient:
        return TestClient(
            create_app(
                frontend_dist=Path(tmpdir) / "dist",
                accounts_db_path=Path(tmpdir) / "accounts.sqlite3",
            )
        )

    def _admin_login(self, client: TestClient) -> None:
        response = client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-password"})
        self.assertEqual(response.status_code, 200)

    def test_service_requires_an_initial_admin_password(self):
        with TemporaryDirectory() as tmpdir, patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "INITIAL_ADMIN_PASSWORD"):
                create_app(frontend_dist=Path(tmpdir) / "dist", accounts_db_path=Path(tmpdir) / "accounts.sqlite3")

    def test_initial_admin_can_log_in_and_read_own_profile(self):
        with TemporaryDirectory() as tmpdir, patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "test-admin-password"}):
            client = self._client(tmpdir)

            login = client.post("/api/auth/login", json={"username": "admin", "password": "test-admin-password"})

            self.assertEqual(login.status_code, 200)
            self.assertEqual(login.json()["user"]["username"], "admin")
            self.assertIn("ls_session", login.cookies)

            profile = client.get("/api/auth/me")

            self.assertEqual(profile.status_code, 200)
            self.assertTrue(profile.json()["user"]["is_superuser"])

    def test_account_management_requires_login_and_persists_users_roles_and_permissions(self):
        with TemporaryDirectory() as tmpdir, patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "test-admin-password"}):
            client = self._client(tmpdir)
            self.assertEqual(client.get("/api/accounts/users").status_code, 401)
            self._admin_login(client)

            role = client.post("/api/accounts/roles", json={"name": "合同专员", "is_active": True})
            self.assertEqual(role.status_code, 200)
            role_id = role.json()["role"]["id"]

            permissions = client.put(
                f"/api/accounts/roles/{role_id}/permissions",
                json={"permissions": ["nav_contract_new"]},
            )
            self.assertEqual(permissions.status_code, 200)
            self.assertEqual(permissions.json()["role"]["permissions"], ["nav_contract_new"])

            user = client.post(
                "/api/accounts/users",
                json={"username": "buyer", "password": "buyer-password", "name": "采购专员", "role_id": role_id},
            )
            self.assertEqual(user.status_code, 200)
            user_id = user.json()["user"]["id"]
            self.assertEqual(user.json()["user"]["role_name"], "合同专员")

            self.assertEqual(client.delete(f"/api/accounts/roles/{role_id}").status_code, 400)
            self.assertEqual(client.post(f"/api/accounts/users/{user_id}/reset-password", json={"password": "new-password"}).status_code, 200)
            self.assertEqual(client.delete(f"/api/accounts/users/{user_id}").status_code, 200)
            self.assertEqual(client.delete(f"/api/accounts/roles/{role_id}").status_code, 200)

    def test_role_permissions_limit_contract_apis(self):
        with TemporaryDirectory() as tmpdir, patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "test-admin-password"}):
            admin = self._client(tmpdir)
            self.assertEqual(admin.get("/api/contracts/orders").status_code, 401)
            self._admin_login(admin)
            role_id = admin.post("/api/accounts/roles", json={"name": "只读合同", "is_active": True}).json()["role"]["id"]
            admin.put(f"/api/accounts/roles/{role_id}/permissions", json={"permissions": ["nav_contract_history"]})
            admin.post(
                "/api/accounts/users",
                json={"username": "history", "password": "history-password", "name": "历史查看", "role_id": role_id},
            )

            client = self._client(tmpdir)
            self.assertEqual(client.post("/api/auth/login", json={"username": "history", "password": "history-password"}).status_code, 200)
            self.assertEqual(client.get("/api/contracts/orders").status_code, 200)
            self.assertEqual(client.post("/api/contracts/generate", json={"draft": {}}).status_code, 403)

    def test_supplier_management_permission_catalog_and_access(self):
        with TemporaryDirectory() as tmpdir, patch.dict(os.environ, {"INITIAL_ADMIN_PASSWORD": "test-admin-password"}):
            admin = self._client(tmpdir)
            self._admin_login(admin)
            catalog = admin.get("/api/accounts/permissions/catalog").json()["items"]
            reconciliation = next(item for item in catalog if item["codename"] == "nav_reconciliation")
            self.assertEqual(reconciliation["name"], "供应商管理")
            self.assertEqual(reconciliation["group"], "采购管理")

            role_id = admin.post("/api/accounts/roles", json={"name": "供应商查看", "is_active": True}).json()["role"]["id"]
            admin.put(f"/api/accounts/roles/{role_id}/permissions", json={"permissions": ["nav_contract_history"]})
            admin.post(
                "/api/accounts/users",
                json={"username": "supplierless", "password": "supplierless-password", "name": "无供应商权限", "role_id": role_id},
            )

            client = self._client(tmpdir)
            self.assertEqual(client.post("/api/auth/login", json={"username": "supplierless", "password": "supplierless-password"}).status_code, 200)
            self.assertEqual(client.get("/api/reconciliation/suppliers").status_code, 403)


if __name__ == "__main__":
    unittest.main()
