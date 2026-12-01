"""Deterministic rules extractor for Spanish invoices (no model needed).

Returns a candidate dict in the output schema plus per-field confidences.
"""
from __future__ import annotations

import re

from . import nif as N
from .ocr_fix import amount_variants, amounts_proven
from .parse import find_amounts, find_dates, fix_ocr_in_numbers, norm_text, strip_accents

PCT_RE = re.compile(r"(\d{1,2}(?:[,\.]\d{1,2})?)\s?%")
CLIENT_LABEL_RE = re.compile(
    r"\b(cliente|client|facturar a|facturado a|datos del cliente|a la atencion de|destinatario|titular|"
    r"a nombre de|receptor|bill to|billed to|customer|adquirente|arrendatario|arrendataria)\b"
    r"|(?:^|\s)(?:sr\.?\s?/\s?sra\.|sra?\.|sres\.|senor(?:es|a)?|att\.|a/a)(?=\s|:)")  # address-block salutations
ISSUER_HINT_RE = re.compile(r"\b(emitida por|emisor|proveedor)\b")
ADDRESS_RE = re.compile(
    r"(\bc/|\bav\.|\bavda|\bpl\.|\bpza|\bcalle\b|\bcarrer\b|\bpaseo\b|\bronda\b|\bpol\. ?ind|\btel\.?\b|\btelf|@|www\.|"
    r"\b\d{5}\b|\bcups\b|\biban\b|\b(quay|street|road|avenue|ireland|dublin|london|paris|"
    r"strasse|straße|rue)\b)")
ROLE_RE = re.compile(r"^(advocad|abogad|asesor|assessor|arquitect|gestor|consultor|traductor|psicolog|fisioterap|"
                     r"dentist|odontolog|notari|procurador|enginyer|ingenier|disseny|diseñ|llicencia|licencia|lic\.|taxi\b|"
                     r"col\.?legiad|colegiad|"
                     # activity taglines under a freelancer's name ("Traducción y diseño editorial")
                     r"traducci|interpretaci|correcci|maquetaci|redacci)")
TITLE_WORDS = ("factura", "ticket", "minuta", "recibo", "invoice", "fra. simplificada", "abono")
COMPANY_SUFFIX_RE = re.compile(r"\b(s\.?l\.?u?\.?|s\.?a\.?|s\.?coop\.?|s\.?c\.?p\.?|c\.?b\.?|"
                               r"ltd\.?|limited|gmbh|sarl|sas|b\.?v\.?|s\.?r\.?l\.?|inc\.?|llc)\s*$", re.I)

NUM_TOKEN = r"[\.'\"\s\-]*([A-Z0-9][A-Z0-9\-/\.]{0,24}[A-Z0-9]|[0-9])"
NUMBER_LABELS = [
    (re.compile(r"\b(?:ticket|tique|tiquet)\s*(?:n[ºo°]\.?)?\s*[:#]\s*" + NUM_TOKEN, re.I), 0.86),
    (re.compile(r"^\s*(?:ticket|tique|tiquet)\s+(?:n[ºo°]\.?\s*)?(?=[A-Z]{0,3}[0-9][0-9\-/]*\d\b)" + NUM_TOKEN, re.I), 0.8),
    (re.compile(r"(?:invoice\s*(?:no|n[ºo°]|number|#)\.?|n[ºo°\*]\.?\s*(?:de\s*)?doc(?:umento)?\.?|serie\s*/\s*numero|"
                r"ref\.?\s*(?:de\s*)?factura|numero\s+de\s+documento)\s*[:#\.|\-]?\s*" + NUM_TOKEN, re.I), 0.92),
    (re.compile(r"^\s*(?:factura|invoice|fra\.?)\s*(?:simplificada|rectificativa)?\s*(?:[:|#]|\s-\s)\s*" + NUM_TOKEN, re.I), 0.88),
    (re.compile(r"(?:n[ºo°\.\*]{1,2}|num\.?|numero|nro\.?)\s*(?:de\s*)?(?:factura|fra\.?)\s*[:#\.|\-]?\s*" + NUM_TOKEN, re.I), 0.95),
    (re.compile(r"(?:factura|fra\.?|minuta[^\n]{0,25}?)\s*(?:rectificativa\s*|simplificada\s*|de honorarios\s*)?(?<![a-z])(?:n[ºo°\.\*]{1,2}|num\.?|numero)\s*[:#\.|\-]?\s*" + NUM_TOKEN, re.I), 0.95),
    (re.compile(r"^\s*(?:numero de (?:la )?factura|num\. factura|n[ºo] factura)\s*[:#'’]?\s*" + NUM_TOKEN, re.I), 0.95),
    (re.compile(r"(?:^|\s)(?:n|no|num|numero)[ºo°\*]?\.?\s*[:#]\s*" + NUM_TOKEN, re.I), 0.85),
    (re.compile(r"^\s*(?:asunto:\s*)?(?:factura|fra\.?)(?: rectificativa| simplificada)?(?:\s+|-(?=\d))(?:numero\s+)?" + NUM_TOKEN, re.I), 0.88),
    (re.compile(r"\b(?:n[ºo°]\.?|num\.?|numero)\s*(?:de\s*)?(?:ticket|tiquet|tique)\s*[:#]?\s*" + NUM_TOKEN, re.I), 0.9),
    (re.compile(r"(?:asunto:\s*)?factura(?: rectificativa| simplificada)?\s+(?:numero\s+)?" + NUM_TOKEN, re.I), 0.75),
    (re.compile(r"\bnumero\s+" + NUM_TOKEN, re.I), 0.7),
    (re.compile(r"^\s*n[ºo°]\.?\s+" + NUM_TOKEN, re.I), 0.8),
    (re.compile(r"(?:^|\s)nº\s+(?=[a-z0-9\-/]*\d)" + NUM_TOKEN, re.I), 0.8),
    # "Nº abono: AB-2026-000412", "Núm. rectificativa R-12" (credit notes)
    (re.compile(r"\b(?:n[ºo°]\.?|num\.?|numero)\s*(?:de\s*)?(?:abono|rectificativa)\s*[:#\.]?\s*" + NUM_TOKEN, re.I), 0.93),
    # "FRA.SIMPL. 0233-0094-551208" (abbreviated simplified-invoice label on till receipts)
    (re.compile(r"^\s*(?:fra|fact|factura)\.?\s*simpl(?:if)?\.?\s*[:#]?\s*(?=[A-Z]{0,4}[0-9][0-9\-/\.]*\d)" + NUM_TOKEN, re.I), 0.86),
]

TOTAL_LABELS = [
    (re.compile(r"\b(importe de (?:esta|la) factura|total de (?:esta|la) factura|total factura|total a pagar|importe total|total euros|total eur|total a abonar|total abono|liquido a pagar|liquido a percibir|total a pagar)\b"), 0.97),
    (re.compile(r"(?<!sub)\btotal\b(?!\s*(iva|i\.v\.a|recargo|devengado|presupuesto|base|bases|cuota|irpf|retenc|deducc))"), 0.9),
    (re.compile(r"\bimporte pagado\b"), 0.6),
    (re.compile(r"^\s*\(?importe\s*(?:a pagar)?\s*(?:\(?(?:eur|€)\)?)?\s*[:\.]*\s*-?\d[\d\.,]*\s*(?:eur|€)?\s*\)?\s*$"), 0.6),
]
BASE_LABELS = [
    (re.compile(r"\b(base imponible|base imposable|b\. ?imponible|base total|total base|bases imponibles|total sin impuestos|total sin iva)\b"), 0.95),
    (re.compile(r"\b(subtotal|importe neto|neto|base)\b"), 0.8),
]
PAYMENT_LINE_RE = re.compile(r"a pagar|cobrado|pagado|pendiente|entregado|saldo|deducir|anticipo|propina|a cuenta|liquido")
IVA_TOTAL_LABEL = re.compile(r"\b(total iva|total i\.v\.a\.?|cuota iva total|total cuota|iva total|total cuotas)\b")
IVA_LINE = re.compile(r"\b(iva|i\.v\.a\.?|cuota iva|cuota|vat|impuesto)\b")
RECARGO_LABEL = re.compile(r"\b(recargo|r\.e\.|rec\. equiv)|"
                           r"\bre\.?(?=\s*(?:0[,\.]26|0[,\.]5|0[,\.]62|1|1[,\.]4|1[,\.]75|5[,\.]2)\s?%)")  # OCR "RE. 5,2%"
# surcharges that are NOT recargo de equivalencia ("Recargo combustible 6 %", "recargo s/ gasoil", "recargo por urgencia")
SURCHARGE_RE = re.compile(r"recargo\W+(?:\w+\W+){0,2}?(?:combustible|carburante|gasoil|gasoleo|urgencia|urgente|financiero|"
                          r"aplazamiento|domicilio|festivo|nocturno|servicio|reembolso|demora|"
                          r"consorcio|compensacion de seguros|clea)")  # insurance levies (Consorcio, CLEA)
SUPLIDOS_LABEL = re.compile(r"\b(suplidos?|gastos suplidos|provision de fondos|pagado por cuenta del cliente|"
                            r"fianza|deposito en garantia)\b")  # outside the IVA base, added to the total
# public fees collected for an administration (municipal sewage / waste fees on a water bill, the DGT fee at the ITV):
# outside the IVA base and added to the total, like suplidos
TASA_AJENA = re.compile(r"^\s*(taxa|tasa|taxes|tasas)\b(?!.*\b(total|iva|i\.v\.a)\b).*\b(ajuntament|ayuntamiento|municipal|"
                        r"dgt|trafico|transit)\b")  # the fee is the line's own label; never a total or IVA line
IRPF_LABEL = re.compile(r"\b(irpf|i\.r\.p\.f\.?|retencion|retencio)\b")
NEG_DATE_CTX = re.compile(r"(vencimiento|venciment|\bvence|periodo|período|del \d|cargo|pago|entrega|validez|nacimiento|pedido)")


def _amounts(line: str) -> list[float]:
    """Amounts on a line, ignoring percentages, dates and 'x3' quantities."""
    clean = PCT_RE.sub(" ", line)
    clean = re.sub(r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}", " ", clean)
    clean = re.sub(r"\bx\d+\b", " ", clean)
    return find_amounts(clean)


def _pct(line: str) -> float | None:
    m = PCT_RE.search(line)
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return None


COLUMN_NAMES = ["% iva", "tipo", "base", "iva", "cuota", "re", "recargo", "irpf", "retencion", "total"]


def _column_map(header_raw: str, header_low: str, values_line: str) -> tuple[dict, list[float]]:
    """Map amounts in `values_line` to the header column whose text ends nearest (right-aligned tables)."""
    cols = []
    for m in re.finditer(r"%\s?iva|%|[a-z\.]+", header_low):
        name = m.group(0).replace(" ", " ").strip(".")
        name = "% iva" if name.startswith("%") else ("irpf" if name.startswith("ret") else name)
        if name in COLUMN_NAMES or name == "% iva":
            cols.append((name, m.start(), m.end()))
    mapping: dict = {}
    rates: list[float] = []
    if not cols:
        return mapping, rates
    for m in re.finditer(r"-?[\d][\d\.,+]*", values_line):
        tok = m.group(0)
        end = m.end()
        name = min(cols, key=lambda c: min(abs(c[2] - end), abs(c[1] - m.start())))[0]
        if name in ("% iva", "tipo"):
            for part in tok.split("+"):
                try:
                    rates.append(float(part.replace(",", ".")))
                except ValueError:
                    pass
            continue
        from .parse import parse_amount
        v = parse_amount(tok)
        if v is not None and name not in mapping:
            mapping[name] = v
    return mapping, rates


# Summary-table header read in column order: "Base Imp. %IVA Cuota", "B.IMPONIBLE %IVA CUOTA IVA %R.E. CUOTA R.E.",
# "Total (IVA excluido)  IVA  Total (IVA incluido)". Values are mapped by order when the counts match.
_ORDERED_COL_RE = re.compile(
    r"(?P<re_amt>cuota\s*r\.?\s?[eb]\b\.?|cuota\s*recargo|importe\s*r\.?\s?e\b\.?|rec[aà]rrec\b|(?<!%)(?<!% )recargo\b(?!\s*(?:de\s*)?equiv))"  # OCR: "R.B." for "R.E."
    r"|(?P<re_rate>(?:%|\ba)\s*r\.?\s?e\b\.?|%\s*recargo|tipo\s*r\.?\s?e\b\.?)"  # OCR: "AR.E." for "%R.E."
    r"|(?P<re_amt2>(?<![%\w])r\.?\s?e\b\.?)"  # bare "RE" / "R.E." column after "%RE": the recargo amount
    r"|(?P<base>base\s*imp[a-z]*\.?|b\.\s?imponible|base|total\s*\(?\s*iva\s*excluido\s*\)?|\(?iva\s*excluido\)?|importe\s*neto|neto)"
    r"|(?P<total>total\s*\(?\s*iva\s*incluido\s*\)?|\(?iva\s*incluido\)?|total)"
    r"|(?P<rate>%\s*i\.?v\.?a\.?|tipo\s*(?:de\s*)?i\.?v\.?a\.?|\btipo\b|\btipus\b|%)"
    r"|(?P<cuota>cuota\s*i\.?v\.?a\.?|cuota|quota|importe\s*i\.?v\.?a\.?|i\.?v\.?a\.?)")
_VAL_TOKEN_RE = re.compile(r"-?\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|-?\d+(?:[,\.]\d{1,2})?")


def _ordered_header(lw: str) -> list[str] | None:
    lw = re.sub(r"\b(?:iva|i\.v\.a\.?)\s*\d{1,2}(?:[,\.]\d{1,2})?\s?%(?=.*\b(?:cuota|quota)\b)", " ", lw)  # "IVA 21%" over no column
    if re.search(r"\d", lw):
        return None
    lw = re.sub(r"[\*#](?=\s?(?:i\.?v\.?a|r\.\s?e\b))", "%", lw)  # OCR of "%IVA" / "%R.E." as "*IVA"
    kinds = [("re_amt" if m.lastgroup == "re_amt2" else m.lastgroup) for m in _ORDERED_COL_RE.finditer(lw)]
    if kinds.count("re_amt") and "re_rate" not in kinds and not re.search(r"cuota\s*r|cuota\s*recargo|importe\s*r", lw):
        return None  # a bare "RE" is only the recargo amount when a %RE column precedes it
    if len(kinds) >= 4 and kinds[:2] == ["cuota", "rate"] and kinds.count("cuota") == 2 and "base" in kinds:
        kinds = kinds[1:]  # "IVA  %  BASE  QUOTA" over "A  4,00  6,83  0,27": the first IVA column holds the row letter
    if len(kinds) >= 3 and kinds[0] == "cuota" and kinds.count("cuota") == 2 and "base" in kinds and "rate" not in kinds:
        kinds = ["rate", *kinds[1:]]  # "IVA  BASE IMP.  CUOTA": the first IVA column holds the rate ("A 21%")
    if kinds == ["base", "cuota"]:
        return kinds  # "Base imposable  IVA" over rows "A 4%  17,31  0,69" (rate read from each row)
    if len(kinds) >= 3 and "base" in kinds and ("cuota" in kinds or "total" in kinds) and \
            len(set(kinds)) == len(kinds) - kinds.count("total") + min(1, kinds.count("total")):
        return kinds
    return None


def _ordered_values(ln: str, kinds: list[str]) -> dict | None:
    """Map numbers of a table row to `kinds` by order; None when the count does not match."""
    from .parse import parse_amount
    clean = re.sub(r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}", " ", ln)
    toks = _VAL_TOKEN_RE.findall(clean)
    if len(toks) == len(kinds) + 1 and "rate" not in kinds and (re.match(r"^\s*(?:[A-Z]\s+)?\d{1,2}(?:[,\.]\d{1,2})?\s?%", ln)
                                                               or re.match(r"^\s*(?:4|5|10|21)\s{2,}\d", ln)):
        kinds = ["rate", *kinds]  # leading rate column not named in the header ("4   628,80   25,15 …")
    if len(toks) != len(kinds):
        return None
    pct_toks = {m.group(1) for m in re.finditer(r"(\d+(?:[,\.]\d{1,2})?)\s?%", clean)}
    if any(t in pct_toks for k, t in zip(kinds, toks) if k not in ("rate", "re_rate")):
        return None  # "Base imponible  IVA / 200,00  21%": the IVA column holds the rate, not the cuota
    out = {}
    for k, t in zip(kinds, toks):
        v = parse_amount(t) if "," in t or "." in t else float(t)
        if v is None:
            return None
        out[k] = v
    return out


def _column_value(header: str, nxt: str, key: str) -> str | None:
    """Return the token in `nxt` that sits under the column `key` of `header`."""
    h = norm_text(header) if False else header.lower()
    idx = norm_text(header).find(key)
    if idx < 0:
        return None
    # work on raw strings, assume monospace alignment
    for m in re.finditer(r"\S+(?: \S+)*", nxt):
        if m.start() <= idx + 2 and m.end() > idx:
            return m.group(0).split("  ")[0]
    del h
    return None


_LETTER_FIX = {"0": "o", "1": "l", "5": "s", "8": "b"}


def fix_ocr_in_words(s: str) -> str:
    """'C1ara 5erra' -> 'Clara Serra': digits inside or starting alphabetic words."""
    def fix(m):
        w = m.group(0)
        letters = sum(c.isalpha() for c in w)
        if letters < 2 or letters < len(w) - 2:
            return w
        out = []
        for i, c in enumerate(w):
            if c in _LETTER_FIX:
                rep = _LETTER_FIX[c]
                neigh = (w[i - 1] if i else "") + (w[i + 1] if i + 1 < len(w) else "")
                out.append(rep.upper() if neigh.isupper() or (i == 0 and len(w) > 1 and w[1].islower() and rep in "s") else rep)
            else:
                out.append(c)
        return "".join(out)
    return re.sub(r"[A-Za-zÀ-ÿ0158]+", fix, s)


def _fix_label_words(lw: str) -> str:
    """Same-length fix of OCR digits inside alphabetic words, for label matching only."""
    return re.sub(r"(?<=[a-z])[0158](?=[a-z])|(?<=[a-z]{2})1(?=\b)|\b[0158](?=[a-z]{2})",
                  lambda m: _LETTER_FIX[m.group(0)], lw)


def fix_ocr_numero(n: str | None) -> str | None:
    """'TOO1-004512' → 'T001-004512': inside a separator-delimited segment, O read for 0 is replaced only when the
    segment then becomes a short letter prefix + digits (a normal series). Mixed codes are left alone."""
    if not n or "O" not in n.upper():
        return n
    def seg(m):
        x = m.group(0)
        y = re.sub(r"[Oo](?=[Oo]*\d)|(?<=\d)[Oo]+", lambda k: "0" * len(k.group(0)), x)
        return y if y != x and re.fullmatch(r"[A-Za-z]{0,4}\d+", y) and re.search(r"\d", x) else x
    return re.sub(r"[^\-/\.\s]+", seg, n)


def numero_ocr_dudoso(n: str | None) -> bool:
    """From a scan, these cannot be trusted character by character: a segment that switches letter↔digit twice or
    more with OCR-confusable characters ('ESGKO1AB2026'); a 1–2 character number ('1' left from 'Factura #2026-0412'
    read as '1$2026-0412'); a dot between digits in a number that otherwise uses - or / ('FEP-26-0.77'); a digit
    that looks like a letter between letters ('T1F/2026/0311' for 'TIF/…')."""
    if n and len(re.sub(r"[\W_]", "", n)) <= 2:
        return True
    if n and re.search(r"\d\.\d", n) and re.search(r"[-/]", n):
        return True
    for x in re.split(r"[\-/\.\s]+", n or ""):
        kinds = ["d" if c.isdigit() else "a" for c in x if c.isalnum()]
        switches = sum(1 for i in range(1, len(kinds)) if kinds[i] != kinds[i - 1])
        # a confusable letter, or a confusable digit between letters ('T1F' for 'TIF', 'C0M' for 'COM')
        if switches >= 2 and re.search(r"[OQDIlSBGZ0125683]", x) and re.search(r"[OQDIlSBGZ]|(?<=[A-Za-z])[0125683](?=[A-Za-z])", x):
            return True
    return False


def _low_lines(lines: list[str]) -> list[str]:
    """Lower-case, accent-free copies of `lines` for label matching (same length whenever possible)."""
    low = [strip_accents(ln.lower()) for ln in lines]
    low = [lw if len(lw) == len(ln) else norm_text(ln) for lw, ln in zip(low, lines)]
    return [_fix_label_words(lw) for lw in low]


_ROMAN_MONTH = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12}


def _prep_line(ln: str) -> str:
    """Layout conventions that hide labels or values from the rules (no value is changed):
    dotted leaders ("Número ........ SPA-26-04412"), decimals written with an apostrophe on hand-filled pads ("465'00"),
    Roman-numeral months ("12 - XI - 2026"), bilingual labels glued with a slash ("Zk./Nº:", "Oinarria/Base", "Data/Fecha")."""
    ln = re.sub(r"\s*\.{4,}\s*", " :  ", ln)
    ln = re.sub(r"(?<=\d)'(?=\d{2}(?!\d))", ",", ln)
    ln = re.sub(r"\b(\d{1,2})\s*[-/\.]\s*(XII|XI|X|IX|VIII|VII|VI|V|IV|III|II|I)\s*[-/\.]\s*(20\d{2})\b",
                lambda m: f"{int(m.group(1)):02d}/{_ROMAN_MONTH[m.group(2)]:02d}/{m.group(3)}", ln)
    ln = re.sub(r"^(\s*)[A-Za-zÀ-ÿ]{2,12}\.?/\s?(?=(?:Base|Cuota|Total|Fecha|IVA|NIF)\b|N[º°\*o]?\.?[;,]?:)", r"\1", ln, flags=re.I)
    ln = re.sub(r"^(\s*N[º°\*])[;,](?=:)", r"\1", ln)  # OCR "N*;:"
    return ln


class RulesExtractor:
    name = "rules"

    def extract(self, text: str, mis_nifs: list[str] | None = None, ocr: bool = False) -> dict:
        mis = {N.normalize(x) for x in (mis_nifs or []) if x}
        # OCR inserts blank lines at random (header → values, label → value). All are dropped: keeping the ones that
        # separate blocks (for the name look-ups) was measured and is worse (holdout −0.9, scanned realistic −2.2 points).
        raw_lines = [_prep_line(fix_ocr_in_numbers(ln.rstrip())) for ln in text.splitlines() if ln.strip() or "\f" in ln]
        lines = [ln for ln in raw_lines]
        low = _low_lines(lines)
        conf: dict[str, float] = {}
        out: dict = {"emisor": {"nombre": None, "nif": None}, "receptor": {"nombre": None, "nif": None}}

        # ---------------------------------------------------------- document type
        full_low = "\n".join(low)
        if re.search(r"rectificativa|rectifica (a )?la factura|factura rectificada|\babono\b", full_low):
            out["tipo_documento"] = "rectificativa"
        elif re.search(r"factura simplificada|fra\. simplificada|\bticket\b|^\s*tique", full_low, re.M):
            out["tipo_documento"] = "factura_simplificada"
        else:
            out["tipo_documento"] = "factura"

        # ---------------------------------------------------------- tax ids
        line_starts = []
        pos = 0
        for ln in lines:
            line_starts.append(pos)
            pos += len(ln) + 1
        joined = "\n".join(lines)

        def line_of(off: int) -> int:
            lo, hi = 0, len(line_starts) - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if line_starts[mid] <= off:
                    lo = mid
                else:
                    hi = mid - 1
            return lo

        cands = []
        seen = set()
        for v, off, ok in N.find_all(joined):
            if v in seen:
                continue
            seen.add(v)
            cands.append({"nif": v, "line": line_of(off), "ok": ok, "off": off})
        # Skip ids that belong to a worker / third person lines
        client_lines = [i for i, ln in enumerate(low) if CLIENT_LABEL_RE.search(ln)]
        emitter_pat = re.search(r"emitida por (.+?) \((?:nif|cif)\s*([A-Z0-9\-]+)\)", " ".join(lines), re.I)
        receiver_pat = re.search(r"a nombre de (.+?) \((?:nif|cif)\s*([A-Z0-9\-]+)\)", " ".join(lines), re.I)

        def is_client_nif(c) -> bool:
            for cl in client_lines:
                if cl <= c["line"] <= cl + 4:
                    # same line as label but label after the nif (e.g. "Factura ... Cliente") is rare
                    return True
            return False

        emisor_nif = receptor_nif = None
        if emitter_pat:
            emisor_nif = N.normalize(emitter_pat.group(2))
            out["emisor"]["nombre"] = emitter_pat.group(1).strip()
        if receiver_pat:
            receptor_nif = N.normalize(receiver_pat.group(2))
            out["receptor"]["nombre"] = receiver_pat.group(1).strip()
        if not emisor_nif:
            non_client = [c for c in cands if not is_client_nif(c)]
            client = [c for c in cands if is_client_nif(c)]
            if non_client:
                emisor_nif = non_client[0]["nif"]
            if client:
                receptor_nif = client[0]["nif"]
            if not emisor_nif and len(cands) >= 2:
                emisor_nif = cands[0]["nif"]
                receptor_nif = cands[1]["nif"]
            elif not emisor_nif and len(cands) == 1 and not client:
                emisor_nif = cands[0]["nif"]
            if receptor_nif is None and len(non_client) >= 2:
                receptor_nif = non_client[1]["nif"]
            # Own NIF known: it must be on one side.
            if mis and emisor_nif and receptor_nif is None and emisor_nif in mis and client_lines:
                pass
        out["emisor"]["nif"] = emisor_nif
        out["receptor"]["nif"] = receptor_nif
        conf["emisor.nif"] = 0.95 if emisor_nif and N.is_valid(emisor_nif) else (0.5 if emisor_nif else 0.0)
        conf["receptor.nif"] = 0.9 if receptor_nif and N.is_valid(receptor_nif) else (0.5 if receptor_nif else 0.3)

        # ---------------------------------------------------------- names
        cand_by_nif = {c["nif"]: c for c in cands}
        if not out["emisor"]["nombre"]:
            out["emisor"]["nombre"] = self._name_for(lines, low, cand_by_nif.get(emisor_nif), issuer=True)
        if not out["receptor"]["nombre"]:
            out["receptor"]["nombre"] = self._receiver_name(lines, low, client_lines, cand_by_nif.get(receptor_nif))
        conf["emisor.nombre"] = 0.8 if out["emisor"]["nombre"] else 0.0
        conf["receptor.nombre"] = 0.7 if out["receptor"]["nombre"] else 0.3

        # ---------------------------------------------------------- number + date
        out["numero"], conf["numero"] = self._number(lines, low)
        out["fecha"], conf["fecha"] = self._date(lines, low)

        # ---------------------------------------------------------- amounts
        amounts = self._amount_block(lines, low)
        if ocr and not amounts_proven(amounts["values"], amounts["values"]["_deducidos"]):
            # OCR lost a decimal separator / merged two columns: a re-reading is used only if its amounts prove themselves
            for motivo, var in amount_variants(lines):
                alt = self._amount_block(var, _low_lines(var))
                if amounts_proven(alt["values"], alt["values"]["_deducidos"]):
                    amounts = alt
                    out["_reparaciones_ocr"] = [motivo]
                    break
        out.update(amounts.pop("values"))
        conf.update(amounts.pop("conf"))
        out["moneda"] = "EUR"
        out["_confianza"] = conf
        return out

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _clean_name(s: str) -> str | None:
        s = fix_ocr_in_words(s)
        s = re.sub(r"(?<=[Ll])(?:[+•∙\*]|-\+|\+-|-·|·-)(?=[Ll])", "·", s)  # Catalan "l·l" as read by OCR ("INSTAL-+LACIONS")
        s = re.sub(r"^\s*(factura(\s+(rectificativa|simplificada|ordinaria))?|ticket|minuta|recibo|invoice)\b[\s:]+(?=[A-ZÁÉÍÓÚÑ])", "",
                   s, flags=re.I)
        s = re.sub(r"(\s+[a-zA-Z])+\s*$", "", s)  # trailing OCR crumbs: "Berta Riera Soler d"
        s = re.sub(r"^\s*(vendido por|emitida por|emitido por|proveedor|seller|sold by|raz[oó]n social|arrendador|arrendadora)\s*:?\s+", "", s, flags=re.I)
        s = re.sub(r"^\s*emisor\s*:\s*", "", s, flags=re.I)  # "Emisor: X" (but "Emisor Digital SL" is a name)
        s = re.sub(r"\s{2,}", "  ", s.strip())
        # drop title words at the beginning (e.g. "FACTURA      Empresa SL")
        parts = [p.strip() for p in s.split("  ") if p.strip()]
        parts = [p for p in parts if not norm_text(p).startswith(TITLE_WORDS) and not N.find_all(p)]
        if not parts:
            return None
        s = parts[-1] if len(parts) > 1 else parts[0]
        s = re.sub(r"^(cliente|client|facturar a|facturado a|a la atencion de|a la atención de|titular|destinatario)\s*:\s*", "", s, flags=re.I)
        s = re.split(r"\s+(?:NIF|CIF|N\.I\.F\.|C\.I\.F\.|DNI|VAT)\b", s)[0]
        s = s.strip(" -:|,;'\"`“”‘’")
        s = re.sub(r"\s+(?:[a-z]{1,2}|[^\w\s.,]+)(?:\s+[^\w\s]+)*\s*$", "", s) if re.search(r"(S\.?L\.?U?|S\.?A\.?U?)\.?\s+\S{1,2}\s*$", s) else s
        # "Name — Advocada", "Llicència 017 - Name": drop role / licence / numbered segments
        segs = [x.strip() for x in re.split(r"\s+[—–-]\s+", s) if x.strip()]
        if len(segs) > 1:
            keep = [x for x in segs if not re.search(r"\d", x) and not ROLE_RE.search(norm_text(x))]
            if keep:
                s = keep[0]
        if sum(c.isdigit() for c in s) > sum(c.isalpha() for c in s):
            return None  # "PGD-26-2290 17/11/2026" is a number/date, not a name
        if re.search(r"\d,\d{2}\s*(?:€|eur\b|euros\b)?\s*$", s, re.I):
            return None  # "Suscripción Pro (noviembre) 100,00 EUR" is an item line with its amount, not a name
        if len(s) < 3 or not re.search(r"[A-Za-zÁÉÍÓÚáéíóúÑñ]{2}", s):
            return None
        return s

    def _looks_like_name(self, ln: str, lw: str) -> bool:
        if not ln.strip():
            return False
        if ADDRESS_RE.search(lw) and not (COMPANY_SUFFIX_RE.search(ln.strip()) and not re.search(r"\d", ln)):
            return False  # "Llibreria del Carrer Ample, S.L." is a company, "C/ Ample 12" is not
        if re.match(r"^\s*(" + "|".join(TITLE_WORDS) + r")\b", lw) and not COMPANY_SUFFIX_RE.search(ln.strip()):
            return False
        if re.search(r"\b(nif|cif|dni|n\.i\.f|c\.i\.f|fecha|data|numero|asunto|tipo|concepto|descripcion)\b", lw) and \
                not re.match(r"^\s*[A-ZÁÉÍÓÚÑ][^:]{3,}\s+-\s+", ln):
            return False
        letters = sum(c.isalpha() for c in ln)
        return letters >= 4 and letters >= 0.5 * len(ln.strip().replace(" ", ""))

    def _name_for(self, lines, low, cand, issuer: bool) -> str | None:
        if cand is None:
            # first plausible line in the document
            for ln, lw in list(zip(lines, low))[:6]:
                if self._looks_like_name(ln, lw):
                    return self._clean_name(ln)
            return None
        i = cand["line"]
        ln = lines[i]
        # "Name - NIF: X - address" / "Name NIF X" on same line
        m = re.match(r"^\s*(.+?)\s+[-|·—–]\s+(?:NIF|CIF|N\.I\.F\.|C\.I\.F\.|NIF/CIF)", ln, re.I) or \
            re.match(r"^\s*(.+?)\s{2,}(?:NIF|CIF|N\.I\.F\.|C\.I\.F\.|NIF/CIF|VAT|DNI|NIE)(?![A-Za-z])", ln, re.I) or \
            re.match(r"^\s*(.+?\b(?:S\.?L\.?U?|S\.?A\.?U?|S\.?C\.?P)\.?),?\s+(?:NIF|CIF|N\.I\.F\.|C\.I\.F\.|NIF/CIF)(?![A-Za-z])", ln, re.I)
        if m and ROLE_RE.search(norm_text(m.group(1).strip())) and not COMPANY_SUFFIX_RE.search(m.group(1).strip()):
            m = None  # "Traductor-intèrpret jurat · NIF …": a role, the name is on a line above
        if m and not ADDRESS_RE.search(norm_text(m.group(1))):
            seg = m.group(1).split("  ")[-1] if not COMPANY_SUFFIX_RE.search(m.group(1).strip()) else m.group(1)
            if self._looks_like_name(seg, norm_text(seg)) or COMPANY_SUFFIX_RE.search(seg.strip()):
                name = self._clean_name(seg)
                if name:
                    return name
        col = self._nif_column(ln, cand["nif"])
        for j in range(i - 1, max(-1, i - 5), -1):
            if col is not None and re.search(r"\S\s{3,}\S", lines[j]):
                # two-column header ("EMISOR ... CLIENTE"): take the column above this NIF
                segs = [(m.start(), m.group(0)) for m in re.finditer(r"\S+(?:\s{1,2}\S+)*", lines[j])]
                seg = next((t for st, t in reversed(segs) if st <= col + 3), None)
                if seg and self._looks_like_name(seg, norm_text(seg)):
                    name = self._clean_name(seg)
                    if name and not re.match(r"^(abogad|asesor|arquitect|diseñador|consultor|profesional)", name, re.I):
                        return name
            if self._looks_like_name(lines[j], low[j]):
                name = self._clean_name(lines[j])
                if name and not re.match(r"^(abogad|asesor|arquitect|diseñador|consultor|profesional)", name, re.I) \
                        and not (ROLE_RE.search(norm_text(name)) and not COMPANY_SUFFIX_RE.search(name)):
                    return name
        # issuer header may be right-aligned on line 0 (FACTURA   Empresa)
        for ln2, lw2 in list(zip(lines, low))[:4]:
            if self._looks_like_name(ln2, lw2) or re.match(r"^\s*factura", lw2):
                name = self._clean_name(ln2)
                if name:
                    return name
        return None

    @staticmethod
    def _nif_column(line: str, nif: str) -> int | None:
        """Character column where `nif` is printed in `line` (separators / ES prefix allowed), if found."""
        if not nif:
            return None
        m = re.search(r"[\s\-\.]?".join(map(re.escape, nif)), line, re.I)
        if not m:
            return None
        k = m.start()
        lab = re.search(r"(?:nif|cif|dni|nie|vat|n\.i\.f\.|c\.i\.f\.)[\s:/A-Za-z\.]*$", line[:k], re.I)
        return lab.start() if lab else k

    def _receiver_name(self, lines, low, client_lines, cand) -> str | None:
        for cl in client_lines:
            ln = lines[cl]
            lw = low[cl]
            if re.search(r"\b(estimado|asunto)\b", lw):
                continue
            m = re.search(r"(?:cliente|client|facturar a|facturado a|a la atenci[oó]n de|titular|destinatario)\s*:\s*(.+)", ln, re.I)
            if m:
                name = self._clean_name(m.group(1))
                if name:
                    return name
            # column header "CLIENTE" → value under the same column in next line
            if re.search(r"\bcliente\b", lw) and cl + 1 < len(lines) and re.search(r"\bnumero\b|\bfecha\b", lw):
                idx = lw.find("cliente")
                seg = lines[cl + 1][idx:].strip()
                if seg:
                    return self._clean_name(seg)
            for j in range(cl + 1, min(len(lines), cl + 3)):
                if self._looks_like_name(lines[j], low[j]):
                    return self._clean_name(lines[j])
        if cand is not None:
            return self._name_for(lines, low, cand, issuer=False)
        return None

    def _number(self, lines, low):
        best = (None, 0.0)
        for i, (ln, lw) in enumerate(zip(lines, low)):
            if re.search(r"rectifica|presupuesto|pedido|albaran|ref\.(?!\s*(de\s*)?factura)", lw) and not re.search(r"^\s*factura", lw):
                continue
            # OCR variants of "nº" / "núm." ("n?", "n%", "n*", "num,") — same length, so spans still map to `ln`
            src = re.sub(r"(?<=\bn)[\?%\*'\"”“’]{1,2}(?=[\s:]+[a-z]{0,4}[\-/]?\d)",
                         lambda m: "º" + " " * (len(m.group(0)) - 1), lw)  # OCR of "nº" (n? n% n* n” n*%) before a number
            # OCR of "Nº" as "N9", "N?*", "N*-", "N°." before "de factura" / "factura" / ":" (same length kept)
            src = re.sub(r"\bn[9\?%\*'°º\-\.]{1,3}(?=\s*(?:de\s+)?(?:factura|fra\b|:))",
                         lambda m: "nº" + " " * (len(m.group(0)) - 2), src)
            src = re.sub(r"\b(num\.{0,2}|nº)\s*:?\s*(?=(?:de\s+)?factura\b)",
                         lambda m: m.group(1)[:4] + " " * (len(m.group(0)) - len(m.group(1)[:4])), src)
            src = re.sub(r"(?<=factura )n0(?=\s+\d)", "nº", src)  # OCR of "FACTURA Nº 26-0277"
            src = re.sub(r"(?<=\s)[“”\"'‘’](?=[a-z])|(?<=[a-z])['’‘](?=\s)", " ", src)  # OCR: 'FACTURA “N* FV-…', "Número de' factura"
            src = re.sub(r"\bnum\.\.", "num. ", src)
            src = re.sub(r"(?<=\bnum),", ".", src)
            src = re.sub(r"(?<=factura) \.(?=n)", "  ", src)
            # column header style
            if re.search(r"\bnumero\b", lw) and re.search(r"\bfecha\b", lw) and i + 1 < len(lines) and "factura" not in lw \
                    and not re.search(r"\d", lw):
                idx = lw.find("numero")
                seg = lines[i + 1][max(0, idx - 1):].split()
                if seg and re.search(r"\d", seg[0]) and 0.9 > best[1]:
                    best = (seg[0], 0.9)
                continue
            for rx, score in NUMBER_LABELS:
                m = rx.search(src)
                if not m:
                    continue
                # recover original casing from the raw line at the same span
                start, end = m.span(1)
                tok = ln[start:end] if len(ln) == len(lw) else m.group(1).upper()
                tok = tok.strip(".:,")
                if re.fullmatch(r"[A-Z]{1,4}", tok) and (mx := re.match(r" (\d[\d\-/\.]*\d)\b", ln[end:] if len(ln) == len(lw) else "")):
                    tok = f"{tok} {mx.group(1)}"  # "Factura n.º GR 26/0388": series letters, a space, the number
                if re.fullmatch(r"[0\W]+", tok) or re.search(r"(col.?legiad[oa]|col.?legiat|colegiad[oa]|licencia|llicencia|"
                                                           r"registro|inscripci)\W{0,3}\w{0,3}\W{0,3}$", src[:start]):
                    continue  # "col·legiat nº 0000", "nº de registro …": a professional / registry number, not the invoice's
                if re.match(r"\s?[,\.]\d{2}(?!\d)", src[end:end + 4]) and re.fullmatch(r"\d{1,4}", tok):
                    continue  # "TOTAL FACTURA 579,20": an amount, not the invoice number
                if not re.search(r"\d", tok) or (N.is_valid(tok) and re.fullmatch(r"(ES)?[A-Z]?\d{7,8}[A-Z0-9]", tok.upper())) or re.search(r"\b(nif|cif|dni|nie|n\.i\.f)\b\W{0,3}nº?\s*$", src[:start]) or re.fullmatch(r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}|20\d{2}([/\-\.])[01]?\d\1[0-3]?\d", tok):
                    continue
                if score > best[1]:
                    best = (tok, score)
                break
        return best

    def _date(self, lines, low):
        # 1) labelled
        for i, (ln, lw) in enumerate(zip(lines, low)):
            m = re.search(r"\b(fecha( de)? (expedicion|emision|factura)|fecha|data|lugar y fecha|emitida el|expedida el|emitida(?=\s*[:\-])|issued(?=\s*(?:on\b|:))|issue date|"
                          r"invoice date|data d'emissio|data factura)\b[\s:\.]*", lw)
            if m and not NEG_DATE_CTX.search(lw[m.start():m.end() + 12]):
                ds = find_dates(ln[m.end():]) if len(ln) == len(lw) else find_dates(lw[m.end():])
                if ds:
                    return ds[0][0].isoformat(), 0.95
                # column header style: date under the header in next line
                if i + 1 < len(lines):
                    idx = lw.find(m.group(1))
                    ds = find_dates(lines[i + 1][max(0, idx - 2):])
                    if ds:
                        return ds[0][0].isoformat(), 0.9
            m2 = re.search(r"\bcon fecha\b", lw)
            if m2:
                ds = find_dates(ln[m2.end():])
                if ds:
                    return ds[0][0].isoformat(), 0.9
        # 2) first date not in a negative context
        found = []
        for ln, lw in zip(lines, low):
            if NEG_DATE_CTX.search(lw):
                continue
            found += [d for d, _ in find_dates(ln)]
        if found:
            # a single distinct date (typical ticket) is reliable
            return found[0].isoformat(), 0.85 if len(set(found)) == 1 else 0.6
        return None, 0.0

    def _amount_block(self, lines, low):
        values: dict = {}
        conf: dict = {}
        total_c = []  # (score, idx, value)
        base_c = []
        desglose: dict[float, dict] = {}
        cuota_total = None
        recargo = None
        irpf = None
        suplidos = None
        header_cols = None
        line_table_header = None  # last item-table header ("Concepto  Neto  IVA %  Importe IVA  Total")

        derived: set[str] = set()
        ordered = None  # (kinds, rows_seen) while reading an ordered summary table
        iva_incl_rate = None
        exento_vals: set[float] = set()
        incl_c = []  # (line, rate, amount): "IVA 21% incluido 1,28" — the IVA inside an IVA-included total
        exento_txt = any(re.search(r"\b(exent[ao]|exempt[ae]?|no sujet[ao]|no subjecte)\b", x) for x in low)
        skip_until = -1
        for i, (ln, lw) in enumerate(zip(lines, low)):
            if i <= skip_until:
                continue
            pairs_b = re.findall(r"base\s*(\d{1,2}(?:[,\.]\d+)?)\s*%\s*:?\s*(-?[\d\.]+,\d{2}|-?\d+\.\d{2})", lw)
            pairs_c = dict(re.findall(r"(?:iva|cuota)\s*(\d{1,2}(?:[,\.]\d+)?)\s*%\s*:?\s*(-?[\d\.]+,\d{2}|-?\d+\.\d{2})", lw))
            if len(pairs_b) >= 2 and all(r in pairs_c for r, _ in pairs_b):
                from .parse import parse_amount
                for r, b in pairs_b:
                    rate = float(r.replace(",", "."))
                    desglose[rate] = {"tipo": rate, "base": parse_amount(b), "cuota": parse_amount(pairs_c[r])}
                continue
            kinds = _ordered_header(lw)
            if kinds:
                ordered = (kinds, 0)
                if not (re.search(r"\bbase\b", lw) and re.search(r"\btotal\b", lw) and i + 1 < len(lines)):
                    continue  # otherwise the aligned-column reader below also sees this header
            if ordered:
                vals = _ordered_values(ln, ordered[0])
                if vals is not None and not re.search(r"[a-z]{3,}", re.sub(r"\b(total|eur|euros)\b", "", lw)):
                    ordered = (ordered[0], ordered[1] + 1)
                    rate = vals.get("rate")
                    if rate is not None and rate in (0, 2, 4, 5, 7.5, 10, 21) and "base" in vals:
                        row = desglose.setdefault(rate, {"tipo": rate, "base": 0.0, "cuota": 0.0})
                        row["base"] = round((row["base"] or 0) + vals["base"], 2)
                        row["cuota"] = round((row["cuota"] or 0) + vals.get("cuota", 0.0), 2)
                        if "re_amt" in vals:
                            row["recargo"] = round((row.get("recargo") or 0) + vals["re_amt"], 2)
                    else:
                        if "base" in vals:
                            base_c.append((0.93, i, vals["base"]))
                        if "cuota" in vals:
                            cuota_total = vals["cuota"]
                        if "re_amt" in vals:
                            recargo = abs(vals["re_amt"])
                    if "total" in vals:
                        total_c.append((0.95, i, vals["total"]))
                    continue
                ordered = None
            am = _amounts(ln)
            is_header = bool(re.search(r"\bbase\b", lw) and re.search(r"\btotal\b", lw) and not am)
            if not am and not is_header and i + 1 < len(lines) and re.search(r"(base|total|iva|irpf|recargo|subtotal)[^a-z]*:?\s*$", lw) \
                    and not re.search(r"[a-z]", low[i + 1]) :
                am = _amounts(lines[i + 1])  # value broken onto the next line
            if not am and not re.search(r"\d", lw) and len(re.findall(r"\b(neto|base|iva|cuota|total|importe)\b", lw)) >= 3:
                line_table_header = (lines[i], lw)
            if line_table_header and am and len(am) >= 3 and re.match(r"^\s*(totales|suma total|sumas?)\b", lw):
                # "TOTALES  520,00  109,20  629,20" under the item table: map by column, keep only if it adds up
                hdr_raw, hdr_low = line_table_header
                hdr_low = re.sub(r"\bneto\b", "base", hdr_low)
                mapping, _ = _column_map(hdr_raw, hdr_low, ln)
                b_, q_, t_ = mapping.get("base"), mapping.get("iva", mapping.get("cuota")), mapping.get("total")
                if (None in (b_, q_, t_) or abs(b_ + q_ - t_) > 0.02) and len(am) == 3 and abs(am[0] + am[1] - am[2]) <= 0.02:
                    b_, q_, t_ = am  # OCR lost the column alignment; the three numbers still prove themselves
                if None not in (b_, q_, t_) and abs(b_ + q_ - t_) <= 0.02:
                    base_c.append((0.93, i, b_))
                    cuota_total = q_
                    total_c.append((0.95, i, t_))
                    continue
            # column-style summary table: header with base/total in one line and values below
            if re.search(r"\bbase\b", lw) and re.search(r"\btotal\b", lw) and not am and i + 1 < len(lines):
                header_cols = (i, lw)
                continue
            if header_cols and i == header_cols[0] + 1 and am:
                # several per-rate rows under the header ("A 21,00 19,79 4,16 23,95" / "B 10,00 …"): the invoice
                # figures are the sums, never the first row alone
                multi = []
                for j in range(i, min(i + 8, len(lines))):
                    if not _amounts(lines[j]) or re.search(r"[a-z]{3,}", re.sub(r"\b(total|eur|euros)\b", "", low[j])):
                        break
                    mp_j, rt_j = _column_map(lines[header_cols[0]], header_cols[1], lines[j])
                    m_r = re.match(r"^\s*(?:[A-Z]\s+)?(\d{1,2}(?:[,\.]\d{1,2})?)\s?%", lines[j])
                    if not rt_j and m_r:  # "Tipus IVA": the rate column is not named "%IVA"/"tipo"
                        rt_j = [float(m_r.group(1).replace(",", "."))]
                        vals_j = _amounts(lines[j][m_r.end():])
                        if len(vals_j) in (2, 3):
                            mp_j = dict(zip(["base", "iva", "total"][:len(vals_j)], vals_j))
                    q_j = mp_j.get("iva", mp_j.get("cuota"))
                    if "base" not in mp_j or q_j is None or len(rt_j) != 1 or rt_j[0] not in (0, 2, 4, 5, 7.5, 10, 21) \
                            or abs(mp_j["base"] * rt_j[0] / 100 - q_j) > 0.02:
                        break
                    multi.append((j, rt_j[0], mp_j["base"], q_j, mp_j.get("total")))
                if len(multi) >= 2 and len({m[1] for m in multi}) == len(multi):
                    for _, r_, b_, q_, _t in multi:
                        desglose[r_] = {"tipo": r_, "base": b_, "cuota": q_}
                    base_c.append((0.92, i, round(sum(m[2] for m in multi), 2)))
                    cuota_total = round(sum(m[3] for m in multi), 2)
                    if all(m[4] is not None for m in multi):
                        # below any labelled TOTAL: if OCR lost a row, the partial sums still add up between
                        # themselves, and only the disagreement with the printed total sends it to review
                        total_c.append((0.89, i, round(sum(m[4] for m in multi), 2)))
                    header_cols = None
                    skip_until = multi[-1][0]
                    continue
                mapping, rates = _column_map(lines[header_cols[0]], header_cols[1], ln)
                kinds_h = _ordered_header(header_cols[1])
                ov = _ordered_values(ln, kinds_h) if kinds_h else None
                if ov and None not in (ov.get("base"), ov.get("cuota"), ov.get("total")):
                    okd = lambda b, q, r_, t: b is not None and q is not None and t is not None and abs(b + q + (r_ or 0) - t) <= 0.02  # noqa: E731
                    if okd(ov["base"], ov["cuota"], ov.get("re_amt"), ov["total"]) and not okd(
                            mapping.get("base"), mapping.get("iva", mapping.get("cuota")), mapping.get("re", mapping.get("recargo")), mapping.get("total")):
                        # OCR lost the column alignment; the values in header order add up, the positional ones do not
                        mapping = {"base": ov["base"], "iva": ov["cuota"], "total": ov["total"]} | ({"re": ov["re_amt"]} if "re_amt" in ov else {})
                        rates = [ov["rate"]] if ov.get("rate") is not None else []
                if "base" in mapping:
                    base_c.append((0.92, i, mapping["base"]))
                if "total" in mapping:  # a per-rate row ("A 21,00 …") ranks below a printed TOTAL line
                    total_c.append((0.89 if len(rates) == 1 and "% iva" in lines[header_cols[0]].lower().replace("%iva", "% iva") else 0.95,
                                    i, mapping["total"]))
                if "iva" in mapping or "cuota" in mapping:
                    cuota_total = mapping.get("iva", mapping.get("cuota"))
                if "re" in mapping or "recargo" in mapping:
                    recargo = abs(mapping.get("re", mapping.get("recargo")))
                if "irpf" in mapping:
                    irpf = {"tipo": None, "importe": abs(mapping["irpf"])}
                if len(rates) == 1 and cuota_total is not None and "base" in mapping:
                    desglose[rates[0]] = {"tipo": rates[0], "base": mapping["base"], "cuota": cuota_total}
                continue
            if not am:
                # email-style sentences: "Base imponible de X euros, IVA al 21% de Y euros ... Importe total: Z euros"
                continue
            # "Total base 735,00   Total IVA 35,77   Total recàrrec 4,63": several labelled totals on one line
            tl = re.findall(r"total\s+(base(?:\s+impo[a-z]+)?|i\.?v\.?a\.?|quota(?:\s+iva)?|cuota(?:\s+iva)?|rec[aà]rrec|recargo|r\.\s?e\.?)"
                            r"\s*:?\s*(-?[\d\.]+,\d{2})(?!\d)", lw)
            if len(tl) >= 2:
                from .parse import parse_amount
                for lab, v in tl:
                    v = parse_amount(v)
                    if lab.startswith("base"):
                        base_c.append((0.95, i, v))
                    elif lab.startswith(("rec", "r")):
                        recargo = abs(v)
                    else:
                        cuota_total = v
                continue
            mbr = re.search(r"\bimporte bruto\s*:?\s*(-?[\d\.]+,\d{2})\b.*?\bi\.?v\.?a\.?\s*(?:al\s*)?(\d{1,2})\s*(?:%|por ciento)\s*:?\s*(-?[\d\.]+,\d{2})\b", lw)
            if mbr:
                from .parse import parse_amount
                b_, r_, q_ = parse_amount(mbr.group(1)), float(mbr.group(2)), parse_amount(mbr.group(3))
                if r_ in (4, 10, 21) and b_ is not None and q_ is not None and abs(b_ * r_ / 100 - q_) <= 0.02:
                    base_c.append((0.9, i, b_))
                    cuota_total = q_
                    desglose[r_] = {"tipo": r_, "base": b_, "cuota": q_}
                    continue
            if re.search(r"\b(base imponible de|importe total:|iva al|retencion de irpf|recargo de equivalencia de)\b", lw):
                self._sentence_amounts(ln, lw, values_acc := {})
                if "base" in values_acc:
                    base_c.append((0.9, i, values_acc["base"]))
                if "total" in values_acc:
                    total_c.append((0.95, i, values_acc["total"]))
                if "iva" in values_acc:
                    cuota_total = values_acc["iva"]
                    if values_acc.get("iva_tipo") is not None:
                        desglose[values_acc["iva_tipo"]] = {"tipo": values_acc["iva_tipo"], "base": None, "cuota": values_acc["iva"]}
                if "irpf" in values_acc:
                    irpf = {"tipo": values_acc.get("irpf_tipo"), "importe": values_acc["irpf"]}
                if "re" in values_acc:
                    recargo = values_acc["re"]
                continue
            if SUPLIDOS_LABEL.search(lw) or TASA_AJENA.search(lw):
                # disbursements paid on the client's behalf: outside the IVA base, added to the total
                suplidos = abs(am[-1]) if re.search(r"total", lw) else round((suplidos or 0) + abs(am[-1]), 2)
                continue
            if IRPF_LABEL.search(lw) and not re.search(r"contingencias|devengado|liquido", lw):
                irpf = {"tipo": _pct(ln), "importe": abs(am[-1])}
                continue
            if IVA_TOTAL_LABEL.search(lw):
                cuota_total = am[-1]
                continue
            if len(am) == 1 and _pct(ln) in (4.0, 10.0, 21.0) and re.search(r"\b(iva|i\.v\.a)\b", lw) and \
                    re.search(r"\b(incl\.?|incluid[oa]|inclos|inclus|included)", lw):
                incl_c.append((i, _pct(ln), abs(am[0])))
            inc = re.search(r"\b(?:iva|i\.v\.a\.?)\s*(?:\(?\d{1,2}(?:[,\.]\d{1,2})?\s?%\)?\s*)?(?:incl\.?|incluido|inclos|inclus|included)\s*[:=]\s*\d", lw) \
                or re.match(r"\s*(?:iva|i\.v\.a\.?)\s*(?:incl\.?|incluido|inclos|inclus|included)\s*\(?\s*\d{1,2}(?:[,\.]\d{1,2})?\s?%\s*\)?\s*[:=]?\s*\d", lw)
            # (second form: the label IS the IVA with its rate, "IVA incluido (21 %)   1,95 €"; without a rate,
            # "IVA INCLUIDO 5,00" is the IVA-included total, handled below)
            if inc and len(am) == 1 and not re.search(r"total|importe|import\b", lw):
                # "(IVA 21% incluido: 0,56)": the cuota contained in an IVA-included total
                cuota_total = abs(am[-1])
                if _pct(ln) is not None:
                    desglose[_pct(ln)] = {"tipo": _pct(ln), "base": None, "cuota": abs(am[-1])}
                continue
            if re.search(r"\b(iva|i\.v\.a)\b", lw) and re.search(r"\b(incl\.?|incluido|inclos|inclus|included)\b", lw) and len(am) == 1 \
                    and not any(rx.search(lw) for rx, _ in BASE_LABELS):
                # "IMPORT: 18,70 € (IVA 10% inclòs)": a total with IVA included, not a cuota
                total_c.append((0.85, i, am[-1]))
                iva_incl_rate = _pct(ln)
                continue
            if re.search(r"\b(no sujet|no subjec|exent|exempt)", lw) and not any(rx.search(lw) for rx, _ in TOTAL_LABELS):
                money = [a for a in am if re.search(r"\d,\d{2}\b", ln)]
                if money:
                    exento_vals.add(abs(money[-1]))
                continue
            if RECARGO_LABEL.search(lw) and not SURCHARGE_RE.search(lw) and not IVA_LINE.search(lw.replace("recargo", "")):
                if re.search(r"total", lw) or recargo is None:
                    recargo = abs(am[-1]) if re.search(r"total", lw) else (recargo or 0) + abs(am[-1])
                continue
            matched_total = False
            is_base_line = bool(BASE_LABELS[0][0].search(lw))  # "Total HT / Base imponible", "Total base imponible"
            for rx, sc in TOTAL_LABELS:
                if rx.search(lw) and not IVA_TOTAL_LABEL.search(lw) and not (is_base_line and sc < 0.97):
                    total_c.append((sc, i, am[-1]))
                    matched_total = True
                    break
            if matched_total:
                continue
            rate_here = _pct(ln)
            if len(am) >= 2 and rate_here is not None and IVA_LINE.search(re.sub(r"base\s*imp[a-z]*\.?", "", lw)) and \
                    any(rx.search(lw) for rx, _ in BASE_LABELS):
                # "BASE IMP. 10%  25,82   IVA  2,58" — base and cuota on one line
                desglose[rate_here] = {"tipo": rate_here, "base": am[0], "cuota": am[1]}
                continue
            mb = BASE_LABELS[0][0].search(lw) or re.search(r"\bbase\b", lw)
            mq = re.search(r"\b(cuota(?:\s*i\.?v\.?a\.?)?|i\.?v\.?a\.?)\b", lw[mb.end():]) if mb else None
            if mb and mq and len(am) == 2 and rate_here is None and \
                    not re.search(r"incl|total|con iva", lw[mb.end():]) and \
                    (am[1] == 0 or any(abs(am[0] * r / 100 - am[1]) <= 0.02 for r in (4, 5, 10, 21))):
                # "Base 30,00  Cuota IVA 6,30": two labelled amounts on one line, in label order
                base_c.append((0.93, i, am[0]))
                cuota_total = am[1]
                continue
            for rx, sc in BASE_LABELS:
                if rx.search(lw) and not re.search(r"\btipo\b", lw):
                    base_c.append((sc, i, am[-1]))
                    break
            else:
                rate = _pct(ln)
                is_iva_row = IVA_LINE.search(lw) or re.match(r"^\s*\d{1,2}(?:[,\.]\d+)?\s?%", ln)
                if rate is not None and is_iva_row and rate in (0, 2, 4, 5, 7.5, 10, 21):
                    am_np = _amounts(re.sub(r"\([^)]*\)", " ", ln))
                    if am_np and len(am_np) < len(am):  # "IVA 10% (art. 91.Uno.2.10º LIVA) 104,40": not amounts
                        am = am_np
                    row = desglose.setdefault(rate, {"tipo": rate, "base": None, "cuota": None})
                    if len(am) >= 2:
                        row["base"], row["cuota"] = am[0], am[1]
                        if len(am) >= 3:
                            row["recargo"] = am[2]
                    else:
                        row["cuota"] = am[-1]

        def pick(cs):
            if not cs:
                return None, 0.0
            cs = sorted(cs, key=lambda x: (x[0], x[1]))
            return cs[-1][2], cs[-1][0]

        total, ct = pick(total_c)
        base, cb = pick(base_c)
        total_c_all = total_c
        rows = sorted(desglose.values(), key=lambda r: -r["tipo"])
        if len(rows) == 1 and rows[0]["base"] is None:
            rows[0]["base"] = base
        if rows and all(r["base"] is not None for r in rows) and base is None:
            base = round(sum(r["base"] for r in rows), 2)
            cb = 0.75
        cuota = cuota_total
        if cuota is None and rows and all(r["cuota"] is not None for r in rows):
            cuota = round(sum(r["cuota"] for r in rows), 2)
        if recargo is None and rows and any(r.get("recargo") for r in rows):
            recargo = round(sum(r.get("recargo") or 0 for r in rows), 2)
        if rows and len(rows) == 1 and rows[0]["cuota"] is None and cuota is not None:
            rows[0]["cuota"] = cuota
        # "IVA 21%:-10,89" (OCR read a space as a minus): IVA is never negative when base and total are positive
        if cuota is not None and cuota < 0 and (base or 0) > 0 and (total or 0) > 0:
            cuota = abs(cuota)
            for r in rows:
                if r.get("cuota") is not None and r["cuota"] < 0:
                    r["cuota"] = abs(r["cuota"])
        # "Total factura 1.210 … TOTAL A PAGAR 710" (advance deducted, previous balance, tip, part-payment): when the
        # chosen total sits on a payment line and another total candidate equals base + IVA exactly, the latter is the
        # invoice total. Never applied otherwise, so a manipulated total still fails the arithmetic check.
        if total is not None and base is not None and cuota is not None:
            exp = round(base + cuota + (recargo or 0) + (suplidos or 0) - (abs(irpf["importe"]) if irpf and irpf.get("importe") else 0), 2)
            chosen = max(total_c_all, key=lambda x: (x[0], x[1]))
            if abs(total - exp) > 0.02 and PAYMENT_LINE_RE.search(low[chosen[1]]) and not exento_vals:
                alt = [c for c in total_c_all if abs(c[2] - exp) <= 0.02 and not PAYMENT_LINE_RE.search(low[c[1]])]
                if alt:
                    total = max(alt, key=lambda x: (x[0], x[1]))[2]
        # IVA-included receipt read badly ("IMPORTE 3,20 EUR / (IVA 21% incluido 0,56)"): a total candidate T and a
        # printed IVA v at rate r on another line are paired only when v = T × r / (100 + r) to the cent
        if base is None and incl_c and not (cuota is not None and total is not None and rows):
            for sc_, i_t, t_v in sorted(total_c_all, key=lambda x: (-x[0], x[1])):
                hit = next(((r_, v_) for i_v, r_, v_ in incl_c if i_v != i_t and t_v > 0 and
                            abs(t_v * r_ / (100 + r_) - v_) <= 0.011), None)
                if hit:
                    total, ct, cuota = t_v, max(sc_, 0.85), hit[1]
                    base, cb = round(t_v - hit[1], 2), 0.6
                    rows = [{"tipo": hit[0], "base": base, "cuota": cuota}]
                    derived.add("base_imponible")
                    break
        # IVA-included total with a printed rate and no breakdown: base = total / (1 + rate)
        if total is not None and base is None and cuota is None and not rows and iva_incl_rate in (4.0, 10.0, 21.0):
            base = round(total / (1 + iva_incl_rate / 100), 2)
            cuota = round(total - base, 2)
            rows = [{"tipo": iva_incl_rate, "base": base, "cuota": cuota}]
            cb = 0.6
            derived.update({"base_imponible", "cuota_iva"})
        # exempt / not-subject amounts printed apart from the taxed base
        if exento_vals and base is not None and total is not None:
            ex = round(sum(exento_vals), 2)
            q = cuota if cuota is not None else sum(r.get("cuota") or 0 for r in rows)
            irpf_x = irpf["importe"] if irpf else 0.0
            if abs(base + ex + q + (recargo or 0) - irpf_x - total) <= 0.02 and abs(base + q - total) > 0.02:
                if rows and not any(r["tipo"] == 0 for r in rows) and len(rows) == 1 and rows[0].get("base") is None:
                    rows[0]["base"] = base
                rows = rows + [{"tipo": 0.0, "base": ex, "cuota": 0.0}]
                base = round(base + ex, 2)
        # whole invoice exempt ("operación exenta de IVA") with only a total printed
        if total is not None and base is None and cuota is None and not rows and exento_txt:
            # exempt services often still carry IRPF: total = base − IRPF (+ suplidos)
            base = round(total + (abs(irpf["importe"]) if irpf and irpf.get("importe") else 0.0) - (suplidos or 0.0), 2)
            cuota, cb = 0.0, 0.6
            rows = [{"tipo": 0.0, "base": base, "cuota": 0.0}]
            derived.add("base_imponible")
        # derive missing pieces
        irpf_amt = irpf["importe"] if irpf else 0.0
        rec_amt = round((recargo or 0.0) + (suplidos or 0.0), 2)  # both add to the total outside IVA
        sign = -1 if (total is not None and total < 0) or (base is not None and base < 0) else 1
        if irpf and sign < 0:
            irpf["importe"] = -abs(irpf["importe"])
            irpf_amt = irpf["importe"]
        if recargo and sign < 0 and recargo > 0:  # credit note: the recargo is negative like base and IVA
            recargo = -recargo
            rec_amt = round(recargo + (suplidos or 0.0), 2)
        cc = 0.9 if cuota is not None else 0.0
        if cuota is None and base is not None and total is not None:
            cuota = round(total - base - rec_amt + irpf_amt, 2)
            cc = 0.6
            derived.add("cuota_iva")
            if not rows and abs(base) > 0:
                rate = round(cuota / base * 100)
                if rate in (0, 4, 10, 21) and abs(base * rate / 100 - cuota) <= 0.05:
                    rows = [{"tipo": float(rate), "base": base, "cuota": cuota}]
        if base is None and total is not None and cuota is not None:
            base = round(total - cuota - rec_amt + irpf_amt, 2)
            cb = 0.6
            derived.add("base_imponible")
        if total is None and base is not None and cuota is not None:
            total = round(base + cuota + rec_amt - irpf_amt, 2)
            ct = 0.5
            derived.add("total")
        if len(rows) == 1 and rows[0].get("base") is None:
            rows[0]["base"] = base
        if not rows and base is not None and cuota is not None:
            rate = round(cuota / base * 100) if base else 0
            rows = [{"tipo": float(rate), "base": base, "cuota": cuota}]
        if irpf and irpf.get("tipo") is None and base:
            r = round(abs(irpf["importe"]) / abs(base) * 100)
            irpf["tipo"] = float(r)
        for r in rows:
            r["tipo"] = float(r["tipo"])
            r.pop("recargo", None)
        values.update({
            "base_imponible": base, "cuota_iva": cuota, "total": total,
            "desglose_iva": [r for r in rows if r.get("base") is not None or r.get("cuota") is not None],
            "recargo_equivalencia": round(recargo, 2) if recargo is not None else 0.0,
            "suplidos": round(suplidos, 2) if suplidos else 0.0,
            "retencion_irpf": irpf,
        })
        conf.update({"base_imponible": cb, "cuota_iva": cc, "total": ct})
        values["_deducidos"] = sorted(derived)
        return {"values": values, "conf": conf}

    @staticmethod
    def _sentence_amounts(ln: str, lw: str, acc: dict) -> None:
        pat = {
            "base": r"base imponible de\s*([\d\.\,\-]+)",
            "iva": r"iva (?:al [\d,\.]+% )?de\s*([\d\.\,\-]+)",
            "irpf": r"irpf del [\d,\.]+% por\s*([\d\.\,\-]+)",
            "re": r"recargo de equivalencia de\s*([\d\.\,\-]+)",
            "total": r"importe total:?\s*([\d\.\,\-]+)",
        }
        from .parse import parse_amount
        for k, rx in pat.items():
            m = re.search(rx, lw)
            if m:
                v = parse_amount(m.group(1).rstrip(".,"))
                if v is not None:
                    acc[k] = v
        m = re.search(r"iva al ([\d,\.]+)%", lw)
        if m:
            acc["iva_tipo"] = float(m.group(1).replace(",", "."))
        m = re.search(r"irpf del ([\d,\.]+)%", lw)
        if m:
            acc["irpf_tipo"] = float(m.group(1).replace(",", "."))
        if "irpf" in acc:
            acc["irpf"] = abs(acc["irpf"])
