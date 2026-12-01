"""End-to-end processing: text → detection → extraction → classification → validation."""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import re
import time

from . import classify, validate
from . import qr as QR
from . import nif as N
from .config import Config
from .extract_rules import RulesExtractor, fix_ocr_numero, numero_ocr_dudoso
from .ocr_fix import fix_ocr_year, normalize_ocr_text
from .llm import LLMUnavailable, OllamaExtractor, check_llm_reply
from .parse import fmt_es, norm_text

AVISO_FISCAL = "Estimación, confírmalo con tu gestor."
AMOUNT_KEYS = ("base_imponible", "cuota_iva", "total")
# documents that look like an invoice but say what they are (not a sales invoice)
_NO_FACTURA_TITULOS = [r"\bpedido\b", r"\bcotizacion\b", r"\brecordatorio\b", r"\bpresupuesto\b", r"\bpressupost\b",
                       r"\boferta\b", r"\bticket regalo\b", r"\btiquet regal\b", r"aviso de cargo"]


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


def normalise(c: dict) -> dict:
    """Coerce an extractor candidate to the canonical shape."""
    c = copy.deepcopy(c or {})
    for side in ("emisor", "receptor"):
        p = c.get(side) or {}
        if isinstance(p, str):  # a model may answer "emisor": "Empresa SL"
            p = {"nombre": p}
        if not isinstance(p, dict):
            p = {}
        nombre, nif = p.get("nombre"), p.get("nif")
        c[side] = {"nombre": nombre.strip() or None if isinstance(nombre, str) else None,
                   "nif": N.normalize(str(nif)) if isinstance(nif, (str, int)) and nif != "" else None}
    for k in AMOUNT_KEYS:
        c[k] = _num(c.get(k))
    c["recargo_equivalencia"] = _num(c.get("recargo_equivalencia")) or 0.0
    c["suplidos"] = _num(c.get("suplidos")) or 0.0
    rows = []
    for r in c.get("desglose_iva") or []:
        if isinstance(r, dict) and r.get("tipo") is not None:
            rows.append({"tipo": float(_num(r.get("tipo")) or 0.0), "base": _num(r.get("base")), "cuota": _num(r.get("cuota"))})
    c["desglose_iva"] = rows
    irpf = c.get("retencion_irpf")
    if isinstance(irpf, dict) and _num(irpf.get("importe")):
        c["retencion_irpf"] = {"tipo": _num(irpf.get("tipo")), "importe": _num(irpf.get("importe"))}
    else:
        c["retencion_irpf"] = None
    f = c.get("fecha")
    if f and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(f)):
        from .parse import parse_date
        d = parse_date(str(f))
        c["fecha"] = d.isoformat() if d else None
    if c.get("numero") is not None:
        c["numero"] = str(c["numero"]).strip() or None if isinstance(c["numero"], (str, int)) else None
    if c.get("categoria") is not None and not isinstance(c["categoria"], str):
        c["categoria"] = None
    return c


def _from_einvoice(inv: dict, merged: dict) -> dict:
    """Facturae / UBL values (facturae.parse) → candidate in the pipeline's shape; text-derived extras kept."""
    taxes = inv.get("impuestos") or []
    rows = [{"tipo": t["tipo"], "base": t["base"], "cuota": t["cuota"]} for t in taxes if t.get("tipo") is not None]
    re_ = inv.get("re") if inv.get("re") is not None else round(sum(t.get("re") or 0 for t in taxes), 2)
    w = [x for x in inv.get("retenciones") or [] if x.get("importe")]
    sign = -1 if (inv.get("total") or 0) < 0 else 1
    irpf = {"tipo": w[0].get("tipo"), "importe": sign * round(sum(abs(x["importe"]) for x in w), 2)} if w else None
    c = normalise({
        "emisor": inv.get("emisor"), "receptor": inv.get("receptor"), "numero": inv.get("numero"), "fecha": inv.get("fecha"),
        "base_imponible": inv.get("base") if inv.get("base") is not None else round(sum(r["base"] or 0 for r in rows), 2),
        "desglose_iva": rows,
        "cuota_iva": inv.get("cuota") if inv.get("cuota") is not None else round(sum(r["cuota"] or 0 for r in rows), 2),
        "recargo_equivalencia": re_, "retencion_irpf": irpf, "total": inv.get("total"),
        "suplidos": inv.get("suplidos") or 0.0})
    c["tipo_documento"] = "rectificativa" if inv.get("rectificativa") else "factura"
    return {**merged, **c}


def fix_base_iva_incluido(c: dict, text: str) -> bool:
    """Model copied the IVA-included total as base (base not printed). Repair only when the printed
    rate proves it: (total − cuota) × tipo = cuota. Returns True if repaired."""
    base, cuota, total = c.get("base_imponible"), c.get("cuota_iva"), c.get("total")
    rows = c.get("desglose_iva") or []
    if None in (base, cuota, total) or cuota <= 0 or abs(base - total) > 0.01 or len(rows) != 1:
        return False
    if c.get("recargo_equivalencia") or c.get("retencion_irpf") or not re.search(r"iva\s*incl", norm_text(text)):
        return False
    tipo = rows[0].get("tipo") or 0
    nueva = round(total - cuota, 2)
    if tipo <= 0 or abs(round(nueva * tipo / 100, 2) - cuota) > 0.02:
        return False
    c["base_imponible"] = nueva
    rows[0]["base"] = nueva
    return True


def _in_text(value, text_norm: str, text_compact: str) -> bool:
    if value is None:
        return False
    if isinstance(value, float):
        return fmt_es(abs(value)) in text_compact or f"{abs(value):.2f}" in text_compact
    v = norm_text(str(value))
    return v in text_norm or v.replace(" ", "") in text_compact


def merge_llm_first(rules: dict, llm: dict) -> tuple[dict, dict]:
    """'llm' mode: take every LLM value, fall back to rules only where the LLM returned nothing."""
    out = copy.deepcopy(llm)
    src = {}
    for k in ("numero", "fecha", *AMOUNT_KEYS):
        src[k] = "llm" if out.get(k) is not None else "reglas"
        if out.get(k) is None:
            out[k] = rules.get(k)
    for side in ("emisor", "receptor"):
        for key in ("nif", "nombre"):
            src[f"{side}.{key}"] = "llm" if out[side].get(key) else "reglas"
            out[side][key] = out[side].get(key) or rules[side].get(key)
    if not out.get("desglose_iva"):
        out["desglose_iva"] = rules.get("desglose_iva")
    if llm.get("categoria"):
        out["_categoria_llm"] = llm["categoria"]
    return out, src


def merge(rules: dict, llm: dict | None, text: str, llm_first: bool = False,
          deducidos: list[str] | tuple = (), rules_conf: dict | None = None) -> tuple[dict, dict]:
    """Pick per field between rules and LLM candidates. Returns (merged, sources)."""
    if not llm:
        return rules, {k: "reglas" for k in rules}
    if llm_first:
        return merge_llm_first(rules, llm)
    tn = norm_text(text)
    tc = tn.replace(" ", "")
    out = copy.deepcopy(rules)
    src: dict[str, str] = {}
    # tax ids: valid checksum and present in the text wins
    for side in ("emisor", "receptor"):
        for key in ("nif", "nombre"):
            a, b = rules[side].get(key), llm[side].get(key)
            if key == "nif":
                ok_a = bool(a) and N.is_valid(a)
                ok_b = bool(b) and N.is_valid(b) and _in_text(b, tn, tc.upper().lower())
                pick_b = (ok_b and not ok_a) or (ok_b and ok_a and a != b and side == "receptor" and a == out["emisor"].get("nif"))
            else:
                pick_b = bool(b) and (not a or _in_text(b, tn, tc))
            out[side][key] = b if pick_b else a
            src[f"{side}.{key}"] = "llm" if pick_b else "reglas"
    # amounts: as a group, the one that adds up wins
    def amount_view(c):
        return {k: c.get(k) for k in (*AMOUNT_KEYS, "desglose_iva", "recargo_equivalencia", "retencion_irpf")}
    ra, la = amount_view(rules), amount_view(llm)
    r_ok = validate.check_total(ra).get("ok") and not deducidos  # derived amounts prove nothing
    l_ok = validate.check_total(la).get("ok")
    l_grounded = all(_in_text(la[k], tn, tc) for k in AMOUNT_KEYS if la[k] is not None) and la["total"] is not None
    use_llm = (l_ok and not r_ok and l_grounded) or (rules.get("total") is None and la["total"] is not None)
    if use_llm:
        out.update(la)
    for k in ra:
        src[k] = "llm" if use_llm else "reglas"
    # number and date
    for k in ("numero", "fecha"):
        a, b = rules.get(k), llm.get(k)
        rc = (rules_conf or {}).get(k, 0)
        grounded = b is not None and (k == "fecha" or _in_text(b, tn, tc))
        pick_b = grounded and (a is None or rc < 0.9)
        out[k] = b if pick_b else a
        src[k] = "llm" if pick_b else "reglas"
    # key-field disagreement between two independent extractors → a human decides
    disc = []
    for k, a, b in (("numero", rules.get("numero"), llm.get("numero")), ("fecha", rules.get("fecha"), llm.get("fecha")),
                    ("emisor.nif", rules["emisor"].get("nif"), llm["emisor"].get("nif")),
                    ("total", rules.get("total"), llm.get("total"))):
        if a is not None and b is not None and str(a).strip().upper() != str(b).strip().upper():
            disc.append(k)
    out["_discrepancias"] = disc
    if llm.get("categoria"):
        out["_categoria_llm"] = llm["categoria"]
    return out, src


class Pipeline:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or Config.from_env()
        self.rules = RulesExtractor()
        self.llm = None
        if self.cfg.modo in ("hibrido", "llm"):
            self.llm = OllamaExtractor(self.cfg.ollama_host, self.cfg.modelo, self.cfg.llm_timeout)
        self.segundo = None
        if self.cfg.modo == "hibrido" and self.cfg.segundo_lector:
            from .llm import GeneralExtractor
            host = self.cfg.segundo_host or self.cfg.ollama_host
            cls = OllamaExtractor if self.cfg.segundo_lector.startswith("facturalocal") else GeneralExtractor
            self.segundo = cls(host, self.cfg.segundo_lector, max(self.cfg.llm_timeout, 300.0))

    def _segundo_lector(self, doc: dict, text: str, text_alt: str | None = None, mis=None) -> dict:
        """Independent second reading (DECISIONS D7): disagreement → review; with `rescate`, agreement may clear soft doubts."""
        if self.segundo is None or (doc.get("requiere_revision") and not self.cfg.rescate):
            return doc  # already going to a person: a second reading could not change the outcome (saves its time)
        from . import segundo as S
        from .llm import GeneralExtractor
        try:
            if isinstance(self.segundo, GeneralExtractor):
                raw = self.segundo.extract(text, mis, text_alt=text_alt)
            else:
                raw = self.segundo.extract(text, mis)
            lectura = normalise(check_llm_reply(raw))
        except LLMUnavailable:
            lectura = None
        texto = text + ("\n" + text_alt if text_alt else "")
        return S.aplicar(doc, lectura, self.cfg.segundo_lector, rescate=self.cfg.rescate, texto=texto,
                         creible=self.cfg.veto == "creible")

    @staticmethod
    def _apply_qr(doc: dict, q: dict, conf: dict, sources) -> dict:
        """Cross-check (and fill gaps in) issuer NIF, number, date and total with the fiscal QR."""
        alnum = lambda v: re.sub(r"[^A-Z0-9]", "", str(v or "").upper())  # noqa: E731
        doc["qr_fiscal"] = {k: q[k] for k in ("sistema", "nif", "numero", "fecha", "total")}
        pairs = (("emisor.nif", (doc.get("emisor") or {}).get("nif"), q["nif"], lambda a, b: N.normalize(a) == N.normalize(b)),
                 ("numero", doc.get("numero"), q["numero"], lambda a, b: alnum(a) == alnum(b)),
                 ("fecha", doc.get("fecha"), q["fecha"], lambda a, b: a == b),
                 ("total", doc.get("total"), q["total"], lambda a, b: abs(float(a) - float(b)) <= 0.011))
        malos, rellenos = [], []
        for k, mine, theirs, same in pairs:
            if theirs is None:
                continue
            if mine is None:
                if k == "emisor.nif":
                    doc["emisor"] = dict(doc.get("emisor") or {}, nif=theirs)
                else:
                    doc[k] = theirs
                rellenos.append(k)
                conf[k] = 0.95
                if isinstance(sources, dict):
                    sources[k] = "qr"
            elif not same(mine, theirs):
                malos.append(f"{k} (documento {mine} / QR {theirs})")
            else:
                conf[k] = max(conf.get(k, 0), 0.99)
        if malos:
            return {"regla": "qr_fiscal", "ok": False, "detalle": "no coincide con el QR " + q["sistema"] + ": " + "; ".join(malos)}
        det = f"coincide con el QR {q['sistema']}" + (f" (completado desde el QR: {', '.join(rellenos)})" if rellenos else "")
        return {"regla": "qr_fiscal", "ok": True, "detalle": det}

    def llm_status(self) -> dict:
        if self.llm is None:
            return {"activo": False, "motivo": "modo reglas"}
        ok = self.llm.available()
        return {"activo": ok, "modelo": self.cfg.modelo, "host": self.cfg.ollama_host,
                "motivo": None if ok else "Ollama o el modelo no están disponibles; se usan solo reglas"}

    def process_text(self, text: str, mis_nifs: list[str] | None = None, today: dt.date | None = None,
                     meta: dict | None = None, qr_codes: list[str] | None = None, estructurado: dict | None = None,
                     segundo: bool = True) -> dict:
        doc = self._process_text(text, mis_nifs, today, meta, qr_codes, estructurado)
        if segundo and not estructurado and self.segundo is not None:
            doc = self._segundo_lector(doc, text, None, mis_nifs if mis_nifs is not None else self.cfg.mis_nifs)
        return doc

    def _process_text(self, text: str, mis_nifs: list[str] | None = None, today: dt.date | None = None,
                      meta: dict | None = None, qr_codes: list[str] | None = None, estructurado: dict | None = None) -> dict:
        t0 = time.perf_counter()
        mis = mis_nifs if mis_nifs is not None else self.cfg.mis_nifs
        es_ocr = bool((meta or {}).get("ocr")) and not estructurado
        text_llm = text
        if es_ocr:  # scans / photos: OCR-broken labels repaired (values untouched), see ocr_fix.py
            text = normalize_ocr_text(text)
        tipo, p_tipo = classify.detect(text)
        qrinfo = QR.find(qr_codes or [], text)
        if qrinfo and tipo == "no_factura":
            tipo, p_tipo = "factura", 0.85  # a VeriFactu / TicketBAI QR is only printed on invoices
        rules_raw = self.rules.extract(text, mis, ocr=es_ocr)
        deducidos = rules_raw.pop("_deducidos", [])
        reparaciones = rules_raw.pop("_reparaciones_ocr", [])
        rules = normalise(rules_raw)
        conf = rules.pop("_confianza", {})
        llm_raw, llm_err = None, None
        if self.llm is not None and not estructurado:  # e-invoices are exact: no model call
            try:
                llm_raw = normalise(check_llm_reply(self.llm.extract(text_llm, mis)))
                if fix_base_iva_incluido(llm_raw, text):
                    llm_raw["_base_corregida"] = True
            except LLMUnavailable as e:
                llm_err = str(e)
        merged, sources = merge(rules, llm_raw, text, llm_first=self.cfg.modo == "llm", deducidos=deducidos,
                                rules_conf=conf)
        if estructurado:  # e-invoice (Facturae / UBL): the XML values are exact, use them as they are
            merged, sources, deducidos = _from_einvoice(estructurado, merged), "xml", []
            conf.update({k: 0.99 for k in ("emisor.nif", "emisor.nombre", "receptor.nif", "numero", "fecha",
                                           "base_imponible", "cuota_iva", "total")})
            tipo, p_tipo = ("rectificativa" if estructurado.get("rectificativa") else "factura"), 0.99
        elif llm_raw is not None and self.cfg.modo == "llm":
            tipo = llm_raw.get("tipo_documento") or ("factura" if llm_raw.get("es_factura") else "no_factura")
            if tipo not in ("factura", "factura_simplificada", "rectificativa", "no_factura"):
                tipo = "factura" if llm_raw.get("es_factura") else "no_factura"
            p_tipo = 0.9
        elif llm_raw is not None:
            if llm_raw.get("es_factura") is False and tipo != "no_factura" and p_tipo < 0.9:
                tipo, p_tipo = "no_factura", 0.7
            elif llm_raw.get("es_factura") and tipo == "no_factura" and p_tipo < 0.9:
                tipo, p_tipo = llm_raw.get("tipo_documento") or "factura", 0.7
        if es_ocr and tipo == "no_factura" and p_tipo >= 0.8 and rules.get("total") is not None and \
                N.is_valid((rules.get("emisor") or {}).get("nif")) and re.search(r"\b(iva|i\.v\.a)\b", text, re.I) and \
                not any(re.search(r, classify.strip_accents(text.lower())) for r in classify.NEGATIVE_RULES + _NO_FACTURA_TITULOS):
            p_tipo = 0.7  # a photo with a valid tax id, IVA and a total is never dropped silently: rejected, but reviewed
        if tipo != "no_factura" and merged.get("tipo_documento") in ("rectificativa", "factura_simplificada"):
            tipo = merged["tipo_documento"]

        doc: dict = {"es_factura": tipo != "no_factura", "tipo_documento": tipo}
        if doc["es_factura"]:
            for k in ("emisor", "receptor", "numero", "fecha", "base_imponible", "desglose_iva", "cuota_iva",
                      "recargo_equivalencia", "retencion_irpf", "total"):
                doc[k] = merged.get(k)
            doc["suplidos"] = (estructurado.get("suplidos") or 0.0) if estructurado else (rules.get("suplidos") or 0.0)
            doc["moneda"] = "EUR"
            d, cd = classify.direction(doc["emisor"]["nif"], doc["receptor"]["nif"], mis)
            # no own NIF configured: a doc with an IRPF withheld by us is usually an expense; default gasto
            doc["direccion"] = d if d != "desconocido" else "gasto"
            conf["direccion"] = cd if d != "desconocido" else 0.4
            if doc["direccion"] == "ingreso":
                doc["categoria"], conf["categoria"], fuente = "ingreso", 0.95, "direccion"
            else:
                cat_text = text
                if estructurado:  # classify on what a printed invoice shows (issuer + items), not on our canonical template
                    cat_text = "\n".join([doc["emisor"]["nombre"] or ""] + [
                        f"{li['descripcion']}    {li['importe'] or 0:.2f}".replace(".", ",")
                        for li in estructurado.get("lineas") or [] if li.get("descripcion")])
                cat, pc, fuente = classify.category(cat_text, doc["emisor"]["nombre"])
                llm_cat = merged.get("_categoria_llm")
                if llm_cat in classify.CATEGORIAS and (pc < 0.7 or self.cfg.modo == "llm"):
                    cat, pc, fuente = llm_cat, 0.75, "llm"
                doc["categoria"], conf["categoria"] = cat, pc
            doc["cuenta_pgc_sugerida"] = classify.CUENTA_PGC.get(doc["categoria"])
            doc["fuente_categoria"] = fuente
        else:
            doc.update({"emisor": None, "receptor": None, "numero": None, "fecha": None, "base_imponible": None,
                        "desglose_iva": [], "cuota_iva": None, "recargo_equivalencia": None, "retencion_irpf": None,
                        "total": None, "moneda": None, "direccion": None, "categoria": None})
        conf["tipo_documento"] = round(p_tipo, 3)

        if doc["es_factura"] and (meta or {}).get("ocr") and doc.get("numero"):
            doc["numero"] = fix_ocr_numero(doc["numero"])  # 'TOO1-004512' → 'T001-004512', scans only
        if doc["es_factura"] and (meta or {}).get("ocr") and numero_ocr_dudoso(doc.get("numero")):
            conf["numero"] = min(conf.get("numero", 0), 0.6)  # scanned mixed code: check it against the original
        if doc["es_factura"] and es_ocr and doc.get("fecha"):
            fy = fix_ocr_year(doc["fecha"], today or dt.date.today())
            if fy:  # '2028' read for '2026' (8/6 confusion) on a date that would be in the future: repaired, still reviewed
                doc["fecha"] = fy
                conf["fecha"] = min(conf.get("fecha", 0), 0.6)
        qr_check = None
        if doc["es_factura"] and qrinfo:
            qr_check = self._apply_qr(doc, qrinfo, conf, sources)
        checks = validate.validate(doc, today)
        if estructurado and estructurado.get("otros_impuestos"):
            checks.append({"regla": "impuesto_no_iva", "ok": False, "detalle": "la factura electrónica lleva impuestos que no son "
                           "IVA (IGIC / IPSI, códigos " + ", ".join(o["codigo"] for o in estructurado["otros_impuestos"]) + ")"})
        if qr_check:
            checks.append(qr_check)
        if doc["es_factura"] and deducidos == ["base_imponible"] and len(doc.get("desglose_iva") or []) == 1 and \
                doc["desglose_iva"][0]["tipo"] > 0 and any(c["regla"] == "cuota_por_tipo" and c["ok"] for c in checks):
            # base not printed (IVA-included receipts): total − IVA, cross-checked against the printed rate × base
            for c in checks:
                if c["regla"] == "cuadre_total":
                    c["detalle"] += " (base calculada como total − IVA y comprobada con el tipo)"
            deducidos = []
        if doc["es_factura"] and deducidos and (sources == "reglas" or all(
                (sources.get(k) if isinstance(sources, dict) else "reglas") == "reglas" for k in deducidos)):
            # a derived amount makes base+IVA=total true by construction: do not count it as verified
            for c in checks:
                if c["regla"] == "cuadre_total" and c["ok"]:
                    c["ok"] = None
                    c["detalle"] += f" (no verificable: {', '.join(deducidos)} deducido)"
            checks.append({"regla": "importe_deducido", "ok": False,
                           "detalle": "importe no encontrado en el documento, calculado: " + ", ".join(deducidos)})
        if doc["es_factura"] and merged.get("_base_corregida"):
            for c in checks:
                if c["regla"] == "cuadre_total":
                    c["detalle"] += " (base no impresa: total − IVA, comprobada con el tipo)"
        if doc["es_factura"] and reparaciones and (sources == "reglas" or all(
                (sources.get(k) if isinstance(sources, dict) else "reglas") == "reglas" for k in AMOUNT_KEYS)):
            checks.append({"regla": "reparacion_ocr", "ok": True,
                           "detalle": "importes releídos (" + ", ".join(m.replace("_", " ") for m in reparaciones)
                           + "): base + IVA = total y la cuota corresponde al tipo impreso"})
        doc["validaciones"] = checks
        if doc["es_factura"] and merged.get("_discrepancias") and self.cfg.modo == "hibrido":
            checks.append({"regla": "discrepancia_modelo", "ok": False,
                           "detalle": "reglas y modelo no coinciden en: " + ", ".join(merged["_discrepancias"])})
        motivos = [c["regla"] for c in checks if c.get("ok") is False]
        # confidence: bounded by detection, lowered by failed checks and weak fields
        if doc["es_factura"]:
            arith_ok = next((c["ok"] for c in checks if c["regla"] == "cuadre_total"), None)
            # structural evidence: valid issuer NIF + number + date + amounts that add up ⇒ it is an invoice
            if arith_ok and doc.get("numero") and doc.get("fecha") and N.is_valid((doc.get("emisor") or {}).get("nif")):
                p_tipo = max(p_tipo, 0.9)
                conf["tipo_documento"] = round(p_tipo, 3)
            if arith_ok:
                for k in AMOUNT_KEYS:
                    conf[k] = max(conf.get(k, 0), 0.97)
            key_fields = ["emisor.nif", "numero", "fecha", "base_imponible", "cuota_iva", "total"]
            weak = [k for k in key_fields if conf.get(k, 0) < 0.7]
            score = min(conf.get(k, 0) for k in key_fields)
            score = min(score, p_tipo) if p_tipo < 0.8 else score
            if motivos:
                score = min(score, 0.5)
            motivos += [f"baja_confianza:{k}" for k in weak]
        else:
            score = p_tipo
            if p_tipo < 0.8:
                motivos.append("deteccion_dudosa")
            # rejected, yet it has everything an invoice has: never drop it silently (a lost expense is the worst error)
            r_ = rules
            if r_.get("numero") and N.is_valid((r_.get("emisor") or {}).get("nif")) and None not in (
                    r_.get("base_imponible"), r_.get("cuota_iva"), r_.get("total")) and abs(
                    r_["base_imponible"] + r_["cuota_iva"] + (r_.get("recargo_equivalencia") or 0) + (r_.get("suplidos") or 0)
                    - (((r_.get("retencion_irpf") or {}).get("importe")) or 0) - r_["total"]) <= 0.02 \
                    and not {"base_imponible", "cuota_iva", "total"} & set(deducidos):
                motivos.append("parece_factura")
                score = min(score, 0.5)
                # keep what was read, so the reviewer can confirm it as an invoice in one step
                d_, _ = classify.direction((r_.get("emisor") or {}).get("nif"), (r_.get("receptor") or {}).get("nif"), mis)
                d_ = d_ if d_ != "desconocido" else "gasto"
                doc["sugerencia_factura"] = {k: r_.get(k) for k in (
                    "emisor", "receptor", "numero", "fecha", "base_imponible", "desglose_iva", "cuota_iva",
                    "recargo_equivalencia", "retencion_irpf", "total")} | {
                    "tipo_documento": "factura", "direccion": d_,
                    "categoria": "ingreso" if d_ == "ingreso" else classify.category(text, (r_.get("emisor") or {}).get("nombre"))[0]}
        doc["confianza"] = round(score, 3)
        doc["confianza_campos"] = {k: round(v, 3) for k, v in conf.items()}
        doc["requiere_revision"] = bool(motivos) or score < self.cfg.umbral_revision
        if doc["requiere_revision"] and not motivos:
            motivos.append("confianza_global_baja")
        doc["motivos_revision"] = motivos
        doc["fuentes"] = "xml" if estructurado else (sources if llm_raw is not None else "reglas")
        if llm_err:
            doc["aviso_llm"] = llm_err
        doc["aviso"] = AVISO_FISCAL
        doc["procesado"] = {
            "ms": round((time.perf_counter() - t0) * 1000, 1),
            "modo": "hibrido" if llm_raw is not None else "reglas",
            "hash_texto": hashlib.sha256(text_llm.encode()).hexdigest()[:16],
        } | (meta or {})
        return doc

    # ---- second OCR reading (photos / scans): trust a value only when both engines agree ----
    _CLAVE = ("emisor.nif", "numero", "fecha", "base_imponible", "cuota_iva", "total")

    @staticmethod
    def _campo(doc: dict, f: str):
        v = doc
        for k in f.split("."):
            v = (v or {}).get(k) if isinstance(v, dict) else None
        return v

    @classmethod
    def discrepancias(cls, a: dict, b: dict) -> list[str]:
        """Key fields on which two readings of the same image disagree ([] = same document, same values)."""
        if bool(a.get("es_factura")) != bool(b.get("es_factura")):
            return ["es_factura"]
        if not a.get("es_factura"):
            return []
        out = []
        for f in cls._CLAVE:
            x, y = cls._campo(a, f), cls._campo(b, f)
            if f == "emisor.nif":
                same = N.normalize(x) == N.normalize(y)
            elif f == "numero":
                same = re.sub(r"\s", "", str(x or "")).upper() == re.sub(r"\s", "", str(y or "")).upper()
            elif f in ("base_imponible", "cuota_iva", "total"):
                same = (x is None and y is None) or (x is not None and y is not None and abs(float(x) - float(y)) <= 0.011)
            else:
                same = x == y
            if not same:
                out.append(f)
        return out

    @classmethod
    def _puntos_lectura(cls, d: dict) -> float:
        llenos = sum(cls._campo(d, f) is not None for f in cls._CLAVE)
        b, c, t = d.get("base_imponible"), d.get("cuota_iva"), d.get("total")
        cuadra = bool(d.get("es_factura")) and None not in (b, c, t) and abs(
            b + c + (d.get("recargo_equivalencia") or 0) - ((d.get("retencion_irpf") or {}).get("importe") or 0)
            + (d.get("suplidos") or 0) - t) <= 0.02
        return llenos + 2 * cuadra - 0.5 * len(d.get("motivos_revision") or []) + bool(d.get("es_factura"))

    @staticmethod
    def _cuadra(d: dict) -> bool:
        return any(c["regla"] == "cuadre_total" and c.get("ok") is True for c in d.get("validaciones") or []) and \
            not any(c["regla"] in ("cuota_por_tipo", "suma_bases", "importe_deducido", "tipo_iva") and c.get("ok") is False
                    for c in d.get("validaciones") or [])

    @classmethod
    def _lectura_fallida(cls, out: dict, otra: dict, dif: list[str]) -> bool:
        """True when `out` needs no review on its own (no reasons, valid NIF, number, date, amounts that add up) and,
        for every disagreeing field, `otra` has nothing plausible: no value, an invalid NIF, amounts that do not add up
        or a date its own checks reject. Measured on 11 photo / scan sets: 81 documents released, 0 wrong."""
        if out.get("requiere_revision") or not out.get("es_factura") or not otra.get("es_factura"):
            return False
        if not (cls._cuadra(out) and N.is_valid(cls._campo(out, "emisor.nif")) and out.get("numero") and out.get("fecha")):
            return False
        for f in dif:
            v = cls._campo(otra, f)
            if v is None:
                continue
            if f == "emisor.nif" and not N.is_valid(v):
                continue
            if f in AMOUNT_KEYS and not cls._cuadra(otra):
                continue
            if f == "fecha" and any(c["regla"] == "fecha" and c.get("ok") is False for c in otra.get("validaciones") or []):
                continue
            return False
        return True

    @classmethod
    def _completar_lectura(cls, out: dict, otra: dict, today: dt.date | None) -> list[str]:
        """Disagreeing readings (the document is in review anyway): fill what the kept reading could not read from the
        other one — a valid NIF, a number, a past date, or the whole amount block when only the other one adds up — and
        take the other number when the kept one is a truncated prefix of it ('2611' vs '2611-034-118-9921')."""
        if not (out.get("es_factura") and otra.get("es_factura")):
            return []
        hechos = []
        nif_o = (otra.get("emisor") or {}).get("nif")
        if not N.is_valid((out.get("emisor") or {}).get("nif")) and N.is_valid(nif_o):
            out["emisor"] = dict(out.get("emisor") or {}, nif=nif_o)
            hechos.append("emisor.nif")
        n_k, n_o = out.get("numero"), otra.get("numero")
        truncado = bool(n_k and n_o and len(n_o) > len(n_k) + 1 and n_o.upper().startswith(n_k.upper())
                        and not n_o[len(n_k)].isalnum() and not re.search(r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}", n_o))
        if n_o and (not n_k or truncado):
            out["numero"] = n_o
            hechos.append("numero")
        f_o = otra.get("fecha")
        if not out.get("fecha") and f_o and f_o <= (today or dt.date.today()).isoformat():
            out["fecha"] = f_o
            hechos.append("fecha")
        if not cls._cuadra(out) and cls._cuadra(otra):
            for k in ("base_imponible", "desglose_iva", "cuota_iva", "recargo_equivalencia", "retencion_irpf", "suplidos", "total"):
                out[k] = copy.deepcopy(otra.get(k))
            reglas = ("cuadre_total", "cuota_por_tipo", "suma_bases", "importe_deducido", "tipo_iva", "reparacion_ocr", "signo")
            out["validaciones"] = [c for c in out.get("validaciones") or [] if c["regla"] not in reglas] + \
                [copy.deepcopy(c) for c in otra.get("validaciones") or [] if c["regla"] in reglas]
            hechos.append("importes")
        return hechos

    def process_dual(self, text: str, text_alt: str | None, alt: "Pipeline | None" = None, **kw) -> dict:
        kw.pop("segundo", None)
        doc = self._process_dual(text, text_alt, alt, **kw)
        if self.segundo is not None:
            mis = kw.get("mis_nifs")
            doc = self._segundo_lector(doc, text, text_alt, mis if mis is not None else self.cfg.mis_nifs)
        return doc

    def _process_dual(self, text: str, text_alt: str | None, alt: "Pipeline | None" = None, **kw) -> dict:
        """Process the tesseract text and, if present, a second OCR reading of the same image (ocr2.py).

        Measured on the tuning photo / scan sets (scripts/exp_dual.py + DECISIONS.md D4): if both readings give the
        same document and the same key fields, the reading without doubts is kept (agreement of two independent
        engines is strong evidence); if they disagree, the more complete reading whose amounts add up is kept but
        the document goes to review with reason `ocr_discrepante` — never a silent pick. The second reading is processed by `alt` (rules only by
        default, so a hybrid set-up does not call the model twice)."""
        a = self.process_text(text, segundo=False, **kw)
        if not text_alt or not text_alt.strip():
            return a
        if alt is None:
            if self.llm is None:
                alt = self
            else:
                if getattr(self, "_alt_reglas", None) is None:
                    import dataclasses
                    self._alt_reglas = Pipeline(dataclasses.replace(self.cfg, modo="reglas"))
                alt = self._alt_reglas
        b = alt.process_text(text_alt, **kw)
        dif = self.discrepancias(a, b)
        ra, rb = a["requiere_revision"], b["requiere_revision"]
        if not dif:
            out = a if not ra else b
            out["segunda_lectura_ocr"] = "coincide"
            return out
        # disagreement: keep the reading that is more complete and whose amounts add up (fewer doubts breaks ties);
        # invoice-or-not disagreements keep the tesseract reading. Either way the document goes to review.
        if dif == ["es_factura"]:
            # tesseract unsure it is an invoice (damaged reading) while the second engine is confident it is: keep the latter
            dudosa_a = not a.get("es_factura") and "deteccion_dudosa" in (a.get("motivos_revision") or [])
            out = b if dudosa_a and (b.get("confianza_campos") or {}).get("tipo_documento", 0) >= 0.9 else a
        else:
            out = a if self._puntos_lectura(a) >= self._puntos_lectura(b) else b
        otra = b if out is a else a
        if dif != ["es_factura"] and self._lectura_fallida(out, otra, dif):
            # not two plausible readings: the other engine read nothing usable for the fields in question (empty, an
            # invalid NIF, amounts that do not add up, an impossible date) while the kept reading is complete, valid
            # and adds up — it is treated as a single reading (as before the second engine existed)
            out["segunda_lectura_ocr"] = "incompleta"
            out["validaciones"].append({"regla": "ocr_discrepante", "ok": None, "detalle": "la segunda lectura OCR no "
                                        "pudo leer: " + ", ".join(dif) + " (se usa la lectura completa)"})
            return out
        out["segunda_lectura_ocr"] = "distinta"
        completados = self._completar_lectura(out, otra, kw.get("today"))
        out["validaciones"].append({"regla": "ocr_discrepante", "ok": False,
                                    "detalle": "dos lecturas OCR de la imagen no coinciden en: " + ", ".join(dif)
                                    + (" (tomado de la otra lectura: " + ", ".join(completados) + ")" if completados else "")})
        out["requiere_revision"] = True
        if "ocr_discrepante" not in out["motivos_revision"]:
            out["motivos_revision"].append("ocr_discrepante")
        return out
