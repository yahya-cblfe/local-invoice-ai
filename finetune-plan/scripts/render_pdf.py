"""Optional PDF of the clean invoice text. Missing ReportLab is not an error."""

from __future__ import annotations

from pathlib import Path

_FONT_CANDIDATES = (
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
)
_FONT_NAME: str | None = None


def _font_name() -> str:
    """Use DejaVu when the system already has it, so Spanish accents survive."""
    global _FONT_NAME
    if _FONT_NAME is not None:
        return _FONT_NAME
    _FONT_NAME = "Helvetica"
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError:
        return _FONT_NAME
    for candidate in _FONT_CANDIDATES:
        if Path(candidate).is_file():
            pdfmetrics.registerFont(TTFont("DejaVu", candidate))
            _FONT_NAME = "DejaVu"
            break
    return _FONT_NAME


def write_invoice_pdf(path: Path, text: str) -> bool:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except ImportError:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    font = _font_name()
    pdf = canvas.Canvas(str(path), pagesize=A4)
    _width, height = A4
    y = height - 42
    pdf.setFont(font, 8)
    # Wrap instead of clipping. A 140-character slice dropped the tail of a
    # long description, so a later OCR of the PDF would not match the text.
    width = 100
    for line in text.splitlines():
        drawn = line if font != "Helvetica" else line.encode("latin-1", errors="replace").decode("latin-1")
        chunks = [drawn[i : i + width] for i in range(0, max(len(drawn), 1), width)]
        for chunk in chunks:
            if y < 36:
                pdf.showPage()
                pdf.setFont(font, 8)
                y = height - 42
            pdf.drawString(36, y, chunk)
            y -= 11
    pdf.save()
    return True
