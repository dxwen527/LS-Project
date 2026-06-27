from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Supplier:
    company_name: str
    contact_name: str
    phone: str
    address: str
    tax_number: str = ""
    account_number: str = ""
    bank_branch: str = ""
    id: int | None = None
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Supplier":
        return cls(
            id=data.get("id"),
            company_name=str(data.get("company_name", "")).strip(),
            contact_name=str(data.get("contact_name", "")).strip(),
            phone=str(data.get("phone", "")).strip(),
            address=str(data.get("address", "")).strip(),
            tax_number=str(data.get("tax_number", "")).strip(),
            account_number=str(data.get("account_number", "")).strip(),
            bank_branch=str(data.get("bank_branch", "")).strip(),
            created_at=data.get("created_at", ""),
        )

    def validate_required(self) -> None:
        if not all([self.company_name, self.contact_name, self.phone, self.address]):
            raise ValueError("请填写公司名、联系人、联系电话和地址")
