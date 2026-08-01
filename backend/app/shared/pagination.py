from __future__ import annotations

from typing import Any


def normalized_page(page: int = 1, page_size: int = 50, max_page_size: int = 100) -> tuple[int, int, int]:
    safe_page = max(1, int(page or 1))
    safe_page_size = min(max_page_size, max(1, int(page_size or 50)))
    return safe_page, safe_page_size, (safe_page - 1) * safe_page_size


def paginated_payload(items: list[Any], total: int, page: int, page_size: int) -> dict[str, Any]:
    return {"items": items, "total": int(total), "page": int(page), "page_size": int(page_size)}
