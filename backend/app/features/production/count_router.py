from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile

from ...core.database import DatabaseConfig
from ...shared.files import safe_filename
from ...shared.pagination import paginated_payload
from .count_models import InventoryCountDraft, InventoryCountEntry, InventoryCountRecord
from .count_storage import InventoryCountStore
from .count_workbook import (
    build_count_result_workbook,
    build_count_template,
    build_inventory_dashboard_workbook,
    parse_count_workbook,
)


XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 10_000


def create_inventory_count_router(
    inventory_database: Path | DatabaseConfig,
    can: Callable[[str], Any],
    list_active_users: Callable[[], list[dict[str, Any]]],
    supplier_names: Callable[[], dict[int, str]],
) -> APIRouter:
    store = InventoryCountStore(inventory_database, supplier_names=supplier_names)
    router = APIRouter(tags=["inventory-count"])

    def user_identity(user: dict[str, Any]) -> tuple[int, str]:
        return int(user["id"]), str(user.get("name") or user.get("username") or "")

    def assignee(assignee_user_id: int) -> dict[str, Any]:
        match = next((item for item in list_active_users() if int(item["id"]) == assignee_user_id), None)
        if match is None:
            raise HTTPException(status_code=422, detail="盘点负责人不存在或已停用")
        return match

    def payload(record: InventoryCountRecord) -> dict[str, Any]:
        result = record.to_dict()
        if record.mode == "盲盘" and record.status in ("盘点中", "已退回"):
            hidden = {"snapshot_quantity", "book_quantity_at_count", "difference_quantity"}
            result["items"] = [{key: value for key, value in item.items() if key not in hidden} for item in result["items"]]
        return result

    def value_error(exc: ValueError) -> HTTPException:
        status = 409 if "已被其他用户更新" in str(exc) else 422
        return HTTPException(status_code=status, detail=str(exc))

    def xlsx_response(content: bytes, filename: str) -> Response:
        cleaned = safe_filename(filename) + ".xlsx"
        encoded = quote(cleaned)
        return Response(
            content,
            media_type=XLSX_MEDIA_TYPE,
            headers={"Content-Disposition": f"attachment; filename=inventory-count.xlsx; filename*=UTF-8''{encoded}"},
        )

    @router.get("/inventory-count-assignees")
    def count_assignees(_: dict[str, Any] = Depends(can("action_inventory_count_create"))) -> dict[str, Any]:
        return {"items": list_active_users()}

    @router.get("/inventory-dashboard")
    def dashboard(
        keyword: str = "",
        stock_status: str = "positive",
        categories: list[str] = Query(default=[]),
        supplier_ids: list[int] = Query(default=[]),
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        _: dict[str, Any] = Depends(can("nav_production_inventory_count")),
    ) -> dict[str, Any]:
        try:
            return store.inventory_dashboard(keyword, stock_status, categories, supplier_ids, page=page, page_size=page_size)
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.get("/inventory-count-options")
    def count_options(_: dict[str, Any] = Depends(can("nav_production_inventory_count"))) -> dict[str, Any]:
        return store.filter_options()

    @router.get("/inventory-dashboard/export")
    def export_dashboard(
        keyword: str = "",
        stock_status: str = "positive",
        categories: list[str] = Query(default=[]),
        supplier_ids: list[int] = Query(default=[]),
        _: dict[str, Any] = Depends(can("action_inventory_count_export")),
    ) -> Response:
        try:
            result = store.inventory_dashboard(keyword, stock_status, categories, supplier_ids, paginate=False)
        except ValueError as exc:
            raise value_error(exc) from exc
        return xlsx_response(build_inventory_dashboard_workbook(result), "库存看板")

    @router.get("/inventory-counts")
    def list_counts(
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        q: str = "",
        status: str = "",
        _: dict[str, Any] = Depends(can("nav_production_inventory_count")),
    ) -> dict[str, Any]:
        items, total = store.list_counts_page(page=page, page_size=page_size, query=q, status=status)
        return paginated_payload([payload(item) for item in items], total, page, page_size)

    @router.post("/inventory-counts")
    def create_count(
        data: dict = Body(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_create")),
    ) -> dict[str, Any]:
        try:
            draft = InventoryCountDraft.from_dict(data)
            selected = assignee(draft.assignee_user_id)
            user_id, user_name = user_identity(user)
            record = store.create_count(draft, user_id, user_name, selected["name"])
            return {"count": payload(record)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.get("/inventory-counts/{count_id}")
    def get_count(count_id: int, _: dict[str, Any] = Depends(can("nav_production_inventory_count"))) -> dict[str, Any]:
        record = store.get_count(count_id)
        if record is None:
            raise HTTPException(status_code=404, detail="盘点单不存在")
        return {"count": payload(record)}

    @router.post("/inventory-counts/{count_id}/start")
    def start_count(
        count_id: int,
        data: dict = Body(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_create")),
    ) -> dict[str, Any]:
        try:
            record = store.start_count(count_id, int(data.get("version", 0)), *user_identity(user))
            return {"count": payload(record)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.put("/inventory-counts/{count_id}/entries")
    def save_entries(
        count_id: int,
        data: dict = Body(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_entry")),
    ) -> dict[str, Any]:
        try:
            entries = [InventoryCountEntry.from_dict(item) for item in data.get("entries", [])]
            record = store.save_entries(count_id, int(data.get("version", 0)), *user_identity(user), entries)
            return {"count": payload(record)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.post("/inventory-counts/{count_id}/submit")
    def submit_count(
        count_id: int,
        data: dict = Body(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_submit")),
    ) -> dict[str, Any]:
        try:
            record = store.submit_count(count_id, int(data.get("version", 0)), *user_identity(user))
            return {"count": payload(record)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.post("/inventory-counts/{count_id}/return")
    def return_count(
        count_id: int,
        data: dict = Body(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_review")),
    ) -> dict[str, Any]:
        try:
            record = store.return_count(count_id, int(data.get("version", 0)), *user_identity(user), str(data.get("reason", "")))
            return {"count": payload(record)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.post("/inventory-counts/{count_id}/approve")
    def approve_count(
        count_id: int,
        data: dict = Body(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_review")),
    ) -> dict[str, Any]:
        try:
            record = store.approve_count(count_id, int(data.get("version", 0)), *user_identity(user), str(data.get("note", "")))
            return {"count": payload(record)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.post("/inventory-counts/{count_id}/void")
    def void_count(
        count_id: int,
        data: dict = Body(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_create")),
    ) -> dict[str, Any]:
        try:
            record = store.void_count(count_id, int(data.get("version", 0)), *user_identity(user), str(data.get("reason", "")))
            return {"count": payload(record)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.get("/inventory-counts/{count_id}/template")
    def count_template(count_id: int, _: dict[str, Any] = Depends(can("action_inventory_count_export"))) -> Response:
        record = store.get_count(count_id)
        if record is None:
            raise HTTPException(status_code=404, detail="盘点单不存在")
        if record.status not in ("盘点中", "已退回"):
            raise HTTPException(status_code=422, detail="当前状态不能导出盘点模板")
        return xlsx_response(build_count_template(record), f"盘点模板_{record.count_no}")

    @router.post("/inventory-counts/{count_id}/import")
    async def import_count(
        count_id: int,
        version: int,
        file: UploadFile = File(...),
        user: dict[str, Any] = Depends(can("action_inventory_count_entry")),
    ) -> dict[str, Any]:
        if not (file.filename or "").lower().endswith(".xlsx"):
            raise HTTPException(status_code=422, detail="只支持.xlsx盘点文件")
        content = await file.read(MAX_IMPORT_BYTES + 1)
        if len(content) > MAX_IMPORT_BYTES:
            raise HTTPException(status_code=422, detail="盘点文件不能超过5MB")
        record = store.get_count(count_id)
        if record is None:
            raise HTTPException(status_code=404, detail="盘点单不存在")
        parsed = parse_count_workbook(content, record)
        if parsed.errors:
            raise HTTPException(status_code=422, detail=parsed.errors)
        if len(parsed.entries) > MAX_IMPORT_ROWS:
            raise HTTPException(status_code=422, detail="盘点文件行数不能超过10000行")
        try:
            saved = store.save_entries(count_id, version, *user_identity(user), parsed.entries)
            return {"count": payload(saved)}
        except ValueError as exc:
            raise value_error(exc) from exc

    @router.get("/inventory-counts/{count_id}/export")
    def export_count(count_id: int, _: dict[str, Any] = Depends(can("action_inventory_count_export"))) -> Response:
        record = store.get_count(count_id)
        if record is None:
            raise HTTPException(status_code=404, detail="盘点单不存在")
        if record.status not in ("待审核", "已完成"):
            raise HTTPException(status_code=422, detail="盘点单提交后才能导出结果")
        return xlsx_response(build_count_result_workbook(record), f"盘点结果_{record.count_no}")

    return router
