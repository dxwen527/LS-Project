from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any


BUYER_INFO = {
    "company_name": "深圳市隆深显示科技有限公司",
    "contact_name": "戴晓文",
    "phone": "18928414874",
    "address": "深圳市宝安区沙井街道共和社区新和大道丽城工业园E栋南面楼房1栋501",
}

MONEY_QUANTUM = Decimal("0.01")


@dataclass
class PurchaseOrderLine:
    product_name: str
    description: str
    unit: str
    quantity: str
    unit_price: str
    delivery_date: str
    amount: str = "0.00"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PurchaseOrderLine":
        return cls(
            product_name=_text(data.get("product_name")),
            description=_text(data.get("description")),
            unit=_text(data.get("unit")),
            quantity=_text(data.get("quantity")),
            unit_price=_text(data.get("unit_price")),
            delivery_date=_iso_date(data.get("delivery_date")),
            amount="0.00",
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PurchaseOrderDraft:
    order_number: str
    supplier_id: int
    buyer_signature: str
    buyer_signature_date: str
    supplier_signature_date: str
    remark: str
    attention: str
    line_items: list[PurchaseOrderLine]
    total_amount: str = "0.00"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PurchaseOrderDraft":
        return cls(
            order_number=_text(data.get("order_number")),
            supplier_id=_positive_int(data.get("supplier_id"), "供应商"),
            buyer_signature=_text(data.get("buyer_signature")),
            buyer_signature_date=_iso_date(data.get("buyer_signature_date")),
            supplier_signature_date=_iso_date(data.get("supplier_signature_date")),
            remark=_text(data.get("remark")),
            attention=_text(data.get("attention")),
            line_items=[PurchaseOrderLine.from_dict(item) for item in data.get("line_items", [])],
            total_amount="0.00",
        )

    def validate_and_recalculate(self) -> None:
        if not self.order_number:
            raise ValueError("请填写采购订单编号")
        if self.supplier_id <= 0:
            raise ValueError("请选择供应商")
        if not self.buyer_signature:
            raise ValueError("请填写采购方签名")
        if not self.buyer_signature_date:
            raise ValueError("请填写采购方签章日期")
        if not self.supplier_signature_date:
            raise ValueError("请填写供货方签章日期")
        if not self.line_items:
            raise ValueError("至少填写一条采购明细")
        if len(self.line_items) > 3:
            raise ValueError("最多只能填写3条采购明细")

        total = Decimal("0")
        for index, item in enumerate(self.line_items, start=1):
            for value, label in (
                (item.product_name, "产品名称"),
                (item.description, "描述"),
                (item.unit, "单位"),
                (item.delivery_date, "交货日期"),
            ):
                if not value:
                    raise ValueError(f"第{index}行请填写{label}")
            quantity = _positive_decimal(item.quantity, "数量")
            unit_price = _positive_decimal(item.unit_price, "单价")
            amount = (quantity * unit_price).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
            item.amount = _format_money(amount)
            total += amount
        self.total_amount = _format_money(total)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["line_items"] = [item.to_dict() for item in self.line_items]
        return data


@dataclass
class PurchaseOrderRecord:
    order_number: str
    supplier_id: int
    total_amount: str
    draft: PurchaseOrderDraft
    word_filename: str
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self, supplier_name: str = "") -> dict[str, Any]:
        data = asdict(self)
        data.pop("draft", None)
        data["supplier_name"] = supplier_name
        data["generated_files"] = {"docx": f"/downloads/{self.word_filename}"}
        return data


def _text(value: Any) -> str:
    return str(value or "").strip()


def _positive_int(value: Any, label: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"请选择{label}") from None
    if number <= 0:
        raise ValueError(f"请选择{label}")
    return number


def _iso_date(value: Any) -> str:
    text = _text(value)
    if not text:
        return ""
    try:
        date.fromisoformat(text)
    except ValueError:
        raise ValueError("日期格式必须为 YYYY-MM-DD") from None
    return text


def _positive_decimal(value: str, label: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label}必须是数字") from None
    if number <= 0:
        raise ValueError(f"{label}必须大于0")
    return number


def _format_money(value: Decimal) -> str:
    return format(value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP), ".2f")
