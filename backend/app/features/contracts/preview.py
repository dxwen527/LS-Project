from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path


def preview_pdf_for_docx(docx_path: str | Path) -> Path | None:
    """Return a current PDF preview stored beside a generated Word document."""
    docx = Path(docx_path)
    pdf = docx.with_suffix(".pdf")
    if pdf.exists() and pdf.stat().st_mtime >= docx.stat().st_mtime:
        return pdf

    with tempfile.TemporaryDirectory(prefix="libreoffice-profile-") as profile:
        result = subprocess.run(
            [
                "soffice",
                f"-env:UserInstallation=file://{Path(profile).resolve()}",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(docx.parent),
                str(docx),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    if result.returncode != 0:
        raise ValueError("Word 预览生成失败，请稍后重试。")
    return pdf if pdf.exists() else None
