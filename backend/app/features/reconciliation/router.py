from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query

from ...core.database import DatabaseConfig
from ...core.paths import SUPPLIERS_DB_PATH
from ...shared.pagination import paginated_payload
from .models import Supplier
from .storage import SupplierStore


def create_reconciliation_router(suppliers_db_path: Path | DatabaseConfig = SUPPLIERS_DB_PATH) -> APIRouter:
    supplier_store = SupplierStore(suppliers_db_path)
    router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])

    @router.get("/status")
    def reconciliation_status() -> dict[str, str]:
        return {"module": "供应商管理", "status": "ready"}

    @router.get("/suppliers")
    def list_suppliers(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        all: bool = False,
    ) -> dict[str, Any]:
        if all:
            return {"items": [supplier.to_dict() for supplier in supplier_store.list_suppliers()]}
        items, total = supplier_store.list_suppliers_page(page=page, page_size=page_size, query=q)
        return paginated_payload([supplier.to_dict() for supplier in items], total, page, page_size)

    @router.post("/suppliers")
    def create_supplier(payload: dict = Body(...)) -> dict[str, Any]:
        try:
            supplier = supplier_store.create_supplier(Supplier.from_dict(payload))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"supplier": supplier.to_dict()}

    @router.patch("/suppliers/{supplier_id}")
    def update_supplier(supplier_id: int, payload: dict = Body(...)) -> dict[str, Any]:
        try:
            supplier = supplier_store.update_supplier(supplier_id, Supplier.from_dict(payload))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if supplier is None:
            raise HTTPException(status_code=404, detail="供应商不存在")
        return {"supplier": supplier.to_dict()}

    @router.delete("/suppliers/{supplier_id}")
    def delete_supplier(supplier_id: int) -> dict[str, bool]:
        if not supplier_store.delete_supplier(supplier_id):
            raise HTTPException(status_code=404, detail="供应商不存在")
        return {"ok": True}

    return router
