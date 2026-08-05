from __future__ import annotations

import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse

from ...core.database import DatabaseConfig
from ...core.paths import ATTACHMENT_DIR, DB_PATH, INVENTORY_DB_PATH, OUTPUT_DIR, STAMP_IMAGE, SUPPLIER_STAMP_IMAGE, SUPPLIERS_DB_PATH, TEMPLATE_DOCX
from ...shared.files import safe_filename
from ..production.storage import InventoryStore
from ..reconciliation.storage import SupplierStore
from .generator import generate_docx, output_stem_for_draft
from .models import GeneratedFiles, OrderAttachment, OrderDraft, OrderRecord
from .storage import OrderStore


router = APIRouter(prefix="/contracts", tags=["contracts"])


def create_contract_router(
    store: OrderStore | None = None,
    require_permission: Callable[[str], Any] | None = None,
    inventory_db_path: Path | DatabaseConfig = INVENTORY_DB_PATH,
    suppliers_db_path: Path | DatabaseConfig = SUPPLIERS_DB_PATH,
) -> APIRouter:
    contract_store = store or OrderStore(DB_PATH)
    inventory_store = InventoryStore(inventory_db_path)
    supplier_store = SupplierStore(suppliers_db_path)
    module_router = APIRouter(prefix="/contracts", tags=["contracts"])
    can = require_permission or (lambda _: lambda: None)

    @module_router.get("/orders")
    def list_orders(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        user: dict[str, Any] = Depends(can("nav_contract_history")),
    ) -> dict:
        include_customer = _has_permission(user, "action_contract_view_customer")
        include_amount = _has_permission(user, "action_contract_view_amount")
        restricted_fields = []
        if not include_customer:
            restricted_fields.append("customer_name")
        if not include_amount:
            restricted_fields.append("total_amount")
        records, total = contract_store.list_orders_page(page=page, page_size=page_size, query=q)
        payloads = [record.to_dict(include_customer=include_customer, include_amount=include_amount) for record in records]
        return {
            "orders": payloads,
            "items": payloads,
            "total": total,
            "page": page,
            "page_size": page_size,
            "restricted_fields": restricted_fields,
        }

    @module_router.get("/orders/{order_id}", dependencies=[Depends(can("nav_contract_history"))])
    def get_order(order_id: int) -> Any:
        record = contract_store.get_order(order_id)
        if record is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        draft = record.draft.to_dict() if record.draft else None
        return {
            "record": record.to_dict(),
            "draft": draft,
            "editable": record.draft is not None,
            "message": None if record.draft else "旧记录缺少可编辑草稿，请重新生成后再编辑。",
        }

    @module_router.get("/orders/{order_id}/bom-options", dependencies=[Depends(can("nav_contract_history"))])
    def list_order_bom_options(
        order_id: int,
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        q: str = "",
    ) -> Any:
        if contract_store.get_order(order_id) is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        items, total = inventory_store.list_bom_summaries(page=page, page_size=page_size, query=q)
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    @module_router.put("/orders/{order_id}/bom", dependencies=[Depends(can("nav_contract_history"))])
    def save_order_bom_link(order_id: int, payload: dict = Body(...)) -> Any:
        raw_bom_id = payload.get("bom_id")
        bom_id = int(raw_bom_id) if raw_bom_id not in {None, ""} else None
        if bom_id is not None and inventory_store.get_bom(bom_id) is None:
            return JSONResponse({"error": "BOM不存在"}, status_code=404)
        record = contract_store.set_order_bom(order_id, bom_id)
        if record is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        return {"record": record.to_dict(), "bom": inventory_store.get_bom(bom_id).to_dict() if bom_id else None}

    @module_router.get("/orders/{order_id}/bom", dependencies=[Depends(can("nav_contract_history"))])
    def get_order_bom(order_id: int) -> Any:
        record = contract_store.get_order(order_id)
        if record is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        if not record.bom_id:
            return {"bom": None}
        bom = inventory_store.get_bom(record.bom_id)
        if bom is None:
            return {"bom": None}
        return {"bom": bom.to_dict()}

    @module_router.get("/orders/{order_id}/material-tracking", dependencies=[Depends(can("nav_contract_history"))])
    def get_order_material_tracking(order_id: int) -> Any:
        record = contract_store.get_order(order_id)
        if record is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        items = [_material_tracking_payload(item) for item in contract_store.list_material_tracking_items(order_id)]
        return {
            "order_id": order_id,
            "product_model": record.header.product_model,
            "quantity": record.header.order_quantity,
            "bom": None,
            "items": items,
            "message": "" if items else "请手动填写需要追踪的物料和数量。",
        }

    @module_router.put("/orders/{order_id}/material-tracking", dependencies=[Depends(can("nav_contract_history"))])
    def save_order_material_tracking(order_id: int, payload: dict = Body(...)) -> Any:
        if contract_store.get_order(order_id) is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        try:
            items = contract_store.replace_material_tracking_items(order_id, payload.get("items", []))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        return {"items": [_material_tracking_payload(item) for item in items]}

    @module_router.post("/generate", dependencies=[Depends(can("nav_contract_new"))])
    def generate_order(payload: dict = Body(...)) -> Any:
        draft = OrderDraft.from_dict(payload.get("draft", payload))

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stem = safe_filename(output_stem_for_draft(draft))
        docx_path = OUTPUT_DIR / f"{stem}.docx"
        try:
            generate_docx(draft, TEMPLATE_DOCX, docx_path)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)

        generated = GeneratedFiles(docx=f"/downloads/{docx_path.name}")
        draft.generated_files = generated
        saved = contract_store.save_order(
            OrderRecord(
                order_number=draft.header.order_number,
                total_amount=draft.total_amount,
                source_pdf=draft.source_pdf,
                header=draft.header,
                generated_files=generated,
                draft=draft,
            )
        )
        return {
            "record": saved.to_dict(),
            "generated_files": generated.__dict__,
        }

    @module_router.post("/orders/{order_id}/save-word", dependencies=[Depends(can("nav_contract_history"))])
    def save_order_word(order_id: int, payload: dict = Body(...)) -> Any:
        existing = contract_store.get_order(order_id)
        if existing is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        if existing.draft is None:
            return JSONResponse({"error": "旧记录缺少可编辑草稿，请重新生成后再编辑。"}, status_code=422)

        draft = OrderDraft.from_dict(payload.get("draft", {}))
        if not draft.source_pdf:
            draft.source_pdf = existing.source_pdf
        apply_buyer_stamp = bool(payload.get("apply_buyer_stamp", False))

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stem = safe_filename(output_stem_for_draft(draft))
        docx_path = OUTPUT_DIR / f"{stem}.docx"
        try:
            generate_docx(
                draft,
                TEMPLATE_DOCX,
                docx_path,
                stamp_path=STAMP_IMAGE if apply_buyer_stamp else None,
                supplier_stamp_path=SUPPLIER_STAMP_IMAGE if apply_buyer_stamp else None,
            )
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)

        generated = GeneratedFiles(docx=f"/downloads/{docx_path.name}")
        draft.generated_files = generated
        updated = contract_store.update_order(
            OrderRecord(
                id=existing.id,
                created_at=existing.created_at,
                order_number=draft.header.order_number,
                total_amount=draft.total_amount,
                source_pdf=draft.source_pdf,
                header=draft.header,
                generated_files=generated,
                draft=draft,
            )
        )
        return {
            "record": updated.to_dict(),
            "draft": draft.to_dict(),
            "editable": True,
            "generated_files": generated.__dict__,
        }

    @module_router.post("/preview", dependencies=[Depends(can("nav_contract_new"))])
    def preview_order(payload: dict = Body(...)) -> Any:
        draft = OrderDraft.from_dict(payload.get("draft", payload))

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stem = safe_filename(output_stem_for_draft(draft))
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        docx_path = OUTPUT_DIR / f"preview-{stem}-{timestamp}.docx"
        try:
            generate_docx(draft, TEMPLATE_DOCX, docx_path)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)

        generated = GeneratedFiles(docx=f"/downloads/{docx_path.name}")
        return {
            "generated_files": generated.__dict__,
        }

    @module_router.get("/orders/{order_id}/attachments", dependencies=[Depends(can("nav_contract_history"))])
    def list_order_attachments(order_id: int, kind: Optional[str] = None) -> Any:
        if contract_store.get_order(order_id) is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        normalized_kind = _normalize_attachment_kind(kind) if kind else None
        return {"items": [attachment.to_dict() for attachment in contract_store.list_attachments(order_id, normalized_kind)]}

    @module_router.post("/orders/{order_id}/attachments", dependencies=[Depends(can("nav_contract_history"))])
    async def upload_order_attachment(order_id: int, kind: str = Form("file"), file: UploadFile = File(...)) -> Any:
        if contract_store.get_order(order_id) is None:
            return JSONResponse({"error": "订单不存在"}, status_code=404)
        if not file.filename:
            return JSONResponse({"error": "请选择要上传的文件"}, status_code=422)

        normalized_kind = _normalize_attachment_kind(kind)
        ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)
        filename = safe_filename(file.filename)
        stored_filename = f"{order_id}-{int(time.time() * 1000)}-{filename}"
        attachment_path = ATTACHMENT_DIR / stored_filename
        with attachment_path.open("wb") as handle:
            shutil.copyfileobj(file.file, handle)

        attachment = contract_store.save_attachment(
            OrderAttachment(
                order_id=order_id,
                kind=normalized_kind,
                filename=filename,
                stored_filename=stored_filename,
            )
        )
        return {"attachment": attachment.to_dict()}

    @module_router.delete("/orders/{order_id}/attachments/{attachment_id}", dependencies=[Depends(can("nav_contract_history"))])
    def delete_order_attachment(order_id: int, attachment_id: int) -> Any:
        attachment = contract_store.delete_attachment(order_id, attachment_id)
        if attachment is None:
            return JSONResponse({"error": "文件不存在"}, status_code=404)
        path = ATTACHMENT_DIR / safe_filename(attachment.stored_filename)
        if path.exists():
            path.unlink()
        return {"ok": True}

    return module_router


def generated_file_path(raw_name: str) -> Path:
    return OUTPUT_DIR / safe_filename(raw_name)


def _has_permission(user: dict[str, Any], codename: str) -> bool:
    return bool(user.get("is_superuser") or codename in user.get("permissions", []))


def _normalize_attachment_kind(kind: str | None) -> str:
    normalized = (kind or "file").strip().lower()
    if normalized not in {"bom", "file"}:
        return "file"
    return normalized


def _material_tracking_payload(item: dict[str, Any]) -> dict[str, Any]:
    quantity = str(item.get("quantity", "") or "")
    return {
        "id": item.get("id"),
        "order_id": item.get("order_id"),
        "level": 1,
        "material_name": item.get("material_name", ""),
        "material_model": item.get("material_model", ""),
        "supplier_part_number": item.get("supplier_part_number", ""),
        "supplier_id": None,
        "supplier_name": item.get("supplier_name", ""),
        "unit": item.get("unit", "PCS"),
        "quantity": quantity,
        "loss_rate": "",
        "gross_quantity": quantity,
        "remark": item.get("remark", ""),
        "created_at": item.get("created_at", ""),
    }
