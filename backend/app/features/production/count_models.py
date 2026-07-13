from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any


COUNT_MODES = ("明盘", "盲盘")
COUNT_STATUSES = ("草稿", "盘点中", "待审核", "已退回", "已完成", "已作废")
EDITABLE_COUNT_STATUSES = ("盘点中", "已退回")
STOCK_STATUSES = ("all", "positive", "zero")


def _positive_int(value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def normalize_non_negative_decimal(value: Any, label: str) -> str:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label}必须是数字") from None
    if number < 0:
        raise ValueError(f"{label}不能为负数")
    return format(number.normalize(), "f")


@dataclass
class InventoryCountDraft:
    title: str
    mode: str
    assignee_user_id: int
    categories: list[str] = field(default_factory=list)
    supplier_ids: list[int] = field(default_factory=list)
    stock_status: str = "all"
    keyword: str = ""
    remark: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InventoryCountDraft":
        return cls(
            title=str(data.get("title", "")).strip(),
            mode=str(data.get("mode", "")).strip(),
            assignee_user_id=_positive_int(data.get("assignee_user_id")),
            categories=list(dict.fromkeys(str(item).strip() for item in data.get("categories", []) if str(item).strip())),
            supplier_ids=list(dict.fromkeys(_positive_int(item) for item in data.get("supplier_ids", []) if _positive_int(item))),
            stock_status=str(data.get("stock_status", "all") or "all").strip(),
            keyword=str(data.get("keyword", "")).strip(),
            remark=str(data.get("remark", "")).strip(),
        )

    def validate_required(self) -> None:
        if not self.title:
            raise ValueError("请填写盘点主题")
        if self.mode not in COUNT_MODES:
            raise ValueError("盘点模式不在允许范围内")
        if not self.assignee_user_id:
            raise ValueError("请选择盘点负责人")
        if self.stock_status not in STOCK_STATUSES:
            raise ValueError("库存状态筛选不在允许范围内")


@dataclass
class InventoryCountEntry:
    item_id: int
    actual_quantity: str = ""
    is_uncounted: bool = False
    uncounted_reason: str = ""
    count_note: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "InventoryCountEntry":
        return cls(
            item_id=_positive_int(data.get("item_id")),
            actual_quantity=str(data.get("actual_quantity", "")).strip(),
            is_uncounted=bool(data.get("is_uncounted", False)),
            uncounted_reason=str(data.get("uncounted_reason", "")).strip(),
            count_note=str(data.get("count_note", "")).strip(),
        )

    def validate_required(self) -> None:
        if not self.item_id:
            raise ValueError("盘点物料不存在")
        if self.is_uncounted:
            if not self.uncounted_reason:
                raise ValueError("请填写未盘原因")
            self.actual_quantity = ""
            return
        if self.actual_quantity == "":
            raise ValueError("请填写实盘数量")
        self.actual_quantity = normalize_non_negative_decimal(self.actual_quantity, "实盘数量")


@dataclass
class InventoryCountRecord:
    id: int
    count_no: str
    title: str
    mode: str
    status: str
    version: int
    categories: list[str]
    supplier_ids: list[int]
    stock_status: str
    keyword: str
    remark: str
    creator_user_id: int
    creator_name: str
    assignee_user_id: int
    assignee_name: str
    created_at: str
    started_at: str = ""
    submitted_at: str = ""
    reviewer_user_id: int | None = None
    reviewer_name: str = ""
    reviewed_at: str = ""
    review_note: str = ""
    voided_by_user_id: int | None = None
    voided_by_name: str = ""
    voided_at: str = ""
    void_reason: str = ""
    items: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
