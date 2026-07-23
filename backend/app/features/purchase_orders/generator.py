from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml.ns import qn

from .models import BUYER_INFO, PurchaseOrderDraft


def generate_purchase_order_docx(
    draft: PurchaseOrderDraft,
    supplier: dict[str, Any],
    template_path: str | Path,
    output_path: str | Path,
) -> Path:
    draft.validate_and_recalculate()
    template = Path(template_path)
    if not template.exists():
        raise ValueError("物料采购订单模板不存在")
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    doc = Document(str(template))
    _fill_paragraphs(doc, draft, supplier)
    _fill_table(doc, draft)
    _normalize_cjk_font(doc)
    doc.save(output)
    return output


def _fill_paragraphs(doc, draft: PurchaseOrderDraft, supplier: dict[str, Any]) -> None:
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text.startswith("采购方:"):
            _set_paragraph_text(paragraph, f"采购方:{BUYER_INFO['company_name']}")
        elif text.startswith("联系人:") and "戴晓文" in text:
            _set_paragraph_text(paragraph, f"联系人:{BUYER_INFO['contact_name']}")
        elif text.startswith("Tel:") and "17673654771" in text:
            _set_paragraph_text(paragraph, f"Tel:{BUYER_INFO['phone']}")
        elif text.startswith("地址:") and "丽城工业园" in text:
            _set_paragraph_text(paragraph, f"地址:{BUYER_INFO['address']}")
        elif text.startswith("订单編号:"):
            _set_paragraph_text(paragraph, f"订单編号:{draft.order_number}")
        elif text.startswith("供货方:"):
            _set_paragraph_text(paragraph, f"供货方:{supplier.get('company_name', '')}")
        elif text.startswith("联系人:"):
            _set_paragraph_text(paragraph, f"联系人:{supplier.get('contact_name', '')}")
        elif text.startswith("Tel:"):
            _set_paragraph_text(paragraph, f"Tel:{supplier.get('phone', '')}")
        elif text.startswith("地址:"):
            _set_paragraph_text(paragraph, f"地址:{supplier.get('address', '')}")
        elif text.startswith("签名:") and "戴晓文" in text:
            _set_paragraph_text(paragraph, f"签名:        {draft.buyer_signature}                                  签名: ")
        elif text.startswith("日期:"):
            _set_paragraph_text(
                paragraph,
                f"日期:        {_render_date(draft.buyer_signature_date)}                                                     日期: {_render_date(draft.supplier_signature_date)}",
            )


def _fill_table(doc, draft: PurchaseOrderDraft) -> None:
    table = doc.tables[0]
    for index in range(1, 4):
        row = table.rows[index]
        item = draft.line_items[index - 1] if index <= len(draft.line_items) else None
        values = (
            str(index) if item else "",
            item.product_name if item else "",
            item.description if item else "",
            item.unit if item else "",
            item.quantity if item else "",
            item.unit_price if item else "",
            item.amount if item else "",
            _render_date(item.delivery_date) if item else "",
        )
        for cell, value in zip(row.cells, values):
            _set_cell_text(cell, value)
    _set_cell_text(table.cell(4, 0), f"备注：{draft.remark}")
    _set_cell_text(table.cell(4, 4), "合计")
    _set_cell_text(table.cell(4, 6), draft.total_amount)
    _set_cell_text(table.cell(5, 0), f"注意:{draft.attention}")


def _set_paragraph_text(paragraph, text: str) -> None:
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def _set_cell_text(cell, text: str) -> None:
    paragraph = cell.paragraphs[0]
    _set_paragraph_text(paragraph, text)
    for extra in cell.paragraphs[1:]:
        _set_paragraph_text(extra, "")


def _render_date(value: str) -> str:
    parsed = date.fromisoformat(value)
    return f"{parsed.year}/{parsed.month}/{parsed.day}"


def _normalize_cjk_font(doc) -> None:
    for paragraph in doc.paragraphs:
        for run in paragraph.runs:
            _set_run_font(run)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        _set_run_font(run)


def _set_run_font(run) -> None:
    run.font.name = "PingFang SC"
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = rpr._add_rFonts()
    rfonts.set(qn("w:eastAsia"), "PingFang SC")
    rfonts.set(qn("w:ascii"), "PingFang SC")
    rfonts.set(qn("w:hAnsi"), "PingFang SC")
