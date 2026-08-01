from __future__ import annotations

import os
from typing import Any, Callable, Optional

from fastapi import APIRouter, Body, Cookie, Depends, HTTPException, Query, Response

from .storage import AccountStore, PERMISSION_CATALOG, SESSION_MAX_AGE_SECONDS
from ...shared.pagination import paginated_payload


SESSION_COOKIE = "ls_session"


def create_account_router(store: AccountStore) -> tuple[APIRouter, Callable[[str], Any], Callable[..., Any]]:
    router = APIRouter(tags=["accounts"])

    def current_user(session: Optional[str] = Cookie(None, alias=SESSION_COOKIE)) -> dict[str, Any]:
        user = store.current_user(session)
        if user is None:
            raise HTTPException(status_code=401, detail="请先登录")
        return user

    def require_permission(codename: str):
        def checker(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
            if user["is_superuser"] or codename in user["permissions"]:
                return user
            raise HTTPException(status_code=403, detail="权限不足")
        return checker

    def require_any_permission(*codenames: str):
        def checker(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
            if user["is_superuser"] or any(code in user["permissions"] for code in codenames):
                return user
            raise HTTPException(status_code=403, detail="权限不足")
        return checker

    @router.post("/auth/login")
    def login(response: Response, payload: dict = Body(...)) -> dict[str, Any]:
        username = str(payload.get("username", "")).strip()
        password = str(payload.get("password", ""))
        user = store.authenticate(username, password)
        if user is None:
            raise HTTPException(status_code=400, detail="账号或密码不正确")
        token = store.create_session(user["id"])
        response.set_cookie(
            key=SESSION_COOKIE, value=token, httponly=True, samesite="lax", max_age=SESSION_MAX_AGE_SECONDS,
            secure=os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true", path="/",
        )
        return {"user": user}

    @router.post("/auth/logout")
    def logout(response: Response, session: Optional[str] = Cookie(None, alias=SESSION_COOKIE)) -> dict[str, bool]:
        store.end_session(session)
        response.delete_cookie(SESSION_COOKIE, path="/")
        return {"ok": True}

    @router.get("/auth/me")
    def me(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
        return {"user": user}

    @router.get("/accounts/users")
    def list_users(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        _: dict[str, Any] = Depends(require_permission("nav_accounts_users")),
    ) -> dict[str, Any]:
        items, total = store.list_users_page(page=page, page_size=page_size, query=q)
        return paginated_payload(items, total, page, page_size)

    @router.post("/accounts/users")
    def create_user(payload: dict = Body(...), _: dict[str, Any] = Depends(require_permission("action_users_save"))) -> dict[str, Any]:
        required = {key: str(payload.get(key, "")).strip() for key in ("username", "password", "name")}
        if not all(required.values()) or not payload.get("role_id"):
            raise HTTPException(status_code=422, detail="请填写用户名、姓名、初始密码和角色")
        try:
            return {"user": store.create_user({**payload, **required, "role_id": int(payload["role_id"])})}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.patch("/accounts/users/{user_id}")
    def update_user(user_id: int, payload: dict = Body(...), _: dict[str, Any] = Depends(require_permission("action_users_save"))) -> dict[str, Any]:
        try:
            user = store.update_user(user_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if user is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        return {"user": user}

    @router.post("/accounts/users/{user_id}/reset-password")
    def reset_password(user_id: int, payload: dict = Body(...), _: dict[str, Any] = Depends(require_permission("action_users_reset_password"))) -> dict[str, bool]:
        password = str(payload.get("password", ""))
        if len(password) < 6:
            raise HTTPException(status_code=422, detail="新密码至少需要 6 位")
        if not store.reset_password(user_id, password):
            raise HTTPException(status_code=404, detail="用户不存在")
        return {"ok": True}

    @router.delete("/accounts/users/{user_id}")
    def delete_user(user_id: int, _: dict[str, Any] = Depends(require_permission("action_users_delete"))) -> dict[str, bool]:
        result = store.delete_user(user_id)
        if result == "missing":
            raise HTTPException(status_code=404, detail="用户不存在")
        if result == "superuser":
            raise HTTPException(status_code=400, detail="初始管理员不能删除")
        return {"ok": True}

    @router.get("/accounts/roles")
    def list_roles(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        all: bool = False,
        _: dict[str, Any] = Depends(require_permission("nav_accounts_roles")),
    ) -> dict[str, Any]:
        if all:
            return {"items": store.list_roles()}
        items, total = store.list_roles_page(page=page, page_size=page_size, query=q)
        return paginated_payload(items, total, page, page_size)

    @router.post("/accounts/roles")
    def create_role(payload: dict = Body(...), _: dict[str, Any] = Depends(require_permission("action_roles_save"))) -> dict[str, Any]:
        name = str(payload.get("name", "")).strip()
        if not name:
            raise HTTPException(status_code=422, detail="请填写角色名称")
        try:
            return {"role": store.create_role(name, bool(payload.get("is_active", True)))}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.patch("/accounts/roles/{role_id}")
    def update_role(role_id: int, payload: dict = Body(...), _: dict[str, Any] = Depends(require_permission("action_roles_save"))) -> dict[str, Any]:
        try:
            role = store.update_role(role_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if role is None:
            raise HTTPException(status_code=404, detail="角色不存在")
        return {"role": role}

    @router.delete("/accounts/roles/{role_id}")
    def delete_role(role_id: int, _: dict[str, Any] = Depends(require_permission("action_roles_delete"))) -> dict[str, bool]:
        result = store.delete_role(role_id)
        if result == "missing":
            raise HTTPException(status_code=404, detail="角色不存在")
        if result == "in_use":
            raise HTTPException(status_code=400, detail="已有用户使用该角色，不能删除")
        return {"ok": True}

    @router.get("/accounts/permissions/catalog")
    def permission_catalog(_: dict[str, Any] = Depends(require_permission("nav_accounts_permissions"))) -> dict[str, Any]:
        return {"items": PERMISSION_CATALOG}

    @router.put("/accounts/roles/{role_id}/permissions")
    def update_permissions(role_id: int, payload: dict = Body(...), _: dict[str, Any] = Depends(require_permission("action_permissions_save"))) -> dict[str, Any]:
        role = store.set_role_permissions(role_id, list(payload.get("permissions", [])))
        if role is None:
            raise HTTPException(status_code=404, detail="角色不存在")
        return {"role": role}

    return router, require_permission, require_any_permission
