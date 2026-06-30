from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


INVENTORY_NAMES = (
    "ZC",
    "LCM",
    "FOG",
    "COG",
    "POG",
    "LCD",
    "上POL",
    "下POL",
    "IC",
    "FPC",
    "BL",
    "OCA",
    "盖板",
    "硅胶",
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


@dataclass
class BomComponent:
    component_item_id: int
    quantity: str
    loss_rate: str = "0"
    remark: str = ""
    parent_item_id: int = 0
    section: str = ""
    id: int | None = None
    parent_item: dict[str, Any] | None = None
    component_item: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BomComponent":
        return cls(
            id=data.get("id"),
            component_item_id=_int_value(data.get("component_item_id")),
            quantity=str(data.get("quantity", "1") or "1").strip(),
            loss_rate=str(data.get("loss_rate", "0") or "0").strip(),
            remark=str(data.get("remark", "")).strip(),
            parent_item_id=_int_value(data.get("parent_item_id")),
            section=str(data.get("section", "") or "").strip(),
        )

    def validate_required(self) -> None:
        if not self.component_item_id:
            raise ValueError("请选择子件存货")
        self.quantity = _normalize_positive_decimal(self.quantity, "单位用量")
        self.loss_rate = _normalize_non_negative_decimal(self.loss_rate, "损耗率")


@dataclass
class BomRecord:
    parent_item_id: int
    product_model: str
    components: list[BomComponent]
    remark: str = ""
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""
    parent_item: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["sections"] = self.sections_payload()
        payload["component_count"] = len(self.direct_components())
        return payload

    def direct_components(self) -> list[BomComponent]:
        return [item for item in self.components if not item.parent_item_id or item.parent_item_id == self.parent_item_id]

    def sections_payload(self) -> list[dict[str, Any]]:
        sections: list[dict[str, Any]] = []
        by_key: dict[tuple[str, int], dict[str, Any]] = {}
        for component in self.components:
            section = component.section or (component.parent_item or {}).get("name") or ""
            parent_id = component.parent_item_id
            key = (section, parent_id)
            if key not in by_key:
                by_key[key] = {
                    "section": section,
                    "parent_item_id": parent_id,
                    "parent_item": component.parent_item,
                    "components": [],
                }
                sections.append(by_key[key])
            by_key[key]["components"].append(component.to_dict())
        return sections

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BomRecord":
        return cls(
            id=data.get("id"),
            parent_item_id=_int_value(data.get("parent_item_id")),
            product_model=str(data.get("product_model", "")).strip(),
            remark=str(data.get("remark", "")).strip(),
            components=[BomComponent.from_dict(item) for item in data.get("components", [])],
        )

    def validate_required(self) -> None:
        if not self.parent_item_id or not self.product_model:
            raise ValueError("请选择父项存货并填写产品型号")
        for component in self.components:
            if not component.parent_item_id:
                component.parent_item_id = self.parent_item_id
            component.validate_required()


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


def _normalize_positive_decimal(value: str, label: str) -> str:
    number = _decimal_value(value, label)
    if number <= 0:
        raise ValueError(f"{label}必须大于0")
    return format(number.normalize(), "f")


def _normalize_non_negative_decimal(value: str, label: str) -> str:
    number = _decimal_value(value, label)
    if number < 0:
        raise ValueError(f"{label}不能为负数")
    return format(number.normalize(), "f")


def _decimal_value(value: str, label: str) -> Decimal:
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label}必须是数字") from None
