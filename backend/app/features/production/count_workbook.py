from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from typing import Any

from .count_models import InventoryCountEntry, InventoryCountRecord


@dataclass
class WorkbookParseResult:
    entries: list[InventoryCountEntry] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def excel_text(value: Any) -> str:
    text = str(value or "")
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def _read_excel_text(value: Any) -> str:
    text = str(value or "").strip()
    return text[1:] if len(text) > 1 and text[0] == "'" and text[1] in "=+-@" else text


def _openpyxl():
    try:
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Alignment, Font, PatternFill, Protection
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("缺少openpyxl依赖，无法处理盘点Excel") from exc
    return Workbook, load_workbook, Alignment, Font, PatternFill, Protection


def _save(workbook) -> bytes:
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _style_sheet(sheet, widths: dict[str, float]) -> None:
    _, _, Alignment, Font, PatternFill, _ = _openpyxl()
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    for cell in sheet[4]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.freeze_panes = "A5"
    sheet.auto_filter.ref = sheet.dimensions
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width


def build_inventory_dashboard_workbook(payload: dict[str, Any]) -> bytes:
    Workbook, _, _, Font, PatternFill, _ = _openpyxl()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "库存看板"
    sheet.append(["库存看板导出"])
    sheet.append(["有库存物料种数", payload["summary"]["positive_item_count"]])
    totals = "；".join(f"{unit}: {quantity}" for unit, quantity in payload["summary"]["totals_by_unit"].items())
    sheet.append(["按单位汇总", totals])
    headers = ["类别", "物料编码", "规格", "供应商", "单位", "当前库存", "最近变动"]
    sheet.append(headers)
    for row in payload["items"]:
        sheet.append(
            [
                excel_text(row["name"]),
                excel_text(row["code"]),
                excel_text(row["specification"]),
                excel_text(row["supplier_name"]),
                excel_text(row["unit"]),
                float(row["quantity"]),
                row["last_movement_at"],
            ]
        )
    _style_sheet(sheet, {"A": 14, "B": 24, "C": 24, "D": 24, "E": 10, "F": 14, "G": 22})
    sheet["A1"].font = Font(bold=True, size=15)
    sheet["A1"].fill = PatternFill("solid", fgColor="B4C6E7")
    return _save(workbook)


def build_count_template(count: InventoryCountRecord) -> bytes:
    Workbook, _, _, Font, PatternFill, Protection = _openpyxl()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "盘点明细"
    sheet.append(["盘点主题", excel_text(count.title)])
    sheet.append(["盘点单号", count.count_no])
    sheet.append(["盘点模式", count.mode])
    headers = ["盘点明细ID", "物料ID", "类别", "物料编码", "规格", "供应商", "单位"]
    if count.mode == "明盘":
        headers.append("账面数量")
    headers.extend(["实盘数量", "盘点备注"])
    sheet.append(headers)
    for item in count.items:
        row = [
            item["id"],
            item["item_id"],
            excel_text(item["item_name"]),
            excel_text(item["item_code"]),
            excel_text(item["item_specification"]),
            excel_text(item["supplier_name"]),
            excel_text(item["item_unit"]),
        ]
        if count.mode == "明盘":
            row.append(float(item["snapshot_quantity"]))
        row.extend([None, excel_text(item.get("count_note", ""))])
        sheet.append(row)
    _style_sheet(sheet, {"A": 15, "B": 12, "C": 12, "D": 24, "E": 24, "F": 24, "G": 10, "H": 14, "I": 14, "J": 28})
    actual_column = headers.index("实盘数量") + 1
    note_column = headers.index("盘点备注") + 1
    for row_number in range(5, sheet.max_row + 1):
        sheet.cell(row_number, actual_column).protection = Protection(locked=False)
        sheet.cell(row_number, note_column).protection = Protection(locked=False)
    sheet.protection.sheet = True
    sheet.protection.password = "inventory-count"
    sheet["A1"].font = Font(bold=True, size=14)
    sheet["A1"].fill = PatternFill("solid", fgColor="B4C6E7")
    return _save(workbook)


def parse_count_workbook(content: bytes, count: InventoryCountRecord) -> WorkbookParseResult:
    _, load_workbook, _, _, _, _ = _openpyxl()
    errors: list[str] = []
    try:
        workbook = load_workbook(BytesIO(content), data_only=True)
    except Exception:
        return WorkbookParseResult(errors=["Excel文件无法读取"])
    if "盘点明细" not in workbook.sheetnames:
        return WorkbookParseResult(errors=["缺少“盘点明细”工作表"])
    sheet = workbook["盘点明细"]
    if str(sheet["B2"].value or "").strip() != count.count_no:
        return WorkbookParseResult(errors=["盘点单号不匹配"])
    headers = [str(cell.value or "").strip() for cell in sheet[4]]
    required = ["盘点明细ID", "物料ID", "类别", "物料编码", "规格", "供应商", "单位", "实盘数量", "盘点备注"]
    missing_headers = [header for header in required if header not in headers]
    if missing_headers:
        return WorkbookParseResult(errors=[f"缺少列：{'、'.join(missing_headers)}"])
    indexes = {name: headers.index(name) + 1 for name in required}
    expected = {int(item["id"]): item for item in count.items}
    seen: set[int] = set()
    entries: list[InventoryCountEntry] = []
    for row_number in range(5, sheet.max_row + 1):
        raw_detail_id = sheet.cell(row_number, indexes["盘点明细ID"]).value
        if raw_detail_id in (None, ""):
            continue
        try:
            detail_id = int(raw_detail_id)
            item_id = int(sheet.cell(row_number, indexes["物料ID"]).value)
        except (TypeError, ValueError):
            errors.append(f"第{row_number}行：盘点明细ID或物料ID无效")
            continue
        if detail_id in seen:
            errors.append(f"第{row_number}行：盘点明细重复")
            continue
        seen.add(detail_id)
        expected_item = expected.get(detail_id)
        if expected_item is None or int(expected_item["item_id"]) != item_id:
            errors.append(f"第{row_number}行：物料不属于本盘点单")
            continue
        reference_pairs = (
            ("类别", "item_name"),
            ("物料编码", "item_code"),
            ("规格", "item_specification"),
            ("供应商", "supplier_name"),
            ("单位", "item_unit"),
        )
        if any(
            _read_excel_text(sheet.cell(row_number, indexes[label]).value) != str(expected_item[field] or "").strip()
            for label, field in reference_pairs
        ):
            errors.append(f"第{row_number}行：物料参考信息被修改")
            continue
        entry = InventoryCountEntry.from_dict(
            {
                "item_id": item_id,
                "actual_quantity": sheet.cell(row_number, indexes["实盘数量"]).value,
                "count_note": _read_excel_text(sheet.cell(row_number, indexes["盘点备注"]).value),
            }
        )
        try:
            entry.validate_required()
        except ValueError as exc:
            errors.append(f"第{row_number}行：{exc}")
            continue
        entries.append(entry)
    missing_ids = set(expected) - seen
    if missing_ids:
        errors.append(f"缺少{len(missing_ids)}条盘点物料")
    if errors:
        return WorkbookParseResult(errors=errors)
    return WorkbookParseResult(entries=entries)


def build_count_result_workbook(count: InventoryCountRecord) -> bytes:
    Workbook, _, _, Font, PatternFill, _ = _openpyxl()
    workbook = Workbook()
    detail = workbook.active
    detail.title = "盘点结果"
    detail.append(["盘点单号", count.count_no])
    detail.append(["盘点主题", excel_text(count.title)])
    detail.append(["状态", count.status])
    headers = ["类别", "物料编码", "规格", "供应商", "单位", "快照数量", "实盘时点账面数", "实盘数量", "差异", "盘点人", "盘点时间", "备注"]
    detail.append(headers)
    for item in count.items:
        detail.append(
            [
                excel_text(item["item_name"]), excel_text(item["item_code"]), excel_text(item["item_specification"]), excel_text(item["supplier_name"]), excel_text(item["item_unit"]),
                float(item["snapshot_quantity"]),
                float(item["book_quantity_at_count"]) if item["book_quantity_at_count"] != "" else None,
                float(item["actual_quantity"]) if item["actual_quantity"] != "" else None,
                float(item["difference_quantity"]) if item["difference_quantity"] != "" else None,
                excel_text(item["counted_by_name"]), item["counted_at"], excel_text(item["count_note"]),
            ]
        )
    _style_sheet(detail, {"A": 12, "B": 24, "C": 22, "D": 22, "E": 10, "F": 14, "G": 18, "H": 14, "I": 12, "J": 14, "K": 22, "L": 28})
    events = workbook.create_sheet("操作记录")
    events.append(["事件", "原状态", "新状态", "操作人", "时间", "备注"])
    for event in count.events:
        events.append([excel_text(event["event_type"]), event["from_status"], event["to_status"], excel_text(event["operator_name"]), event["created_at"], excel_text(event["note"])])
    for cell in events[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="D9EAF7")
    events.freeze_panes = "A2"
    return _save(workbook)
