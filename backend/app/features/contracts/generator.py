from __future__ import annotations

import copy
import os
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docx.text.paragraph import Paragraph

from .models import OrderDraft


MONEY_QUANTUM = Decimal("0.01")
CN_DIGITS = "零壹贰叁肆伍陆柒捌玖"
TABLE_COLUMN_WIDTHS = (0.4125, 0.7146, 1.3243, 0.4396, 0.4486, 0.5896, 0.5826, 0.7701, 1.0785)
REQUIRED_DRAFT_FIELDS = (
    ("output_filename", "Word 文档名称"),
)
REQUIRED_HEADER_FIELDS = (
    ("order_number", "订单编号"),
    ("order_date", "下单日期"),
    ("customer_name", "客户"),
    ("product_size", "尺寸"),
    ("product_model", "型号"),
    ("order_type", "类型"),
    ("order_quantity", "订单数量"),
    ("delivery_date", "交期"),
)
REQUIRED_LINE_ITEM_FIELDS = (
    ("product_name", "物料名称"),
    ("description", "规格"),
    ("unit", "单位"),
    ("quantity", "数量"),
    ("unit_price", "单价"),
    ("delivery_date", "交期"),
)


def output_stem_for_draft(draft: OrderDraft) -> str:
    if draft.output_filename:
        return Path(draft.output_filename).stem
    if draft.source_pdf:
        return Path(draft.source_pdf).stem
    return draft.header.order_number or "processing-order"


def _money(value: str, label: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label}必须是数字。") from None
    if number < 0:
        raise ValueError(f"{label}不能为负数。")
    return number.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _quantity(value: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("数量必须是数字。") from None
    if number <= 0:
        raise ValueError("数量必须大于 0。")
    return number


def _format_money(value: Decimal) -> str:
    return format(value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP), ".2f")


def _format_doc_money(value: str) -> str:
    try:
        number = Decimal(str(value).strip()).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return value
    text = format(number, ".2f")
    return text[:-3] if text.endswith(".00") else text


def _integer_to_chinese(value: int) -> str:
    if value == 0:
        return "零"

    group_units = ("", "万", "亿", "兆")
    groups: list[int] = []
    while value:
        groups.append(value % 10000)
        value //= 10000

    result: list[str] = []
    pending_zero = False
    for group_index in range(len(groups) - 1, -1, -1):
        group = groups[group_index]
        if group == 0:
            pending_zero = bool(result)
            continue
        if pending_zero:
            result.append("零")
            pending_zero = False

        digits: list[str] = []
        zero = False
        for position, divisor in enumerate((1000, 100, 10, 1)):
            digit = group // divisor
            group %= divisor
            if digit:
                if zero:
                    digits.append("零")
                    zero = False
                digits.append(CN_DIGITS[digit] + ("仟", "佰", "拾", "")[position])
            elif digits:
                zero = True
        result.append("".join(digits) + group_units[group_index])

    return "".join(result)


def amount_to_chinese_upper(amount: Decimal) -> str:
    cents = int(amount.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP) * 100)
    integer, fraction = divmod(cents, 100)
    text = _integer_to_chinese(integer) + "元"
    jiao, fen = divmod(fraction, 10)
    if jiao:
        text += CN_DIGITS[jiao] + "角"
    if fen:
        text += CN_DIGITS[fen] + "分"
    if not fraction:
        text += "整"
    return text


def calculate_money_fields(draft: OrderDraft) -> None:
    if not draft.line_items:
        raise ValueError("没有订单明细，请先补充至少一条明细后再生成文件。")

    total = Decimal("0")
    for index, item in enumerate(draft.line_items, start=1):
        quantity = _quantity(item.quantity)
        unit_price = _money(item.unit_price, "单价")
        amount = quantity * unit_price
        item.index = item.index or str(index)
        item.amount = _format_money(amount)
        total += amount

    draft.total_amount = _format_money(total)
    draft.total_amount_upper = amount_to_chinese_upper(total)  # type: ignore[attr-defined]


def _require_text(value: str, message: str) -> None:
    if not str(value or "").strip():
        raise ValueError(message)


def validate_draft_for_generation(draft: OrderDraft) -> None:
    for field, label in REQUIRED_DRAFT_FIELDS:
        _require_text(getattr(draft, field), f"请填写{label}。")
    for field, label in REQUIRED_HEADER_FIELDS:
        _require_text(getattr(draft.header, field), f"请填写{label}。")
    for item_index, item in enumerate(draft.line_items, start=1):
        for field, label in REQUIRED_LINE_ITEM_FIELDS:
            _require_text(getattr(item, field), f"第{item_index}行请填写{label}。")
    calculate_money_fields(draft)


def generate_docx(
    draft: OrderDraft,
    template_path: str | Path,
    output_path: str | Path,
    stamp_path: str | Path | None = None,
) -> Path:
    validate_draft_for_generation(draft)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    doc = Document(str(template_path))
    _replace_header_text(doc, draft)
    _fill_items_table(doc, draft)
    if stamp_path:
        buyer_signature = _ensure_buyer_signature_area(doc, draft)
        _insert_buyer_stamp(buyer_signature, stamp_path)
    doc.save(output)
    return output


def _replace_header_text(doc, draft: OrderDraft) -> None:
    party = "supplier"
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text in {"采购订单", "加工订单", "委外加工订单"}:
            _set_paragraph_text(paragraph, "委外加工订单")
            continue
        if text.startswith(("供方：", "供货方:")) and "签名(盖章)" not in text:
            party = "supplier"
            _set_paragraph_text(paragraph, f"供方：{draft.header.supplier_name}")
            continue
        if text.startswith(("需方：", "采购方:", "采购方：")):
            party = "buyer"
            _set_paragraph_text(paragraph, f"需方：{draft.header.buyer_name}")
            continue
        if text.startswith("联系人"):
            contact = draft.header.supplier_contact if party == "supplier" else draft.header.buyer_contact
            _set_paragraph_text(paragraph, f"联系人：{contact}")
            continue
        if text.startswith(("电话", "Tel")):
            tel = draft.header.supplier_tel if party == "supplier" else draft.header.buyer_tel
            _set_paragraph_text(paragraph, f"电话：{tel}")
            continue
        if text.startswith(("地 址", "地址")):
            address = draft.header.supplier_address if party == "supplier" else draft.header.buyer_address
            label = "地 址" if party == "supplier" else "地址"
            _set_paragraph_text(paragraph, f"{label}：{address}")
            continue
        if text.startswith(("订单编号：", "订单編号:", "订单编号:")):
            _set_paragraph_text(paragraph, f"订单编号：{draft.header.order_number}")
            continue
        if text.startswith("下单日期"):
            _set_paragraph_text(paragraph, f"下单日期：{draft.header.order_date}")
            continue
    _ensure_order_date_paragraph(doc, draft)


def _fill_items_table(doc, draft: OrderDraft) -> None:
    table = _items_table(doc)
    if len(table.rows[0].cells) < 9:
        _ensure_nine_columns(table)
    _ensure_item_rows(table, len(draft.line_items))

    for row, item in zip(table.rows[1 : 1 + len(draft.line_items)], draft.line_items):
        values = [
            item.index,
            item.product_name,
            item.description,
            item.unit,
            item.quantity,
            item.unit_price,
            _format_doc_money(item.amount),
            item.delivery_date,
            item.remark,
        ]
        for cell, value in zip(row.cells, values):
            _set_cell_text(cell, value)

    notice_row = table.rows[1 + len(draft.line_items)]
    _set_cell_text(notice_row.cells[2], draft.remark)

    total_row = table.rows[2 + len(draft.line_items)]
    _set_cell_text(total_row.cells[2], getattr(draft, "total_amount_upper", ""))
    _set_cell_text(total_row.cells[6], _format_doc_money(draft.total_amount))


def _items_table(doc):
    for table in doc.tables:
        header = [cell.text.strip() for cell in table.rows[0].cells]
        if header[:3] == ["序号", "物料名称", "规格"]:
            return table
    return doc.tables[0]


def _ensure_order_date_paragraph(doc, draft: OrderDraft) -> None:
    if any(paragraph.text.strip().startswith("下单日期：") for paragraph in doc.paragraphs):
        return
    order_paragraph = next(
        (paragraph for paragraph in doc.paragraphs if paragraph.text.strip().startswith(("订单编号：", "订单編号:"))),
        None,
    )
    if order_paragraph is None:
        return
    new_paragraph = OxmlElement("w:p")
    order_paragraph._p.addnext(new_paragraph)
    inserted = Paragraph(new_paragraph, order_paragraph._parent)
    _set_paragraph_text(inserted, f"下单日期： {draft.header.order_date}")


def _ensure_nine_columns(table) -> None:
    while len(table.columns) < 9:
        table.add_column(Inches(1.0))


def _ensure_item_rows(table, item_count: int) -> None:
    template_row = table.rows[1]._tr
    notice_row = table.rows[-2]._tr
    current_item_rows = max(0, len(table.rows) - 3)
    for _ in range(item_count - current_item_rows):
        notice_row.addprevious(copy.deepcopy(template_row))
    for row in list(table.rows)[1 + item_count : -2]:
        table._tbl.remove(row._tr)


def _format_cell(cell, bold: bool = False, align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT) -> None:
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for paragraph in cell.paragraphs:
        paragraph.alignment = align
        paragraph.paragraph_format.space_before = 0
        paragraph.paragraph_format.space_after = 0
        paragraph.paragraph_format.line_spacing = 0.78
        for run in paragraph.runs:
            run.bold = bold
            run.font.size = Pt(8.5)


def _set_table_geometry(table) -> None:
    table.autofit = False
    for row in table.rows:
        _set_row_height(row, 280)
        for cell, width in zip(row.cells, TABLE_COLUMN_WIDTHS):
            cell.width = Inches(width)


def _set_row_height(row, height_twips: int) -> None:
    properties = row._tr.get_or_add_trPr()
    for existing_height in properties.findall(qn("w:trHeight")):
        properties.remove(existing_height)
    height = OxmlElement("w:trHeight")
    height.set(qn("w:val"), str(height_twips))
    height.set(qn("w:hRule"), "atLeast")
    properties.append(height)


def _compact_one_page_layout(doc) -> None:
    for paragraph in list(doc.paragraphs):
        if _is_removable_blank_paragraph(paragraph):
            paragraph._element.getparent().remove(paragraph._element)


def _is_removable_blank_paragraph(paragraph) -> bool:
    if paragraph.text.strip():
        return False
    return not paragraph._p.xpath(".//w:drawing | .//w:pict | .//w:br | .//w:sectPr")


def _compact_layout(doc) -> None:
    for section in doc.sections:
        section.top_margin = Inches(0.3)

    for paragraph in doc.paragraphs:
        paragraph.paragraph_format.space_before = 0
        paragraph.paragraph_format.space_after = 0
        paragraph.paragraph_format.line_spacing = 0.86

    for table in doc.tables:
        for row_index, row in enumerate(table.rows):
            properties = row._tr.get_or_add_trPr()
            for existing_height in properties.findall(qn("w:trHeight")):
                properties.remove(existing_height)
            height = OxmlElement("w:trHeight")
            height.set(qn("w:val"), "420" if row_index == 0 else "360")
            height.set(qn("w:hRule"), "atLeast")
            properties.append(height)
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.space_before = 0
                    paragraph.paragraph_format.space_after = 0
                    paragraph.paragraph_format.line_spacing = 0.86


def _ensure_buyer_signature_area(doc, draft: OrderDraft):
    paragraph = next((paragraph for paragraph in doc.paragraphs if paragraph.text.startswith("签名:")), None)
    if paragraph is None:
        supplier_signature_match = next(
            (
                (index, paragraph)
                for index, paragraph in enumerate(doc.paragraphs)
                if paragraph.text.startswith("供方：") and "签名(盖章)" in paragraph.text
            ),
            None,
        )
        if supplier_signature_match is not None:
            supplier_index, supplier_signature = supplier_signature_match
            buyer_signature = next(
                (candidate for candidate in reversed(doc.paragraphs[:supplier_index]) if not candidate.text.strip()),
                None,
            )
            if buyer_signature is None:
                new_paragraph = OxmlElement("w:p")
                supplier_signature._p.addprevious(new_paragraph)
                buyer_signature = Paragraph(new_paragraph, supplier_signature._parent)
            _set_paragraph_text(buyer_signature, f"需方：{draft.header.buyer_name} 签名(盖章)")
            return buyer_signature
    if paragraph is None:
        supplier_index = next(
            index
            for index, paragraph in enumerate(doc.paragraphs)
            if paragraph.text.startswith("供方：") and "签名(盖章)" in paragraph.text
        )
        paragraph = next(paragraph for paragraph in reversed(doc.paragraphs[:supplier_index]) if not paragraph.text.strip())
    signature_date = draft.header.buyer_signature_date or draft.header.order_date
    if paragraph.text.startswith("签名:"):
        _set_paragraph_text(paragraph, f"签名:        {draft.header.buyer_contact}                                   签名")
        date_paragraph = next((p for p in doc.paragraphs if p.text.startswith("日期:")), None)
        if date_paragraph is not None:
            _set_paragraph_text(
                date_paragraph,
                f"日期:        {signature_date}                                                   日期:{draft.header.supplier_signature_date}",
            )
    else:
        _set_paragraph_text(paragraph, f"日期：{signature_date}")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    return paragraph


def _insert_buyer_stamp(paragraph, stamp_path: str | Path) -> None:
    stamp = Path(stamp_path)
    if not stamp.exists():
        return
    picture = paragraph.add_run().add_picture(str(stamp), width=Inches(1.15))
    _anchor_stamp(picture)


def _anchor_stamp(picture) -> None:
    anchor = picture._inline
    anchor.tag = qn("wp:anchor")
    for name, value in {
        "distT": "0",
        "distB": "0",
        "distL": "0",
        "distR": "0",
        "simplePos": "0",
        "relativeHeight": "251658240",
        "behindDoc": "0",
        "locked": "0",
        "layoutInCell": "1",
        "allowOverlap": "1",
    }.items():
        anchor.set(name, value)

    simple_pos = OxmlElement("wp:simplePos")
    simple_pos.set("x", "0")
    simple_pos.set("y", "0")

    position_h = OxmlElement("wp:positionH")
    position_h.set("relativeFrom", "column")
    offset_h = OxmlElement("wp:posOffset")
    offset_h.text = "1020000"
    position_h.append(offset_h)

    position_v = OxmlElement("wp:positionV")
    position_v.set("relativeFrom", "paragraph")
    offset_v = OxmlElement("wp:posOffset")
    offset_v.text = "-500000"
    position_v.append(offset_v)

    anchor.insert(0, simple_pos)
    anchor.insert(1, position_h)
    anchor.insert(2, position_v)
    anchor.insert(4, OxmlElement("wp:wrapNone"))


def _cjk_font_name() -> str:
    return os.environ.get("DOCUMENT_CJK_FONT", "PingFang SC")


def _apply_cjk_font(doc) -> None:
    font_name = _cjk_font_name()
    for paragraph in _document_paragraphs(doc):
        for run in paragraph.runs:
            run.font.name = font_name
            fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
            for name in ("ascii", "hAnsi", "eastAsia", "cs"):
                fonts.set(qn(f"w:{name}"), font_name)


def _apply_regular_weight(doc) -> None:
    for paragraph in _document_paragraphs(doc):
        for run in paragraph.runs:
            run.bold = False


def _document_paragraphs(doc):
    yield from doc.paragraphs
    yield from _table_paragraphs(doc.tables)


def _table_paragraphs(tables):
    for table in tables:
        for row in table.rows:
            for cell in row.cells:
                yield from cell.paragraphs
                yield from _table_paragraphs(cell.tables)


def _set_paragraph_text(paragraph, text: str) -> None:
    if len(paragraph.runs) >= 3 and str(text).endswith("元整"):
        amount_text = str(text)
        paragraph.runs[0].text = amount_text[:-2]
        paragraph.runs[1].text = "元"
        paragraph.runs[2].text = "整"
        for run in paragraph.runs[3:]:
            run.text = ""
        return
    if paragraph.runs:
        paragraph.runs[0].text = str(text)
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(str(text))


def _set_cell_text(cell, text: str) -> None:
    paragraphs = cell.paragraphs
    target_index = next((index for index, paragraph in enumerate(paragraphs) if paragraph.text.strip()), 0)
    _set_paragraph_text(paragraphs[target_index], str(text))
    for index, paragraph in enumerate(paragraphs):
        if index != target_index:
            _set_paragraph_text(paragraph, "")
