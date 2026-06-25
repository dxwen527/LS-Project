from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from .models import OrderDraft, OrderHeader, LineItem
from .ocr import ocr_pdf_text


LINE_ITEM_RE = re.compile(
    r"^(?P<index>\d+)\s+(?P<middle>.+?)\s+(?P<unit>\S+)\s+"
    r"(?P<qty>\d+(?:\.\d+)?)\s+(?P<price>\d+(?:\.\d+)?)\s+"
    r"(?P<amount>\d+(?:\.\d+)?)\s+(?P<date>\d{4}/\d{1,2}/\d{1,2})$"
)


def parse_order_pdf(path: str | Path) -> OrderDraft:
    pdf_path = Path(path)
    text = _extract_pdf_text(pdf_path)
    warnings: list[str] = []
    if not text.strip():
        text = ocr_pdf_text(pdf_path)
        if text.strip():
            warnings.append("图片型PDF已通过OCR识别，请重点核对型号中的0/O、1/I和金额数量。")
        else:
            return OrderDraft(
                source_pdf=pdf_path.name,
                field_confidence={"order_number": "low", "order_date": "low", "line_items": "low", "total_amount": "low"},
                warnings=["图片型PDF没有可抽取文字层，且当前环境OCR不可用，请在预览页手动新增订单明细。"],
            )
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    order_number = _first_match(r"订单[編编]号[:：]\s*([A-Za-z0-9_-]+)", text)
    order_date = _last_match(r"日期[:：]\s*(\d{4}/\d{1,2}/\d{1,2})", text)
    total_amount = _first_match(r"合计\s+(\d+(?:\.\d+)?)", text)
    remark = _first_match(r"备注[：:]\s*(.*?)\s+合计", text)
    package_remark = _first_match(r"备注:\s*(.*?)\s*说明:", text, flags=re.S)

    draft = OrderDraft(
        header=OrderHeader(order_number=order_number, order_date=order_date, buyer_signature_date=order_date),
        line_items=_parse_line_items(lines) or _parse_ocr_line_items(lines),
        remark=_clean_text(remark),
        package_remark=_clean_text(package_remark),
        total_amount=total_amount,
        explanation_lines=_parse_explanation_lines(lines),
        source_pdf=pdf_path.name,
        warnings=warnings,
    )
    draft.field_confidence = {
        "order_number": "high" if order_number else "low",
        "order_date": "high" if order_date else "low",
        "line_items": "high" if draft.line_items else "low",
        "total_amount": "high" if total_amount else "low",
        "remark": "high" if remark else "low",
        "package_remark": "high" if package_remark else "low",
    }
    return draft


def _extract_pdf_text(path: Path) -> str:
    chunks: list[str] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            chunks.append(page.extract_text(x_tolerance=1, y_tolerance=3) or "")
    return "\n".join(chunks)


def _parse_line_items(lines: list[str]) -> list[LineItem]:
    items: list[LineItem] = []
    pending_description = ""
    in_table = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if "产品名称" in line and "交货日期" in line:
            in_table = True
            i += 1
            continue
        if not in_table:
            i += 1
            continue
        if line.startswith("备注"):
            break

        match = LINE_ITEM_RE.match(line)
        if match:
            continuation: list[str] = []
            j = i + 1
            while j < len(lines):
                next_line = lines[j]
                if next_line.startswith("备注") or LINE_ITEM_RE.match(next_line):
                    break
                continuation.append(next_line)
                j += 1

            product_name, inline_description = _split_product_and_description(match.group("middle"))
            description = _join_text_parts([pending_description, inline_description, *continuation])
            items.append(
                LineItem(
                    index=match.group("index"),
                    product_name=product_name,
                    description=description,
                    unit=match.group("unit"),
                    quantity=match.group("qty"),
                    unit_price=match.group("price"),
                    amount=match.group("amount"),
                    delivery_date=match.group("date"),
                )
            )
            pending_description = ""
            i = j
            continue

        if re.match(r"^[A-Za-z0-9]", line):
            pending_description += line
        i += 1

    return items


def _parse_ocr_line_items(lines: list[str]) -> list[LineItem]:
    try:
        header_end = max(
            lines.index("产品名称"),
            lines.index("规格型号"),
            lines.index("单位"),
            lines.index("数量"),
            lines.index("金额"),
            lines.index("交货日期"),
        )
    except ValueError:
        return []

    start = header_end + 1
    if start < len(lines) and "含税" in lines[start]:
        start += 1

    cells: list[str] = []
    for line in lines[start:]:
        if line.startswith("合计") or line.startswith("备注"):
            break
        cells.append(line)

    if len(cells) < 6:
        return []
    if cells[0].isdigit() and len(cells) >= 7:
        index, product_name, description, unit, quantity, unit_price, amount, delivery_date = cells[:8]
    else:
        index = "1"
        product_name, description, unit, quantity, unit_price, amount, delivery_date = cells[:7]

    if not re.match(r"\d{4}/\d{1,2}/\d{1,2}", delivery_date):
        return []
    return [
        LineItem(
            index=index,
            product_name=product_name,
            description=description,
            unit=unit,
            quantity=quantity,
            unit_price=unit_price,
            amount=amount,
            delivery_date=delivery_date,
        )
    ]


def _split_product_and_description(value: str) -> tuple[str, str]:
    parts = value.strip().split(maxsplit=1)
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[1]


def _parse_explanation_lines(lines: list[str]) -> list[str]:
    explanations: list[str] = []
    current = ""
    in_section = False
    for line in lines:
        if line.startswith("说明"):
            in_section = True
            continue
        if not in_section:
            continue
        if line.startswith("采购方签章"):
            break
        if re.match(r"^\d+，", line):
            if current:
                explanations.append(current)
            current = line
        elif current:
            current = _join_text_parts([current, line])
    if current:
        explanations.append(current)
    return explanations


def _first_match(pattern: str, text: str, flags: int = 0) -> str:
    match = re.search(pattern, text, flags)
    return match.group(1).strip() if match else ""


def _last_match(pattern: str, text: str) -> str:
    matches = re.findall(pattern, text)
    return matches[-1].strip() if matches else ""


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _join_text_parts(parts: list[str]) -> str:
    result = ""
    for raw_part in parts:
        part = _clean_text(raw_part)
        if not part:
            continue
        if not result:
            result = part
        elif _needs_space(result, part):
            result += " " + part
        else:
            result += part
    return result


def _needs_space(left: str, right: str) -> bool:
    if not left or not right:
        return False
    return bool(re.match(r"[A-Za-z0-9]", right[0]))
