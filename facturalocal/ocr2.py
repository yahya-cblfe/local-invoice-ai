"""Second OCR reading (optional): RapidOCR = PaddleOCR PP-OCRv6 models on ONNX Runtime (Apache-2.0), CPU.

Why a second engine instead of replacing tesseract: on the tuning sets tesseract is better on flat scans
(the rules were written against its output) and RapidOCR is better on phone photos (fewer lost decimal
commas, shadows). Their errors are different, so the pipeline reads both and only trusts a value both
readings agree on (`Pipeline.process_dual`): disagreement → review instead of a silent error.

Optional: if `rapidocr` / `onnxruntime` are not installed, or FACTURALOCAL_OCR2=0, `leer()` returns None
and the product behaves exactly as before (tesseract only). Models (~20 MB) are fetched once by
`scripts/instalar.sh`; after that nothing goes to the network.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_ENGINE = None
_FAILED = False


def disponible() -> bool:
    if os.environ.get("FACTURALOCAL_OCR2", "1") == "0":
        return False
    try:
        import onnxruntime  # noqa: F401
        import rapidocr  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def _engine():
    global _ENGINE, _FAILED
    if _ENGINE is None and not _FAILED:
        try:
            from rapidocr import ModelType, OCRVersion, RapidOCR
            hilos = int(os.environ.get("FACTURALOCAL_OCR2_HILOS", "4"))
            _ENGINE = RapidOCR(params={"Rec.ocr_version": OCRVersion.PPOCRV6, "Det.ocr_version": OCRVersion.PPOCRV6,
                                       "Rec.model_type": ModelType.SMALL, "Det.model_type": ModelType.SMALL,
                                       "Global.log_level": "error",
                                       "EngineConfig.onnxruntime.intra_op_num_threads": hilos})
        except Exception:  # noqa: BLE001 - missing models / broken install → tesseract only
            _FAILED = True
    return _ENGINE


def lineas(boxes, txts) -> str:
    """Boxes → text lines in reading order (rows by vertical overlap, then left to right; wide gaps → 3 spaces)."""
    items = []
    for b, t in zip(boxes, txts):
        xs, ys = [p[0] for p in b], [p[1] for p in b]
        items.append((min(ys), max(ys), min(xs), max(xs), t))
    items.sort(key=lambda r: (r[0] + r[1]) / 2)
    rows: list[list] = []
    for it in items:
        cy, h = (it[0] + it[1]) / 2, it[1] - it[0]
        if rows:
            r = rows[-1]
            rcy = sum((x[0] + x[1]) / 2 for x in r) / len(r)
            rh = sum(x[1] - x[0] for x in r) / len(r)
            if abs(cy - rcy) < 0.5 * min(h, rh):
                r.append(it)
                continue
        rows.append([it])
    out = []
    for r in rows:
        r.sort(key=lambda x: x[2])
        s = r[0][4]
        for prev, cur in zip(r, r[1:]):
            cw = max(1.0, (prev[3] - prev[2]) / max(1, len(prev[4])))
            s += ("   " if cur[2] - prev[3] > 2.5 * cw else " ") + cur[4]
        out.append(s)
    return "\n".join(out)


def leer(path: Path) -> str | None:
    """Second reading of an image (same Pillow clean-up as the tesseract path), or None if unavailable."""
    if not disponible():
        return None
    eng = _engine()
    if eng is None:
        return None
    from .ingest import _preprocess
    try:
        with tempfile.TemporaryDirectory() as td:
            pre = Path(td) / "pre.png"
            try:
                _preprocess(Path(path), pre)
            except Exception:  # noqa: BLE001
                pre = Path(path)
            res = eng(str(pre))
            if res.boxes is None:
                return ""
            return lineas(res.boxes, res.txts)
    except Exception:  # noqa: BLE001 - never let the optional engine break ingestion
        return None
