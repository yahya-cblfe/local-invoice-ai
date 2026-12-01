"""Turn a file (PDF / image / text) into plain text, fully offline.

- PDF with a text layer: `pdftotext -layout` (poppler), falling back to pypdf.
- Scanned PDF: `pdftoppm -r 300` then tesseract.
- Images (png, jpg, jpeg, tif, tiff, webp, bmp): Pillow pre-processing + tesseract.
- .txt / .md: read as UTF-8 (latin-1 fallback).
- .xml / .xsig: Facturae / UBL / CII e-invoice (see facturae.py), one page per invoice.
- PDF with an embedded e-invoice XML (Factur-X / ZUGFeRD: CII; also UBL or Facturae attachments): the XML is read
  field by field, and the visible PDF must show the same total (else → review: the two could disagree).
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}
TEXT_EXT = {".txt", ".text", ".md"}
PDF_EXT = {".pdf"}
EMAIL_EXT = {".eml"}
XML_EXT = {".xml", ".xsig"}  # Facturae e-invoices (signed files are .xsig)
SUPPORTED = IMAGE_EXT | TEXT_EXT | PDF_EXT | EMAIL_EXT | XML_EXT
MIN_TEXT_CHARS = 40


class IngestError(RuntimeError):
    pass


@dataclass
class Ingested:
    text: str
    fuente: str  # pdf_texto | pdf_ocr | imagen_ocr | texto
    ocr: bool
    paginas: int
    sha256: str
    avisos: list[str]
    paginas_texto: list[str] | None = None  # per-page text (PDF), used to split scanned batches
    qr: list[str] | None = None  # decoded QR payloads (VeriFactu / TicketBAI), see qr.py
    estructurado: list[dict] | None = None  # e-invoice (Facturae / UBL / CII) values, one dict per page
    revisar: list[tuple] | None = None  # (reason, detail[, index of the invoice in estructurado]) → review
    texto_alt: str | None = None  # second OCR reading of an image (ocr2.py, optional engine), compared in Pipeline.process_dual


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _tess_env(tessdata: Path | None) -> tuple[dict, str, list[str]]:
    env = dict(os.environ)
    avisos = []
    lang = "spa"
    if tessdata and (Path(tessdata) / "spa.traineddata").is_file():
        env["TESSDATA_PREFIX"] = str(tessdata)
    else:
        try:
            langs = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=20).stdout
        except (OSError, subprocess.SubprocessError):
            langs = ""
        if "spa" not in langs.split():
            lang = "eng"
            avisos.append("OCR sin modelo 'spa': usando 'eng' (instala spa.traineddata en models/tessdata)")
    return env, lang, avisos


def _preprocess(src: Path, dst: Path, despeckle: bool = False) -> bool:
    """Grey, optional despeckle, upscale tiny images; phone photos are cropped and light-flattened.
    Returns True if the phone-photo clean-up was applied."""
    from PIL import Image, ImageFilter, ImageOps

    from .foto import limpiar_foto

    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        im = im.convert("L")
        im, foto = limpiar_foto(im)
        if despeckle:
            im = im.filter(ImageFilter.MedianFilter(3))
        if im.width < 1000:  # tiny photos / thumbnails
            f = 1000 / max(1, im.width)
            im = im.resize((int(im.width * f), int(im.height * f)), Image.LANCZOS)
        im.save(dst)
    return foto


def junk_ratio(text: str) -> float:
    """Share of whitespace-separated tokens with no letters or digits (OCR speckle)."""
    toks = text.split()
    if not toks:
        return 1.0
    return sum(1 for t in toks if not any(c.isalnum() for c in t) or (len(t) == 1 and t not in "aeyoAEYO0123456789")) / len(toks)


def _tess(img: Path, lang: str, env: dict) -> str:
    r = subprocess.run(["tesseract", str(img), "stdout", "-l", lang, "--psm", "6"],
                       capture_output=True, text=True, env=env, timeout=180)
    if r.returncode != 0:
        raise IngestError(f"tesseract falló: {r.stderr.strip()[:300]}")
    return r.stdout


def ocr_image(path: Path, tessdata: Path | None = None) -> tuple[str, list[str]]:
    if not shutil.which("tesseract"):
        raise IngestError("tesseract no está instalado: no se pueden leer imágenes ni PDF escaneados")
    env, lang, avisos = _tess_env(tessdata)
    with tempfile.TemporaryDirectory() as td:
        pre = Path(td) / "pre.png"
        try:
            if _preprocess(path, pre):
                avisos.append("foto de móvil: se recortó la página y se igualó la luz antes del OCR")
        except Exception as e:  # noqa: BLE001 - any Pillow failure → let tesseract try the original
            avisos.append(f"preprocesado de imagen fallido ({e.__class__.__name__}); se usa el original")
            pre = path
        text = _tess(pre, lang, env)
        if junk_ratio(text) > 0.2 and pre != path:  # speckled scan: retry despeckled, keep the cleaner one
            pre2 = Path(td) / "pre2.png"
            _preprocess(path, pre2, despeckle=True)
            text2 = _tess(pre2, lang, env)
            if junk_ratio(text2) < junk_ratio(text):
                text = text2
                avisos.append("imagen con ruido: se aplicó limpieza antes del OCR")
    return text, avisos


def pdf_text(path: Path) -> tuple[str, int]:
    pages = 0
    text = ""
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=120)
        if r.returncode == 0:
            text = r.stdout.decode("utf-8", "replace")
            pages = text.count("\f") + 1 if text else 0
    if not text.strip():
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            pages = len(reader.pages)
            text = "\n".join((p.extract_text() or "") for p in reader.pages)
        except Exception as e:  # noqa: BLE001
            raise IngestError(f"PDF ilegible: {e}") from e
    return text.replace("\f", "\n"), pages


XML_ADJUNTOS = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml", "order-x.xml")


def pdf_xml_adjunto(path: Path) -> tuple[str, bytes] | None:
    """The e-invoice XML embedded in a PDF (Factur-X / ZUGFeRD and similar), if any: (name, bytes)."""
    try:
        from pypdf import PdfReader

        att = PdfReader(str(path)).attachments
    except Exception:  # noqa: BLE001 - a PDF without a readable name tree is just a PDF
        return None
    try:
        names = sorted((n for n in att if n.lower().endswith(".xml")),
                       key=lambda n: (n.lower() not in XML_ADJUNTOS, n.lower()))
        for n in names:
            for data in att[n][:1]:  # LazyDict: the stream is decoded here (bad filters / bombs raise)
                if 0 < len(data) <= 5_000_000:
                    return n, data
    except Exception:  # noqa: BLE001 - an undecodable attachment: read the PDF as a PDF
        return None
    return None


def _fmt(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def total_visible(text: str, total: float) -> bool:
    """Is this amount printed in the text? Every usual way of writing it is tried (1.234,56 / 1,234.56 / 1 234,56 /
    1234,56 / 1234.56, and 1.234 / 1234 when there are no cents), bounded by non-digits, so columns separated by
    spaces never merge into one number."""
    t = text.replace("\u00a0", " ").replace("\u202f", " ")
    v = round(abs(total), 2)
    ent, cents = f"{v:.2f}".split(".")
    groups = f"{int(ent):,}".split(",")
    forms = set()
    for th in ("", ".", ",", " "):
        e = th.join(groups)
        for dec in (",", "."):
            if th != dec:
                forms.add(f"{e}{dec}{cents}")
        if cents == "00":
            forms.add(e)
    return any(re.search(rf"(?<![\d.,]){re.escape(f)}(?![\d]|[.,]\d)", t) for f in forms)


def pdf_pages_text(path: Path) -> list[str]:
    """Per-page text layer (pdftotext pages are separated by form feeds)."""
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=120)
        if r.returncode == 0:
            pages = r.stdout.decode("utf-8", "replace").split("\f")
            return pages[:-1] if pages and not pages[-1].strip() else pages
    try:
        from pypdf import PdfReader

        return [(p.extract_text() or "") for p in PdfReader(str(path)).pages]
    except Exception:  # noqa: BLE001
        return []


def pdf_ocr(path: Path, tessdata: Path | None = None, max_pages: int = 30) -> tuple[str, int, list[str], list[str]]:
    if not shutil.which("pdftoppm"):
        raise IngestError("pdftoppm (poppler) no está instalado: no se puede hacer OCR de PDF escaneados")
    avisos = []
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run(["pdftoppm", "-r", "300", "-gray", "-png", "-l", str(max_pages), str(path), f"{td}/p"],
                           capture_output=True, timeout=300)
        if r.returncode != 0:
            raise IngestError(f"pdftoppm falló: {r.stderr.decode()[:300]}")
        imgs = sorted(Path(td).glob("p*.png"))
        parts = []
        for im in imgs:
            t, av = ocr_image(im, tessdata)
            parts.append(t)
            avisos += av
    return "\n".join(parts), len(imgs), sorted(set(avisos)), parts


def _useful_chars(t: str) -> int:
    return sum(c.isalnum() for c in t)


def ingest_bytes(data: bytes, filename: str, tessdata: Path | None = None) -> Ingested:
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED:
        raise IngestError(f"formato no soportado: '{ext or filename}'. Soportados: {', '.join(sorted(SUPPORTED))}")
    digest = sha256_bytes(data)
    if ext in EMAIL_EXT:  # body only; attachments are handled by Service.process_any
        body, _ = email_parts(data)
        return Ingested(body, "correo", False, 1, digest, [])
    if ext in XML_EXT:  # structured e-invoice: exact values, no OCR
        from .facturae import FacturaeError, parse, render_text
        try:
            invs = parse(data)
        except FacturaeError as e:
            raise IngestError(str(e)) from e
        pages = [render_text(inv) for inv in invs]
        return Ingested("\f".join(pages), "facturae", False, len(pages), digest, [], pages if len(pages) > 1 else None,
                        None, invs)
    if ext in TEXT_EXT:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        return Ingested(text, "texto", False, 1, digest, [])
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / f"doc{ext}"
        p.write_bytes(data)
        if ext in PDF_EXT:
            from . import qr as QR
            codes = QR.decode_pdf(p, max_pages=2) if os.environ.get("FACTURALOCAL_QR", "1") != "0" else []
            text, pages = pdf_text(p)
            avisos_x: list[str] = []
            adj = pdf_xml_adjunto(p)
            if adj is not None:
                from .facturae import FacturaeError, parse, render_text
                try:
                    invs = parse(adj[1])
                except Exception as e:  # noqa: BLE001 - not an e-invoice (or unreadable): read the PDF as usual
                    avisos_x.append(f"XML adjunto '{adj[0]}' no leído: {e}")
                else:
                    pagesx = [render_text(inv) for inv in invs]
                    sin_texto = _useful_chars(text) < MIN_TEXT_CHARS
                    revisar = [("pdf_xml_distintos",
                                "el PDF no tiene texto: no se pudo comparar con el XML adjunto" if sin_texto else
                                f"el total del XML adjunto ({_fmt(inv['total'])}) no aparece en el PDF visible", k)
                               for k, inv in enumerate(invs)
                               if inv.get("total") is not None and (sin_texto or not total_visible(text, inv["total"]))]
                    return Ingested("\f".join(pagesx), "pdf_facturx", False, len(pagesx), digest,
                                    [f"factura electrónica leída del XML adjunto '{adj[0]}'"],
                                    pagesx if len(pagesx) > 1 else None, codes, invs, revisar or None)
            if _useful_chars(text) >= MIN_TEXT_CHARS:
                return Ingested(text, "pdf_texto", False, pages, digest, avisos_x, pdf_pages_text(p) if pages > 1 else None, codes)
            text, pages, avisos, parts = pdf_ocr(p, tessdata)
            return Ingested(text, "pdf_ocr", True, pages, digest, avisos, parts if pages > 1 else None, codes)
        from . import qr as QR
        codes = QR.decode_image(p) if os.environ.get("FACTURALOCAL_QR", "1") != "0" else []
        text, avisos = ocr_image(p, tessdata)
        from . import ocr2
        alt = ocr2.leer(p)  # None when the optional engine is not installed / disabled → tesseract only
        return Ingested(text, "imagen_ocr", True, 1, digest, avisos, None, codes, texto_alt=alt)


def email_parts(data: bytes) -> tuple[str, list[tuple[str, bytes]]]:
    """Saved e-mail (.eml) → (body text, [(attachment name, bytes)] of supported formats).
    Small inline images (logos, signatures) are ignored."""
    import email
    from email import policy

    msg = email.message_from_bytes(data, policy=policy.default)
    adjuntos = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        name = part.get_filename()
        if not name:
            continue
        ext = Path(name).suffix.lower()
        payload = part.get_payload(decode=True) or b""
        if ext not in SUPPORTED or ext in EMAIL_EXT or not payload:
            continue
        if ext in IMAGE_EXT and (part.get_content_disposition() == "inline" or len(payload) < 20_000):
            continue
        adjuntos.append((Path(name).name, payload))
    body = ""
    pref = msg.get_body(preferencelist=("plain", "html"))
    if pref is not None:
        body = pref.get_content()
        if pref.get_content_type() == "text/html":
            body = re.sub(r"<br\s*/?>|</p>|</tr>|</div>", "\n", body, flags=re.I)
            body = re.sub(r"<[^>]+>", " ", body)
            import html as _html
            body = _html.unescape(body)
    head = "\n".join(f"{k}: {msg[k]}" for k in ("From", "Subject", "Date") if msg[k])
    return (head + "\n\n" + body).strip(), adjuntos


def ingest_path(path: str | Path, tessdata: Path | None = None) -> Ingested:
    path = Path(path)
    if not path.is_file():
        raise IngestError(f"no existe el fichero: {path}")
    return ingest_bytes(path.read_bytes(), path.name, tessdata)
