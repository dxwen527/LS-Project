from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Body, Depends, Query
from fastapi.responses import JSONResponse

from ...core.database import DatabaseConfig
from ...core.paths import OUTPUT_DIR, PURCHASE_ORDERS_DB_PATH, PURCHASE_TEMPLATE_DOCX, SUPPLIERS_DB_PATH
from ...features.reconciliation.storage import SupplierStore
from ...shared.files import safe_filename
from ...shared.pagination import paginated_payload
from .generator import generate_purchase_order_docx
from .models import BUYER_INFO, PurchaseOrderDraft, PurchaseOrderRecord
from .storage import DuplicatePurchaseOrderNumberError, PurchaseOrderStore


def create_purchase_order_router(
    store: PurchaseOrderStore | None = None,
    suppliers_db_path: Path | DatabaseConfig = SUPPLIERS_DB_PATH,
    require_permission: Callable[[str], Any] | None = None,
) -> APIRouter:
    purchase_store = store or PurchaseOrderStore(PURCHASE_ORDERS_DB_PATH)
    supplier_store = SupplierStore(suppliers_db_path)
    router = APIRouter(prefix="/purchase-orders", tags=["purchase-orders"])
    can = require_permission or (lambda _: lambda: None)

    @router.get("/defaults", dependencies=[Depends(can("nav_purchase_orders"))])
    def defaults(business_date: Optional[str] = None) -> dict[str, Any]:
        current_date = _business_date(business_date)
        return {
            "buyer": BUYER_INFO,
            "draft": {
                "order_number": purchase_store.suggest_order_number(current_date.isoformat()),
                "supplier_id": 0,
                "buyer_signature": BUYER_INFO["contact_name"],
                "buyer_signature_date": current_date.isoformat(),
                "supplier_signature_date": current_date.isoformat(),
                "remark": "",
                "attention": "",
                "line_items": [],
                "total_amount": "0.00",
            },
        }

    @router.get("/suppliers", dependencies=[Depends(can("nav_purchase_orders"))])
    def suppliers() -> dict[str, Any]:
        return {"items": [_supplier_summary(supplier.to_dict()) for supplier in supplier_store.list_suppliers()]}

    @router.get("", dependencies=[Depends(can("nav_purchase_orders"))])
    def list_orders(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
    ) -> dict[str, Any]:
        records, total = purchase_store.list_orders_page(page=page, page_size=page_size, query=q)
        names = supplier_store.names_by_ids({record.supplier_id for record in records})
        return paginated_payload([record.to_dict(supplier_name=names.get(record.supplier_id, "")) for record in records], total, page, page_size)

    @router.get("/{order_id}", dependencies=[Depends(can("nav_purchase_orders"))])
    def get_order(order_id: int) -> Any:
        record = purchase_store.get_order(order_id)
        if record is None:
            return JSONResponse({"error": "采购订单不存在"}, status_code=404)
        supplier = _resolve_supplier(record.supplier_id)
        if supplier is None:
            return JSONResponse({"error": "供应商不存在"}, status_code=422)
        return {
            "record": record.to_dict(supplier_name=supplier["company_name"]),
            "draft": record.draft.to_dict(),
            "supplier": _supplier_summary(supplier),
            "buyer": BUYER_INFO,
        }

    write_dependencies = [Depends(can("nav_purchase_orders")), Depends(can("action_purchase_order_save"))]

    @router.post("/preview", dependencies=write_dependencies)
    def preview(payload: dict = Body(...)) -> Any:
        draft, supplier_or_error = _draft_and_supplier(payload)
        if isinstance(supplier_or_error, JSONResponse):
            return supplier_or_error
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        filename = safe_filename(f"preview-purchase-{draft.order_number}-{timestamp}.docx")
        try:
            generate_purchase_order_docx(draft, supplier_or_error, PURCHASE_TEMPLATE_DOCX, OUTPUT_DIR / filename)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        return {"generated_files": {"docx": f"/downloads/{filename}"}, "draft": draft.to_dict(), "buyer": BUYER_INFO}

    @router.post("/generate", dependencies=write_dependencies)
    def generate(payload: dict = Body(...)) -> Any:
        draft, supplier_or_error = _draft_and_supplier(payload)
        if isinstance(supplier_or_error, JSONResponse):
            return supplier_or_error
        filename = safe_filename(f"purchase-{draft.order_number}.docx")
        try:
            generate_purchase_order_docx(draft, supplier_or_error, PURCHASE_TEMPLATE_DOCX, OUTPUT_DIR / filename)
            record = purchase_store.create_order(
                PurchaseOrderRecord(
                    order_number=draft.order_number,
                    supplier_id=draft.supplier_id,
                    total_amount=draft.total_amount,
                    draft=draft,
                    word_filename=filename,
                )
            )
        except (ValueError, DuplicatePurchaseOrderNumberError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        return {
            "record": record.to_dict(supplier_name=supplier_or_error["company_name"]),
            "draft": record.draft.to_dict(),
            "supplier": _supplier_summary(supplier_or_error),
            "buyer": BUYER_INFO,
        }

    @router.post("/{order_id}/save-word", dependencies=write_dependencies)
    def save_word(order_id: int, payload: dict = Body(...)) -> Any:
        existing = purchase_store.get_order(order_id)
        if existing is None:
            return JSONResponse({"error": "采购订单不存在"}, status_code=404)
        draft, supplier_or_error = _draft_and_supplier(payload)
        if isinstance(supplier_or_error, JSONResponse):
            return supplier_or_error
        try:
            generate_purchase_order_docx(draft, supplier_or_error, PURCHASE_TEMPLATE_DOCX, OUTPUT_DIR / existing.word_filename)
            updated = purchase_store.update_order(order_id, draft)
        except (ValueError, DuplicatePurchaseOrderNumberError) as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        return {
            "record": updated.to_dict(supplier_name=supplier_or_error["company_name"]),
            "draft": updated.draft.to_dict(),
            "supplier": _supplier_summary(supplier_or_error),
            "buyer": BUYER_INFO,
        }

    def _draft_and_supplier(payload: dict[str, Any]) -> tuple[PurchaseOrderDraft, dict[str, Any] | JSONResponse]:
        try:
            draft = PurchaseOrderDraft.from_dict(payload.get("draft", payload))
            draft.validate_and_recalculate()
        except ValueError as exc:
            return PurchaseOrderDraft.from_dict(_fallback_payload()), JSONResponse({"error": str(exc)}, status_code=422)
        supplier = _resolve_supplier(draft.supplier_id)
        if supplier is None:
            return draft, JSONResponse({"error": "供应商不存在"}, status_code=422)
        return draft, supplier

    def _resolve_supplier(supplier_id: int) -> dict[str, Any] | None:
        supplier = supplier_store.get_supplier(supplier_id)
        return supplier.to_dict() if supplier else None

    return router


def _business_date(value: str | None) -> date:
    if not value:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError:
        return date.today()


def _supplier_summary(supplier: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": supplier.get("id"),
        "company_name": supplier.get("company_name", ""),
        "contact_name": supplier.get("contact_name", ""),
        "phone": supplier.get("phone", ""),
        "address": supplier.get("address", ""),
    }


def _fallback_payload() -> dict[str, Any]:
    return {
        "order_number": "invalid",
        "supplier_id": 1,
        "buyer_signature": "invalid",
        "buyer_signature_date": "2026-01-01",
        "supplier_signature_date": "2026-01-01",
        "remark": "",
        "attention": "",
        "line_items": [
            {
                "product_name": "invalid",
                "description": "invalid",
                "unit": "PCS",
                "quantity": "1",
                "unit_price": "1",
                "delivery_date": "2026-01-01",
            }
        ],
    }
