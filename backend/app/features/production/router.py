from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Body, Depends, HTTPException

from ...core.paths import INVENTORY_DB_PATH, SUPPLIERS_DB_PATH
from ..reconciliation.storage import SupplierStore
from .models import INVENTORY_NAMES, INVENTORY_UNITS, InventoryItem
from .storage import DuplicateInventoryCodeError, InventoryStore


def create_production_router(
    inventory_db_path: Path = INVENTORY_DB_PATH,
    suppliers_db_path: Path = SUPPLIERS_DB_PATH,
    require_permission: Callable[[str], Any] | None = None,
) -> APIRouter:
    inventory_store = InventoryStore(inventory_db_path)
    supplier_store = SupplierStore(suppliers_db_path)
    router = APIRouter(prefix="/production", tags=["production"])
    can = require_permission or (lambda _: lambda: None)

    @router.get("/inventory-names", dependencies=[Depends(can("nav_production_inventory"))])
    def list_inventory_names() -> dict[str, Any]:
        return {"items": list(INVENTORY_NAMES)}

    @router.get("/inventory-units", dependencies=[Depends(can("nav_production_inventory"))])
    def list_inventory_units() -> dict[str, Any]:
        return {"items": list(INVENTORY_UNITS)}

    @router.get("/inventory-items", dependencies=[Depends(can("nav_production_inventory"))])
    def list_inventory_items() -> dict[str, Any]:
        return {"items": [item.to_dict() for item in inventory_store.list_items()]}

    @router.post(
        "/inventory-items",
        dependencies=[Depends(can("nav_production_inventory")), Depends(can("action_inventory_save"))],
    )
    def create_inventory_item(payload: dict = Body(...)) -> dict[str, Any]:
        try:
            item = _item_from_payload(payload, supplier_store)
            saved = inventory_store.create_item(item)
        except DuplicateInventoryCodeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"item": saved.to_dict()}

    @router.patch(
        "/inventory-items/{item_id}",
        dependencies=[Depends(can("nav_production_inventory")), Depends(can("action_inventory_save"))],
    )
    def update_inventory_item(item_id: int, payload: dict = Body(...)) -> dict[str, Any]:
        try:
            item = _item_from_payload(payload, supplier_store)
            saved = inventory_store.update_item(item_id, item)
        except DuplicateInventoryCodeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if saved is None:
            raise HTTPException(status_code=404, detail="存货不存在")
        return {"item": saved.to_dict()}

    @router.delete(
        "/inventory-items/{item_id}",
        dependencies=[Depends(can("nav_production_inventory")), Depends(can("action_inventory_delete"))],
    )
    def delete_inventory_item(item_id: int) -> dict[str, bool]:
        if not inventory_store.delete_item(item_id):
            raise HTTPException(status_code=404, detail="存货不存在")
        return {"ok": True}

    return router


def _item_from_payload(payload: dict[str, Any], supplier_store: SupplierStore) -> InventoryItem:
    item = InventoryItem.from_dict(payload)
    item.validate_required()
    supplier = supplier_store.get_supplier(item.supplier_id)
    if supplier is None:
        raise HTTPException(status_code=422, detail="供应商不存在")
    item.supplier_name = supplier.company_name
    return item
