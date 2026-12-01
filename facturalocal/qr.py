"""Fiscal QR codes printed on Spanish invoices: VeriFactu (AEAT, 2026+) and TicketBAI (Basque Country).

The QR encodes issuer NIF, invoice number, date and total. Reading it gives an independent check of the
four key fields. Decoding uses the system `zbarimg` (package zbar); without it this module is a no-op.
Nothing is sent anywhere: the URL is parsed locally, never opened.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import nif as N

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)


def available() -> bool:
    return shutil.which("zbarimg") is not None


def decode_image(path: Path) -> list[str]:
    if not available():
        return []
    try:
        r = subprocess.run(["zbarimg", "--quiet", "--raw", "-Sdisable", "-Sqrcode.enable", str(path)],
                           capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [x.strip() for x in r.stdout.decode("utf-8", "replace").splitlines() if x.strip()]


def decode_pdf(path: Path, max_pages: int = 2, dpi: int = 150) -> list[str]:
    """QR from the first pages (stops at the first page with a code). ~0.1 s per page."""
    if not available() or not shutil.which("pdftoppm"):
        return []
    import tempfile

    out: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-l", str(max_pages), str(path), f"{td}/q"],
                           capture_output=True, timeout=120)
        if r.returncode != 0:
            return []
        for im in sorted(Path(td).glob("q*.png")):
            out += decode_image(im)
            if out:
                break
    return out


def _date(s: str) -> str | None:
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d%m%y"):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _amount(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return round(float(s.replace(",", ".")), 2)
    except ValueError:
        return None


def parse(url: str) -> dict | None:
    """VeriFactu / TicketBAI URL → {sistema, nif, numero, fecha, total} (None if it is not one)."""
    try:
        u = urlparse(url.strip())
    except ValueError:
        return None
    q = {k.lower(): v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
    host = (u.netloc or "").lower()
    if ("agenciatributaria" in host or "aeat" in host) and "validarqr" in u.path.lower():
        nif = N.normalize(q.get("nif"))
        out = {"sistema": "verifactu" if "noverifactu" not in u.path.lower() else "no_verifactu",
               "nif": nif, "numero": unquote(q.get("numserie", "")).strip() or None,
               "fecha": _date(q.get("fecha", "")), "total": _amount(q.get("importe"))}
    elif "tbai" in u.path.lower() or "ticketbai" in host or "batuz" in host or "tbai" in (q.get("id") or "").lower():
        m = re.match(r"TBAI-([A-Z0-9]{9})-(\d{6})-", q.get("id", ""), re.I)
        serie = (q.get("s") or "").strip()
        num = (q.get("nf") or "").strip()
        out = {"sistema": "ticketbai", "nif": N.normalize(m.group(1)) if m else None,
               "numero": (f"{serie}{num}" if serie and not num.startswith(serie) else num) or None,
               "fecha": _date(m.group(2)) if m else None, "total": _amount(q.get("i"))}
    else:
        return None
    if not out["nif"] or out["total"] is None:
        return None
    out["nif_valido"] = N.is_valid(out["nif"])
    return out


def find(qr_texts: list[str], text: str = "") -> dict | None:
    """First fiscal QR among decoded payloads, or a VeriFactu URL printed in the text."""
    for t in list(qr_texts) + URL_RE.findall(text or ""):
        p = parse(t)
        if p:
            return p
    return None
