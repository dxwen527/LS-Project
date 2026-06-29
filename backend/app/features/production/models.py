from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


INVENTORY_NAMES = (
    "总成（ZC）",
    "模组（LCM）",
    "玻璃（LCD）",
    "上偏光片（上POL）",
    "下偏光片（下POL）",
    "IC",
    "排线（FPC）",
    "背光（BL）",
    "OCA",
    "盖板",
    "辅料",
)

INVENTORY_UNITS = ("PCS", "瓶", "卷", "套")


@dataclass
class InventoryItem:
    name: str
    code: str
    specification: str
    supplier_id: int
    supplier_name: str
    unit: str
    quantity: str
    remark: str = ""
    id: int | None = None
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any], supplier_name: str = "") -> "InventoryItem":
        return cls(
            id=data.get("id"),
            name=str(data.get("name", "")).strip(),
            code=str(data.get("code", "")).strip(),
            specification=str(data.get("specification", "")).strip(),
            supplier_id=_int_value(data.get("supplier_id")),
            supplier_name=supplier_name,
            unit=str(data.get("unit", "PCS") or "PCS").strip(),
            quantity=str(data.get("quantity", "0") or "0").strip(),
            remark=str(data.get("remark", "")).strip(),
            created_at=data.get("created_at", ""),
        )

    def validate_required(self) -> None:
        if not all([self.name, self.code, self.supplier_id, self.unit]):
            raise ValueError("请填写存货名称、存货编码、供应商和单位")
        if self.name not in INVENTORY_NAMES:
            raise ValueError("存货名称不在允许范围内")
        if self.unit not in INVENTORY_UNITS:
            raise ValueError("单位不在允许范围内")
        self.quantity = _normalize_quantity(self.quantity)


def _int_value(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _normalize_quantity(value: str) -> str:
    try:
        quantity = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("存货数量必须是数字") from None
    if quantity < 0:
        raise ValueError("存货数量不能为负数")
    return format(quantity.normalize(), "f")
