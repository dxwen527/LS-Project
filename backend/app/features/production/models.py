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
INVENTORY_MOVEMENT_TYPES = ("入库", "出库", "调整")
FINISHED_GOODS_BUSINESS_TYPES = ("出货", "退货", "售后补货")
FINISHED_GOODS_STATUSES = ("草稿", "已确认", "已作废")
FINISHED_GOODS_PRODUCT_CATEGORIES = ("模组", "总成")
SAMPLE_DELIVERY_STATUSES = ("已完成", "跟进中")
SAMPLE_CATEGORIES = ("LCM", "ZC")
SAMPLE_MATERIAL_NAMES = ("LCD", "IC", "FPC", "BL", "OCA", "盖板")
SAMPLE_STATUSES = ("跟进中", "已出样", "已量产")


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
class InventoryMovement:
    movement_type: str
    item_id: int
    quantity: str
    business_date: str
    operator: str = ""
    remark: str = ""
    business_type: str = "普通收发"
    source_type: str = ""
    source_id: int | None = None
    id: int | None = None
    movement_no: str = ""
    item_name: str = ""
    item_code: str = ""
    item_specification: str = ""
    item_unit: str = ""
    change_quantity: str = ""
    before_quantity: str = ""
    after_quantity: str = ""
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InventoryMovement":
        return cls(
            id=data.get("id"),
            movement_no=str(data.get("movement_no", "")).strip(),
            movement_type=str(data.get("movement_type", "")).strip(),
            item_id=_int_value(data.get("item_id")),
            item_name=str(data.get("item_name", "")).strip(),
            item_code=str(data.get("item_code", "")).strip(),
            item_specification=str(data.get("item_specification", "")).strip(),
            item_unit=str(data.get("item_unit", "")).strip(),
            quantity=str(data.get("quantity", "")).strip(),
            change_quantity=str(data.get("change_quantity", "")).strip(),
            before_quantity=str(data.get("before_quantity", "")).strip(),
            after_quantity=str(data.get("after_quantity", "")).strip(),
            business_date=str(data.get("business_date", "")).strip(),
            operator=str(data.get("operator", "")).strip(),
            remark=str(data.get("remark", "")).strip(),
            business_type=str(data.get("business_type", "普通收发") or "普通收发").strip(),
            source_type=str(data.get("source_type", "")).strip(),
            source_id=_int_value(data.get("source_id")) or None,
            created_at=str(data.get("created_at", "")).strip(),
        )

    def validate_required(self) -> None:
        if not all([self.movement_type, self.item_id, self.quantity, self.business_date]):
            raise ValueError("请选择出入库类型、存货并填写数量和业务日期")
        if self.movement_type not in INVENTORY_MOVEMENT_TYPES:
            raise ValueError("出入库类型不在允许范围内")
        if self.movement_type == "调整":
            self.quantity = _normalize_quantity(self.quantity)
        else:
            self.quantity = _normalize_positive_decimal(self.quantity, "数量")

    def apply_to(self, current_quantity: str) -> tuple[str, str, str]:
        self.validate_required()
        before = _decimal_value(current_quantity, "当前库存")
        amount = _decimal_value(self.quantity, "数量")
        if self.movement_type == "入库":
            change = amount
            after = before + amount
        elif self.movement_type == "出库":
            change = -amount
            after = before - amount
            if after < 0:
                raise ValueError("库存不足，不能出库")
        else:
            after = amount
            change = after - before
        return (_format_decimal(change), _format_decimal(before), _format_decimal(after))


@dataclass
class FinishedGoodsRecordItem:
    product_name: str
    product_model: str
    product_category: str
    quantity: str
    unit: str = "PCS"
    remark: str = ""
    inventory_item_id: int | None = None
    id: int | None = None
    record_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FinishedGoodsRecordItem":
        return cls(
            id=data.get("id"),
            record_id=data.get("record_id"),
            inventory_item_id=_int_value(data.get("inventory_item_id")) or None,
            product_name=str(data.get("product_name", "")).strip(),
            product_model=str(data.get("product_model", "")).strip(),
            product_category=str(data.get("product_category", "")).strip(),
            quantity=str(data.get("quantity", "")).strip(),
            unit=str(data.get("unit", "PCS") or "PCS").strip(),
            remark=str(data.get("remark", "")).strip(),
        )

    def validate_required(self) -> None:
        if not all([self.product_name, self.product_model, self.product_category, self.quantity, self.unit]):
            raise ValueError("请填写产品名称、型号、类别、数量和单位")
        if self.product_category not in FINISHED_GOODS_PRODUCT_CATEGORIES:
            raise ValueError("产品类别不在允许范围内")
        self.quantity = _normalize_positive_decimal(self.quantity, "数量")


@dataclass
class FinishedGoodsAttachment:
    record_id: int
    filename: str
    stored_filename: str
    id: int | None = None
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FinishedGoodsRecord:
    business_type: str
    business_date: str
    document_no: str
    customer_name: str
    items: list[FinishedGoodsRecordItem]
    status: str = "草稿"
    contact_name: str = ""
    contact_phone: str = ""
    operator: str = ""
    remark: str = ""
    issue_reason: str = ""
    id: int | None = None
    record_no: str = ""
    total_quantity: str = "0"
    item_count: int = 0
    attachment_count: int = 0
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["total_quantity"] = self.total_quantity_value() if self.items else self.total_quantity
        payload["item_count"] = len(self.items) if self.items else self.item_count
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FinishedGoodsRecord":
        return cls(
            id=data.get("id"),
            record_no=str(data.get("record_no", "")).strip(),
            business_type=str(data.get("business_type", "")).strip(),
            status=str(data.get("status", "草稿") or "草稿").strip(),
            business_date=str(data.get("business_date", "")).strip(),
            document_no=str(data.get("document_no", "")).strip(),
            customer_name=str(data.get("customer_name", "")).strip(),
            contact_name=str(data.get("contact_name", "")).strip(),
            contact_phone=str(data.get("contact_phone", "")).strip(),
            operator=str(data.get("operator", "")).strip(),
            remark=str(data.get("remark", "")).strip(),
            issue_reason=str(data.get("issue_reason", "")).strip(),
            items=[FinishedGoodsRecordItem.from_dict(item) for item in data.get("items", [])],
            total_quantity=str(data.get("total_quantity", "0") or "0"),
            item_count=_int_value(data.get("item_count")),
            attachment_count=_int_value(data.get("attachment_count")),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
        )

    def validate_required(self) -> None:
        if not all([self.business_type, self.status, self.business_date, self.document_no, self.customer_name]):
            raise ValueError("请填写业务类型、状态、业务日期、单号和客户名称")
        if self.business_type not in FINISHED_GOODS_BUSINESS_TYPES:
            raise ValueError("业务类型不在允许范围内")
        if self.status not in FINISHED_GOODS_STATUSES:
            raise ValueError("状态不在允许范围内")
        if not self.items:
            raise ValueError("请至少填写一条成品明细")
        for item in self.items:
            item.validate_required()
        self.total_quantity = self.total_quantity_value()
        self.item_count = len(self.items)

    def total_quantity_value(self) -> str:
        total = Decimal("0")
        for item in self.items:
            if not item.quantity:
                continue
            try:
                total += Decimal(str(item.quantity))
            except (InvalidOperation, ValueError):
                continue
        return _format_decimal(total)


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


@dataclass
class SampleMaterial:
    material_name: str
    material_model: str
    supplier_part_number: str
    supplier_id: int | None
    supplier_name: str
    delivery_status: str
    id: int | None = None
    sample_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SampleMaterial":
        return cls(
            id=data.get("id"),
            sample_id=data.get("sample_id"),
            material_name=str(data.get("material_name", "")).strip(),
            material_model=str(data.get("material_model", "")).strip(),
            supplier_part_number=str(data.get("supplier_part_number", "")).strip(),
            supplier_id=_int_value(data.get("supplier_id")) or None,
            supplier_name="",
            delivery_status=str(data.get("delivery_status", "跟进中") or "跟进中").strip(),
        )

    def validate_required(self) -> None:
        if not self.material_name:
            raise ValueError("请填写物料名称")
        if self.material_name not in SAMPLE_MATERIAL_NAMES:
            raise ValueError("物料名称不在允许范围内")
        if self.delivery_status not in SAMPLE_DELIVERY_STATUSES:
            raise ValueError("物料交期状态不在允许范围内")


@dataclass
class SampleRecord:
    sequence: str
    start_date: str
    customer: str
    size: str
    model: str
    category: str
    quantity: str
    customer_required_date: str
    sample_status: str
    production_note: str
    materials: list[SampleMaterial]
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["completion_status"] = self.completion_status()
        return payload

    def completion_status(self) -> str:
        if any(material.delivery_status == "跟进中" for material in self.materials):
            return "未到齐"
        return "已到齐"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SampleRecord":
        return cls(
            id=data.get("id"),
            sequence=str(data.get("sequence", "")).strip(),
            start_date=str(data.get("start_date", "")).strip(),
            customer=str(data.get("customer", "")).strip(),
            size=str(data.get("size", "")).strip(),
            model=str(data.get("model", "")).strip(),
            category=str(data.get("category", "")).strip(),
            quantity=str(data.get("quantity", "")).strip(),
            customer_required_date=str(data.get("customer_required_date", "")).strip(),
            sample_status=str(data.get("sample_status", "跟进中") or "跟进中").strip(),
            production_note=str(data.get("production_note", "")).strip(),
            materials=[SampleMaterial.from_dict(item) for item in data.get("materials", [])],
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
        )

    def validate_required(self) -> None:
        if not all([self.start_date, self.customer, self.model, self.category, self.quantity]):
            raise ValueError("请填写开始日期、客户、型号、类别和数量")
        if self.category not in SAMPLE_CATEGORIES:
            raise ValueError("类别不在允许范围内")
        if self.sample_status not in SAMPLE_STATUSES:
            raise ValueError("样品状态不在允许范围内")
        self.quantity = _normalize_positive_decimal(self.quantity, "数量")
        if not self.materials:
            raise ValueError("请至少填写一条物料明细")
        for material in self.materials:
            material.validate_required()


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
    return _format_decimal(number)


def _decimal_value(value: str, label: str) -> Decimal:
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label}必须是数字") from None


def _format_decimal(value: Decimal) -> str:
    return format(value.normalize(), "f")
