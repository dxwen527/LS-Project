from __future__ import annotations

from pathlib import Path


def ocr_pdf_text(path: str | Path) -> str:
    """Return OCR text for an image-only PDF if optional OCR dependencies exist."""
    try:
        import pypdfium2 as pdfium
        from rapidocr_onnxruntime import RapidOCR
    except Exception:
        return ""

    pdf = pdfium.PdfDocument(str(path))
    ocr = RapidOCR()
    lines: list[str] = []
    try:
        for page in pdf:
            try:
                bitmap = page.render(scale=3).to_pil()
                image = bitmap.convert("RGB")
                result, _ = ocr(image)
                if result:
                    lines.extend(str(item[1]).strip() for item in result if len(item) > 1 and str(item[1]).strip())
            finally:
                page.close()
    finally:
        pdf.close()
    return "\n".join(lines)
