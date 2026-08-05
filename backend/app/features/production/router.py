from __future__ import annotations

import shutil
import time
from io import BytesIO
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse

from ...core.database import DatabaseConfig
from ...core.paths import ATTACHMENT_DIR, INVENTORY_DB_PATH, SUPPLIERS_DB_PATH
from ...shared.files import safe_filename
from ...shared.pagination import paginated_payload
from ..reconciliation.storage import SupplierStore
from .models import FINISHED_GOODS_BUSINESS_TYPES, FINISHED_GOODS_STATUSES, INVENTORY_MOVEMENT_TYPES, INVENTORY_NAMES, INVENTORY_UNITS, SAMPLE_CATEGORIES, SAMPLE_DELIVERY_STATUSES, SAMPLE_MATERIAL_NAMES, SAMPLE_STATUSES, BomRecord, FinishedGoodsAttachment, FinishedGoodsRecord, InventoryItem, InventoryMovement, SampleRecord
from .storage import DuplicateBomError, DuplicateInventoryCodeError, InventoryStore
from .count_router import create_inventory_count_router


def create_production_router(
    inventory_db_path: Path | DatabaseConfig = INVENTORY_DB_PATH,
    suppliers_db_path: Path | DatabaseConfig = SUPPLIERS_DB_PATH,
    require_permission: Callable[[str], Any] | None = None,
    list_active_users: Callable[[], list[dict[str, Any]]] | None = None,
) -> APIRouter:
    inventory_store = InventoryStore(inventory_db_path)
    supplier_store = SupplierStore(suppliers_db_path)
    inventory_store.migrate_mysql_supplier_ids([supplier.to_dict() for supplier in supplier_store.list_suppliers()])
    router = APIRouter(prefix="/production", tags=["production"])
    can = require_permission or (lambda _: lambda: None)
    router.include_router(
        create_inventory_count_router(
            inventory_db_path,
            can,
            list_active_users or (lambda: []),
            lambda: {supplier.id: supplier.company_name for supplier in supplier_store.list_suppliers() if supplier.id is not None},
        )
    )

    @router.get("/inventory-names", dependencies=[Depends(can("nav_production_inventory"))])
    def list_inventory_names() -> dict[str, Any]:
        return {"items": list(INVENTORY_NAMES)}

    @router.get("/inventory-units", dependencies=[Depends(can("nav_production_inventory"))])
    def list_inventory_units() -> dict[str, Any]:
        return {"items": list(INVENTORY_UNITS)}

    @router.get("/inventory-movement-types", dependencies=[Depends(can("nav_production_movements"))])
    def list_inventory_movement_types() -> dict[str, Any]:
        return {"items": list(INVENTORY_MOVEMENT_TYPES)}

    @router.get("/inventory-movement-items", dependencies=[Depends(can("nav_production_movements"))])
    def list_inventory_movement_items() -> dict[str, Any]:
        return {"items": _inventory_payloads(inventory_store.list_items(), supplier_store)}

    @router.get("/finished-goods-business-types", dependencies=[Depends(can("nav_production_finished_goods"))])
    def list_finished_goods_business_types() -> dict[str, Any]:
        return {"items": list(FINISHED_GOODS_BUSINESS_TYPES)}

    @router.get("/finished-goods-statuses", dependencies=[Depends(can("nav_production_finished_goods"))])
    def list_finished_goods_statuses() -> dict[str, Any]:
        return {"items": list(FINISHED_GOODS_STATUSES)}

    @router.get("/sample-material-names", dependencies=[Depends(can("nav_production_samples"))])
    def list_sample_material_names() -> dict[str, Any]:
        return {"items": list(SAMPLE_MATERIAL_NAMES)}

    @router.get("/sample-categories", dependencies=[Depends(can("nav_production_samples"))])
    def list_sample_categories() -> dict[str, Any]:
        return {"items": list(SAMPLE_CATEGORIES)}

    @router.get("/sample-statuses", dependencies=[Depends(can("nav_production_samples"))])
    def list_sample_statuses() -> dict[str, Any]:
        return {"items": list(SAMPLE_DELIVERY_STATUSES)}

    @router.get("/sample-production-statuses", dependencies=[Depends(can("nav_production_samples"))])
    def list_sample_production_statuses() -> dict[str, Any]:
        return {"items": list(SAMPLE_STATUSES)}

    @router.get("/inventory-items", dependencies=[Depends(can("nav_production_inventory"))])
    def list_inventory_items(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        all: bool = False,
    ) -> dict[str, Any]:
        if all:
            return {"items": _inventory_payloads(inventory_store.list_items(), supplier_store)}
        supplier_ids = _matching_supplier_ids(q, supplier_store)
        items, total = inventory_store.list_items_page(page=page, page_size=page_size, query=q, supplier_ids=supplier_ids)
        return paginated_payload(_inventory_payloads(items, supplier_store), total, page, page_size)

    @router.get("/boms", dependencies=[Depends(can("nav_production_bom"))])
    def list_boms(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
    ) -> dict[str, Any]:
        items, total = inventory_store.list_bom_summaries(page=page, page_size=page_size, query=q)
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    @router.get("/samples", dependencies=[Depends(can("nav_production_samples"))])
    def list_samples(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        status: str = "",
    ) -> dict[str, Any]:
        items, total = inventory_store.list_samples_page(
            page=page,
            page_size=page_size,
            query=q,
            status_filter=status,
            supplier_ids=_matching_supplier_ids(q, supplier_store),
        )
        return paginated_payload(_sample_payloads(items, supplier_store), total, page, page_size)

    @router.get("/inventory-movements", dependencies=[Depends(can("nav_production_movements"))])
    def list_inventory_movements(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        movement_type: str = "",
        business_date: str = "",
    ) -> dict[str, Any]:
        items, total = inventory_store.list_inventory_movements_page(
            page=page,
            page_size=page_size,
            query=q,
            movement_type=movement_type,
            business_date=business_date,
        )
        return paginated_payload([movement.to_dict() for movement in items], total, page, page_size)

    @router.get("/finished-goods-records", dependencies=[Depends(can("nav_production_finished_goods"))])
    def list_finished_goods_records(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        product: str = "",
        business_type: str = "",
        status: str = "",
        date_from: str = "",
        date_to: str = "",
        issue_reason: str = "",
    ) -> dict[str, Any]:
        items, total, summary, customer_summary, product_summary, reason_summary = inventory_store.list_finished_goods_records_page(
            page=page,
            page_size=page_size,
            query=q,
            product=product,
            business_type=business_type,
            status=status,
            date_from=date_from,
            date_to=date_to,
            issue_reason=issue_reason,
        )
        payload = paginated_payload([record.to_dict() for record in items], total, page, page_size)
        payload.update(
            {
                "summary": summary,
                "customer_summary": customer_summary,
                "product_summary": product_summary,
                "reason_summary": reason_summary,
            }
        )
        return payload

    @router.get("/finished-goods-records/customer-names", dependencies=[Depends(can("nav_production_finished_goods"))])
    def list_finished_goods_customer_names(q: str = "") -> dict[str, Any]:
        return {"items": inventory_store.list_finished_goods_customer_names(q)}

    @router.get(
        "/finished-goods-records/export",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_export"))],
    )
    def export_finished_goods_records(
        q: str = "",
        product: str = "",
        business_type: str = "",
        status: str = "",
        date_from: str = "",
        date_to: str = "",
        issue_reason: str = "",
    ) -> Response:
        rows = inventory_store.list_finished_goods_export_rows(
            query=q,
            product=product,
            business_type=business_type,
            status=status,
            date_from=date_from,
            date_to=date_to,
            issue_reason=issue_reason,
        )
        content = _build_finished_goods_workbook(rows)
        filename = "finished-goods-records.xlsx"
        encoded = quote(filename)
        return Response(
            content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}; filename*=UTF-8''{encoded}"},
        )

    @router.get("/finished-goods-records/{record_id}", dependencies=[Depends(can("nav_production_finished_goods"))])
    def get_finished_goods_record(record_id: int) -> dict[str, Any]:
        record = inventory_store.get_finished_goods_record(record_id)
        if record is None:
            raise HTTPException(status_code=404, detail="成品流转记录不存在")
        return {"record": record.to_dict(), "attachments": [attachment.to_dict() for attachment in inventory_store.list_finished_goods_attachments(record_id)]}

    @router.get("/boms/{bom_id}", dependencies=[Depends(can("nav_production_bom"))])
    def get_bom(bom_id: int) -> dict[str, Any]:
        bom = inventory_store.get_bom(bom_id)
        if bom is None:
            raise HTTPException(status_code=404, detail="BOM不存在")
        return {"bom": bom.to_dict()}

    @router.get("/boms/{bom_id}/expand", dependencies=[Depends(can("nav_production_bom"))])
    def expand_bom(bom_id: int, quantity: str = "1") -> dict[str, Any]:
        try:
            items = inventory_store.expand_bom(bom_id, quantity)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not items and inventory_store.get_bom(bom_id) is None:
            raise HTTPException(status_code=404, detail="BOM不存在")
        return {"items": items}

    @router.get("/boms/{bom_id}/download", dependencies=[Depends(can("nav_production_bom"))])
    def download_bom(bom_id: int, quantity: str = "1") -> Response:
        bom = inventory_store.get_bom(bom_id)
        if bom is None:
            raise HTTPException(status_code=404, detail="BOM不存在")
        try:
            expanded = inventory_store.expand_bom(bom_id, quantity)
            content = _build_bom_workbook(bom.to_dict(), expanded, quantity)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        stem = _bom_download_filename(bom.to_dict())
        encoded = quote(stem)
        return Response(
            content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={stem}; filename*=UTF-8''{encoded}"},
        )

    @router.post(
        "/boms",
        dependencies=[Depends(can("nav_production_bom")), Depends(can("action_bom_save"))],
    )
    def create_bom(payload: dict = Body(...)) -> dict[str, Any]:
        try:
            bom = inventory_store.create_bom(BomRecord.from_dict(payload))
        except DuplicateBomError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"bom": bom.to_dict()}

    @router.post(
        "/samples",
        dependencies=[Depends(can("nav_production_samples")), Depends(can("action_sample_save"))],
    )
    def create_sample(payload: dict = Body(...)) -> dict[str, Any]:
        try:
            draft = SampleRecord.from_dict(payload)
            _validate_sample_suppliers(draft, supplier_store)
            sample = inventory_store.create_sample(draft)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"sample": _sample_payloads([sample], supplier_store)[0]}

    @router.post(
        "/inventory-movements",
        dependencies=[Depends(can("nav_production_movements")), Depends(can("action_inventory_movement_save"))],
    )
    def create_inventory_movement(payload: dict = Body(...)) -> dict[str, Any]:
        try:
            movement = inventory_store.create_inventory_movement(InventoryMovement.from_dict(payload))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"movement": movement.to_dict()}

    @router.post(
        "/finished-goods-records",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_save"))],
    )
    def create_finished_goods_record(payload: dict = Body(...)) -> dict[str, Any]:
        try:
            record = inventory_store.create_finished_goods_record(FinishedGoodsRecord.from_dict(payload))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"record": record.to_dict()}

    @router.patch(
        "/boms/{bom_id}",
        dependencies=[Depends(can("nav_production_bom")), Depends(can("action_bom_save"))],
    )
    def update_bom(bom_id: int, payload: dict = Body(...)) -> dict[str, Any]:
        try:
            bom = inventory_store.update_bom(bom_id, BomRecord.from_dict(payload))
        except DuplicateBomError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if bom is None:
            raise HTTPException(status_code=404, detail="BOM不存在")
        return {"bom": bom.to_dict()}

    @router.patch(
        "/samples/{sample_id}",
        dependencies=[Depends(can("nav_production_samples")), Depends(can("action_sample_save"))],
    )
    def update_sample(sample_id: int, payload: dict = Body(...)) -> dict[str, Any]:
        try:
            draft = SampleRecord.from_dict(payload)
            _validate_sample_suppliers(draft, supplier_store)
            sample = inventory_store.update_sample(sample_id, draft)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if sample is None:
            raise HTTPException(status_code=404, detail="样品登记不存在")
        return {"sample": _sample_payloads([sample], supplier_store)[0]}

    @router.patch(
        "/finished-goods-records/{record_id}",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_save"))],
    )
    def update_finished_goods_record(record_id: int, payload: dict = Body(...)) -> dict[str, Any]:
        try:
            record = inventory_store.update_finished_goods_record(record_id, FinishedGoodsRecord.from_dict(payload))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if record is None:
            raise HTTPException(status_code=404, detail="成品流转记录不存在")
        return {"record": record.to_dict()}

    @router.post(
        "/finished-goods-records/{record_id}/confirm",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_confirm"))],
    )
    def confirm_finished_goods_record(record_id: int) -> dict[str, Any]:
        try:
            record = inventory_store.set_finished_goods_status(record_id, "已确认")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if record is None:
            raise HTTPException(status_code=404, detail="成品流转记录不存在")
        return {"record": record.to_dict()}

    @router.post(
        "/finished-goods-records/{record_id}/void",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_void"))],
    )
    def void_finished_goods_record(record_id: int) -> dict[str, Any]:
        try:
            record = inventory_store.set_finished_goods_status(record_id, "已作废")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if record is None:
            raise HTTPException(status_code=404, detail="成品流转记录不存在")
        return {"record": record.to_dict()}

    @router.delete(
        "/boms/{bom_id}",
        dependencies=[Depends(can("nav_production_bom")), Depends(can("action_bom_delete"))],
    )
    def delete_bom(bom_id: int) -> dict[str, bool]:
        if not inventory_store.delete_bom(bom_id):
            raise HTTPException(status_code=404, detail="BOM不存在")
        return {"ok": True}

    @router.delete(
        "/samples/{sample_id}",
        dependencies=[Depends(can("nav_production_samples")), Depends(can("action_sample_delete"))],
    )
    def delete_sample(sample_id: int) -> dict[str, bool]:
        if not inventory_store.delete_sample(sample_id):
            raise HTTPException(status_code=404, detail="样品登记不存在")
        return {"ok": True}

    @router.delete(
        "/inventory-movements/{movement_id}",
        dependencies=[Depends(can("nav_production_movements")), Depends(can("action_inventory_movement_delete"))],
    )
    def delete_inventory_movement(movement_id: int) -> dict[str, bool]:
        try:
            deleted = inventory_store.delete_inventory_movement(movement_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="出入库流水不存在")
        return {"ok": True}

    @router.delete(
        "/finished-goods-records/{record_id}",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_delete"))],
    )
    def delete_finished_goods_record(record_id: int) -> dict[str, bool]:
        try:
            deleted = inventory_store.delete_finished_goods_record(record_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail="成品流转记录不存在")
        return {"ok": True}

    @router.get(
        "/finished-goods-records/{record_id}/attachments",
        dependencies=[Depends(can("nav_production_finished_goods"))],
    )
    def list_finished_goods_attachments(record_id: int) -> dict[str, Any]:
        if inventory_store.get_finished_goods_record(record_id) is None:
            raise HTTPException(status_code=404, detail="成品流转记录不存在")
        return {"items": [attachment.to_dict() for attachment in inventory_store.list_finished_goods_attachments(record_id)]}

    @router.post(
        "/finished-goods-records/{record_id}/attachments",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_attachment"))],
    )
    async def upload_finished_goods_attachment(record_id: int, file: UploadFile = File(...)) -> dict[str, Any]:
        if inventory_store.get_finished_goods_record(record_id) is None:
            raise HTTPException(status_code=404, detail="成品流转记录不存在")
        if not file.filename:
            raise HTTPException(status_code=422, detail="请选择要上传的文件")
        ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)
        filename = safe_filename(file.filename)
        stored_filename = f"finished-goods-{record_id}-{int(time.time() * 1000)}-{filename}"
        attachment_path = ATTACHMENT_DIR / stored_filename
        with attachment_path.open("wb") as handle:
            shutil.copyfileobj(file.file, handle)
        attachment = inventory_store.save_finished_goods_attachment(
            FinishedGoodsAttachment(record_id=record_id, filename=filename, stored_filename=stored_filename)
        )
        return {"attachment": attachment.to_dict()}

    @router.get(
        "/finished-goods-records/{record_id}/attachments/{attachment_id}/download",
        dependencies=[Depends(can("nav_production_finished_goods"))],
    )
    def download_finished_goods_attachment(record_id: int, attachment_id: int) -> FileResponse:
        attachment = next(
            (item for item in inventory_store.list_finished_goods_attachments(record_id) if item.id == attachment_id),
            None,
        )
        if attachment is None:
            raise HTTPException(status_code=404, detail="附件不存在")
        path = ATTACHMENT_DIR / safe_filename(attachment.stored_filename)
        if not path.exists():
            raise HTTPException(status_code=404, detail="附件文件不存在")
        return FileResponse(path, media_type="application/octet-stream", filename=attachment.filename)

    @router.delete(
        "/finished-goods-records/{record_id}/attachments/{attachment_id}",
        dependencies=[Depends(can("nav_production_finished_goods")), Depends(can("action_finished_goods_attachment"))],
    )
    def delete_finished_goods_attachment(record_id: int, attachment_id: int) -> dict[str, bool]:
        attachment = inventory_store.delete_finished_goods_attachment(record_id, attachment_id)
        if attachment is None:
            raise HTTPException(status_code=404, detail="附件不存在")
        path = ATTACHMENT_DIR / safe_filename(attachment.stored_filename)
        if path.exists():
            path.unlink()
        return {"ok": True}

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
        return {"item": _inventory_payloads([saved], supplier_store)[0]}

    @router.patch(
        "/inventory-items/{item_id}",
        dependencies=[Depends(can("nav_production_inventory")), Depends(can("action_inventory_save"))],
    )
    def update_inventory_item(item_id: int, payload: dict = Body(...)) -> dict[str, Any]:
        existing = inventory_store.get_item(item_id)
        if existing is None:
            raise HTTPException(status_code=404, detail="存货不存在")
        try:
            item = _item_from_payload({**payload, "quantity": payload.get("quantity", existing.quantity)}, supplier_store)
            saved = inventory_store.update_item(item_id, item)
        except DuplicateInventoryCodeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if saved is None:
            raise HTTPException(status_code=404, detail="存货不存在")
        return {"item": _inventory_payloads([saved], supplier_store)[0]}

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


def _inventory_payloads(items: list[InventoryItem], supplier_store: SupplierStore) -> list[dict[str, Any]]:
    names = supplier_store.names_by_ids({item.supplier_id for item in items})
    payloads: list[dict[str, Any]] = []
    for item in items:
        item.supplier_name = names.get(item.supplier_id, "")
        payloads.append(item.to_dict())
    return payloads


def _matching_supplier_ids(query: str, supplier_store: SupplierStore) -> list[int]:
    keyword = query.strip().lower()
    if not keyword:
        return []
    return [
        int(supplier.id)
        for supplier in supplier_store.list_suppliers()
        if supplier.id is not None and keyword in supplier.company_name.lower()
    ]


def _validate_sample_suppliers(sample: SampleRecord, supplier_store: SupplierStore) -> None:
    supplier_ids = {item.supplier_id for item in sample.materials if item.supplier_id is not None}
    names = supplier_store.names_by_ids({int(value) for value in supplier_ids})
    if set(names) != supplier_ids:
        raise HTTPException(status_code=422, detail="供应商不存在")


def _sample_payloads(samples: list[SampleRecord], supplier_store: SupplierStore) -> list[dict[str, Any]]:
    supplier_ids = {
        int(material.supplier_id)
        for sample in samples
        for material in sample.materials
        if material.supplier_id is not None
    }
    names = supplier_store.names_by_ids(supplier_ids)
    payloads: list[dict[str, Any]] = []
    for sample in samples:
        for material in sample.materials:
            material.supplier_name = names.get(int(material.supplier_id), "") if material.supplier_id is not None else ""
        payloads.append(sample.to_dict())
    return payloads


def _build_finished_goods_workbook(rows: list[dict[str, Any]]) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - deployment dependency guard
        raise RuntimeError("缺少openpyxl依赖，无法导出成品流转 Excel") from exc

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "成品流转明细"
    headers = [
        "流水号",
        "业务类型",
        "状态",
        "业务日期",
        "单号",
        "客户名称",
        "联系人",
        "联系电话",
        "经办人",
        "售后原因/问题描述",
        "单据备注",
        "产品名称",
        "产品型号/规格",
        "类别",
        "数量",
        "单位",
        "明细备注",
    ]
    sheet.append(headers)
    for row in rows:
        sheet.append(
            [
                row.get("record_no", ""),
                row.get("business_type", ""),
                row.get("status", ""),
                row.get("business_date", ""),
                row.get("document_no", ""),
                row.get("customer_name", ""),
                row.get("contact_name", ""),
                row.get("contact_phone", ""),
                row.get("operator", ""),
                row.get("issue_reason", ""),
                row.get("record_remark", ""),
                row.get("product_name", ""),
                row.get("product_model", ""),
                row.get("product_category", ""),
                _number_or_text(row.get("quantity", "")),
                row.get("unit", ""),
                row.get("item_remark", ""),
            ]
        )
    header_fill = PatternFill("solid", fgColor="D7E6F7")
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = Font(bold=True, color="1F2937")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.freeze_panes = "A2"
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="center", wrap_text=False)
    for col_idx in range(1, sheet.max_column + 1):
        width = max(len(str(sheet.cell(row=row_idx, column=col_idx).value or "")) for row_idx in range(1, sheet.max_row + 1))
        sheet.column_dimensions[get_column_letter(col_idx)].width = min(max(width + 3, 10), 32)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _build_bom_workbook(bom: dict[str, Any], expanded: list[dict[str, Any]], quantity: str) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:  # pragma: no cover - deployment dependency guard
        raise RuntimeError("缺少openpyxl依赖，无法导出BOM Excel") from exc

    workbook = Workbook()
    detail = workbook.active
    detail.title = "BOM明细"
    demand = workbook.create_sheet("展开需求")
    title_fill = PatternFill("solid", fgColor="174B80")
    subtitle_fill = PatternFill("solid", fgColor="EAF2FB")
    header_fill = PatternFill("solid", fgColor="D7E6F7")
    section_fills = {
        "ZC": PatternFill("solid", fgColor="F3F8FF"),
        "LCM": PatternFill("solid", fgColor="F7FBF6"),
        "FOG": PatternFill("solid", fgColor="FFF8EC"),
        "COG": PatternFill("solid", fgColor="F7F2FF"),
        "POG": PatternFill("solid", fgColor="F4F7F9"),
    }
    header_font = Font(bold=True, color="1F2937")
    thin_border = Border(
        left=Side(style="thin", color="C7D2E0"),
        right=Side(style="thin", color="C7D2E0"),
        top=Side(style="thin", color="C7D2E0"),
        bottom=Side(style="thin", color="C7D2E0"),
    )

    detail.append(["BOM明细"])
    detail.append(["产品型号", _item_code_label(bom.get("parent_item")), "产品规格", _item_spec_label(bom.get("parent_item")), "备注", bom.get("remark", "")])
    detail.append(["父项编码", "父项类别", "子件编码", "子件规格", "子件类别", "单位用量", "损耗率%", "单位", "备注"])
    section_ranges: list[tuple[int, int, str]] = []
    for section in bom.get("sections", []):
        start_row = detail.max_row + 1
        parent = section.get("parent_item") or {}
        section_name = str(section.get("section", ""))
        level = _section_level(section_name)
        for component in section.get("components", []):
            child = component.get("component_item") or {}
            detail.append(
                [
                    parent.get("code", ""),
                    parent.get("name", ""),
                    f"{'    ' * (level - 1)}{child.get('code', '')}",
                    child.get("specification", ""),
                    child.get("name", ""),
                    _number_or_text(component.get("quantity", "")),
                    _number_or_text(component.get("loss_rate", "")),
                    child.get("unit", ""),
                    component.get("remark", ""),
                ]
            )
        end_row = detail.max_row
        if end_row >= start_row:
            section_ranges.append((start_row, end_row, section_name))

    demand.append(["展开需求"])
    demand.append(["产品型号", _item_code_label(bom.get("parent_item")), "产品规格", _item_spec_label(bom.get("parent_item")), "展开数量", _number_or_text(quantity)])
    demand.append(["层级", "物料编码", "物料规格", "物料类别", "单位用量", "损耗率%", "毛需求", "单位", "备注"])
    for row in expanded:
        item = row.get("item") or {}
        level = int(row.get("level") or 1)
        demand.append(
            [
                level,
                f"{'    ' * (level - 1)}{item.get('code', '')}",
                item.get("specification", ""),
                item.get("name", ""),
                _number_or_text(row.get("quantity", "")),
                _number_or_text(row.get("loss_rate", "")),
                _number_or_text(row.get("gross_quantity", "")),
                item.get("unit", ""),
                row.get("remark", ""),
            ]
        )

    for sheet in (detail, demand):
        sheet.freeze_panes = "A4"
        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=sheet.max_column)
        sheet["A1"].fill = title_fill
        sheet["A1"].font = Font(bold=True, size=15, color="FFFFFF")
        sheet["A1"].alignment = Alignment(horizontal="center")
        for cell in sheet[2]:
            cell.fill = subtitle_fill
            cell.font = Font(bold=True, color="1F2937")
        for cell in sheet[3]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
        for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row, max_col=sheet.max_column):
            for cell in row:
                cell.border = thin_border
                cell.alignment = Alignment(vertical="center", wrap_text=False)
        for col_idx in range(1, sheet.max_column + 1):
            width = max(len(str(sheet.cell(row=row_idx, column=col_idx).value or "")) for row_idx in range(1, sheet.max_row + 1))
            sheet.column_dimensions[get_column_letter(col_idx)].width = min(max(width + 3, 10), 28)
        sheet.row_dimensions[1].height = 24

    for start_row, end_row, section_name in section_ranges:
        fill = section_fills.get(section_name, PatternFill("solid", fgColor="FFFFFF"))
        for row_idx in range(start_row, end_row + 1):
            for col_idx in range(1, detail.max_column + 1):
                detail.cell(row=row_idx, column=col_idx).fill = fill
        if end_row > start_row:
            for col_idx in (1, 2):
                detail.merge_cells(start_row=start_row, start_column=col_idx, end_row=end_row, end_column=col_idx)
                detail.cell(row=start_row, column=col_idx).alignment = Alignment(horizontal="center", vertical="center")

    for row_idx in range(4, demand.max_row + 1):
        level = int(demand.cell(row=row_idx, column=1).value or 1)
        fill_color = "FFFFFF" if level % 2 else "F8FAFC"
        for col_idx in range(1, demand.max_column + 1):
            demand.cell(row=row_idx, column=col_idx).fill = PatternFill("solid", fgColor=fill_color)
        demand.cell(row=row_idx, column=1).alignment = Alignment(horizontal="center", vertical="center")

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _bom_download_filename(bom: dict[str, Any]) -> str:
    parent = bom.get("parent_item") or {}
    parent_code = str(parent.get("code") or bom.get("parent_item_id") or "").strip()
    product_model = str(bom.get("product_model") or "").strip()
    parts = [parent_code]
    if product_model and product_model not in parent_code and parent_code not in product_model:
        parts.append(product_model)
    stem = safe_filename("BOM_" + "_".join(part for part in parts if part))
    if len(stem) > 80:
        stem = stem[:80].rstrip("_- ")
    return f"{stem or 'BOM'}.xlsx"


def _item_label(item: dict[str, Any] | None) -> str:
    if not item:
        return ""
    spec = f" / {item.get('specification', '')}" if item.get("specification") else ""
    return f"{item.get('name', '')} · {item.get('code', '')}{spec}"


def _item_code_label(item: dict[str, Any] | None) -> str:
    if not item:
        return ""
    return f"{item.get('name', '')} · {item.get('code', '')}"


def _item_spec_label(item: dict[str, Any] | None) -> str:
    if not item:
        return ""
    return str(item.get("specification") or "")


def _number_or_text(value: Any) -> Any:
    text = str(value)
    try:
        return float(text)
    except (TypeError, ValueError):
        return value


def _section_level(section: str) -> int:
    levels = {"ZC": 1, "LCM": 2, "FOG": 3, "COG": 4, "POG": 5}
    return levels.get(section, 1)
