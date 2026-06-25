from __future__ import annotations

import mimetypes
import re
from pathlib import Path
from urllib.parse import unquote


def safe_filename(filename: str) -> str:
    filename = Path(unquote(filename)).name.strip() or "file"
    return re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", filename)


def resolve_frontend_asset(path: str, dist_dir: Path) -> tuple[Path, str] | None:
    if path.startswith("/api/") or path.startswith("/downloads/"):
        return None
    if not dist_dir.exists():
        return None

    request_path = path.split("?", 1)[0].split("#", 1)[0]
    relative = request_path.lstrip("/")
    candidate = dist_dir / relative if relative else dist_dir / "index.html"
    dist_root = dist_dir.resolve()

    if relative and _is_within(candidate.resolve(), dist_root) and candidate.is_file():
        return candidate, _content_type(candidate)

    index = dist_dir / "index.html"
    if index.is_file():
        return index, "text/html; charset=utf-8"
    return None


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _content_type(path: Path) -> str:
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
        return f"{content_type}; charset=utf-8"
    return content_type
