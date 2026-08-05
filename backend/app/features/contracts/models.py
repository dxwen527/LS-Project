from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


BUYER_INFO = {
    "name": "深圳市隆深显示科技有限公司",
    "contact": "戴晓文",
    "tel": "18928414874",
    "address": "深圳市宝安区沙井街道共和社区新和大道丽城工业园E栋南面楼房1栋501",
}

SUPPLIER_INFO = {
    "name": "深圳市鑫品德电子科技有限公司",
    "contact": "刘亿良",
    "tel": "13590252271",
    "address": "深圳市宝安区沙井街道共和社区新和大道丽城科技工业园N栋九楼",
}

LOCKED_HEADER_FIELDS = {
    "buyer_name",
    "buyer_contact",
    "buyer_tel",
    "buyer_address",
    "supplier_name",
    "supplier_contact",
    "supplier_tel",
    "supplier_address",
}


@dataclass
class OrderHeader:
    contract_title: str = "委外加工订单"
    order_number: str = ""
    order_date: str = ""
    customer_name: str = ""
    product_size: str = ""
    product_model: str = ""
    order_type: str = ""
    order_quantity: str = ""
    delivery_date: str = ""
    buyer_signature_date: str = ""
    supplier_signature_date: str = ""
    buyer_name: str = BUYER_INFO["name"]
    buyer_contact: str = BUYER_INFO["contact"]
    buyer_tel: str = BUYER_INFO["tel"]
    buyer_address: str = BUYER_INFO["address"]
    supplier_name: str = SUPPLIER_INFO["name"]
    supplier_contact: str = SUPPLIER_INFO["contact"]
    supplier_tel: str = SUPPLIER_INFO["tel"]
    supplier_address: str = SUPPLIER_INFO["address"]
    payment_terms: str = "交货后15天付款"
    delivery_address: str = "待通知"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OrderHeader":
        defaults = cls()
        values = {
            key: getattr(defaults, key) if key in LOCKED_HEADER_FIELDS else data.get(key, getattr(defaults, key))
            for key in defaults.__dict__
        }
        if not values["buyer_signature_date"]:
            values["buyer_signature_date"] = values["order_date"]
        return cls(
            **values
        )


@dataclass
class LineItem:
    index: str = ""
    product_name: str = ""
    description: str = ""
    unit: str = ""
    quantity: str = ""
    unit_price: str = ""
    amount: str = ""
    delivery_date: str = ""
    remark: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LineItem":
        return cls(**{key: data.get(key, "") for key in cls().__dict__})


@dataclass
class GeneratedFiles:
    docx: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "GeneratedFiles":
        data = data or {}
        return cls(docx=data.get("docx"))


@dataclass
class OrderDraft:
    header: OrderHeader = field(default_factory=OrderHeader)
    line_items: list[LineItem] = field(default_factory=list)
    remark: str = ""
    package_remark: str = ""
    total_amount: str = ""
    output_filename: str = ""
    explanation_lines: list[str] = field(default_factory=list)
    source_pdf: str = ""
    generated_files: GeneratedFiles = field(default_factory=GeneratedFiles)
    field_confidence: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OrderDraft":
        return cls(
            header=OrderHeader.from_dict(data.get("header", {})),
            line_items=[LineItem.from_dict(item) for item in data.get("line_items", [])],
            remark=data.get("remark", ""),
            package_remark=data.get("package_remark", ""),
            total_amount=data.get("total_amount", ""),
            output_filename=data.get("output_filename", ""),
            explanation_lines=data.get("explanation_lines", []),
            source_pdf=data.get("source_pdf", ""),
            generated_files=GeneratedFiles.from_dict(data.get("generated_files")),
            field_confidence=data.get("field_confidence", {}),
            warnings=data.get("warnings", []),
        )


@dataclass
class OrderRecord:
    order_number: str
    total_amount: str
    source_pdf: str
    header: OrderHeader
    generated_files: GeneratedFiles
    draft: OrderDraft | None = None
    id: int | None = None
    created_at: str = ""
    bom_id: int | None = None

    def to_dict(self, include_customer: bool = True, include_amount: bool = True) -> dict[str, Any]:
        data = asdict(self)
        data.pop("draft", None)
        data["editable"] = self.draft is not None
        data["customer_name"] = self.header.customer_name if include_customer else ""
        data["product_size"] = self.header.product_size
        data["product_model"] = self.header.product_model
        data["order_type"] = self.header.order_type
        data["order_quantity"] = self.header.order_quantity
        data["delivery_date"] = self.header.delivery_date
        if not include_amount:
            data["total_amount"] = ""
        return data


@dataclass
class OrderAttachment:
    order_id: int
    kind: str
    filename: str
    stored_filename: str
    id: int | None = None
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("stored_filename", None)
        return data
