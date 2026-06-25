from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Body, Depends, File, UploadFile
from fastapi.responses import JSONResponse

from ...core.paths import DB_PATH, OUTPUT_DIR, STAMP_IMAGE, TEMPLATE_DOCX, UPLOAD_DIR
from ...shared.files import safe_filename
from .generator import generate_docx, output_stem_for_draft
from .models import GeneratedFiles, OrderDraft, OrderRecord
from .parser import parse_order_pdf
from .storage import OrderStore


router = APIRouter(prefix="/contracts", tags=["contracts"])


def create_contract_router(store: OrderStore | None = None, require_permission: Callable[[str], Any] | None = None) -> APIRouter:
    contract_store = store or OrderStore(DB_PATH)
    module_router = APIRouter(prefix="/contracts", tags=["contracts"])
    can = require_permission or (lambda _: lambda: None)

    @module_router.get("/orders", dependencies=[Depends(can("nav_contract_history"))])
    def list_orders() -> dict:
        return {"orders": [record.to_dict() for record in contract_store.list_orders()]}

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
            "message": None if record.draft else "旧记录缺少可编辑草稿，请重新上传生成后再编辑。",
        }

    @module_router.post("/parse", dependencies=[Depends(can("nav_contract_new"))])
    async def parse_order(file: Optional[UploadFile] = File(None)) -> Any:
        if file is None or not file.filename:
            return JSONResponse({"error": "请上传 PDF 文件"}, status_code=400)

        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        filename = safe_filename(file.filename)
        upload_path = UPLOAD_DIR / filename
        with upload_path.open("wb") as handle:
            shutil.copyfileobj(file.file, handle)

        draft = parse_order_pdf(upload_path)
        draft.source_pdf = filename
        return {"draft": draft.to_dict()}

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
            return JSONResponse({"error": "旧记录缺少可编辑草稿，请重新上传生成后再编辑。"}, status_code=422)

        draft = OrderDraft.from_dict(payload.get("draft", {}))
        if not draft.source_pdf:
            draft.source_pdf = existing.source_pdf
        apply_buyer_stamp = bool(payload.get("apply_buyer_stamp", False))

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stem = safe_filename(output_stem_for_draft(draft))
        docx_path = OUTPUT_DIR / f"{stem}.docx"
        try:
            generate_docx(draft, TEMPLATE_DOCX, docx_path, stamp_path=STAMP_IMAGE if apply_buyer_stamp else None)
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

    return module_router


def generated_file_path(raw_name: str) -> Path:
    return OUTPUT_DIR / safe_filename(raw_name)
