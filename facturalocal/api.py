"""Local REST API (FastAPI). Bind to 127.0.0.1 only — see `facturalocal servir`."""
from __future__ import annotations

import hmac
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from . import __version__
from .classify import CATEGORIAS
from .clientes import ClienteError, alta, config_for, lista
from .config import Config
from .export import to_csv, to_json, to_libro_csv
from .ingest import SUPPORTED, IngestError
from .qr import available as qr_available
from .service import Service

MAX_UPLOAD = 25 * 1024 * 1024
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def _host_only(h: str) -> str:
    h = h.strip().lower()
    if h.startswith("["):
        return h[1:h.find("]")] if "]" in h else h
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


class TextoIn(BaseModel):
    texto: str = Field(..., min_length=1, max_length=200_000, description="Texto del documento (p. ej. ya extraído por tu app)")
    nombre: str = Field("texto.txt", max_length=255)
    guardar: bool = True


class ClienteIn(BaseModel):
    cliente: str = Field(..., description="identificador corto: minúsculas, números, - o _", examples=["fontaneria-pons"])
    nombre: str = Field(..., max_length=200)
    nifs: list[str] = Field(default_factory=list, description="NIF/CIF del cliente (para distinguir ingresos y gastos)")


class CorreccionIn(BaseModel):
    campos: dict = Field(..., description="Campos a corregir, p. ej. {\"total\": 121.0, \"emisor.nif\": \"B12345674\", \"categoria\": \"suministros\"}")
    aprobar: bool = True


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or Config.from_env()
    svc = Service(cfg)
    app = FastAPI(title="FacturaLocal API", version=__version__,
                  description="Extracción local de facturas españolas. Todo se procesa en este equipo. "
                              "Estimación, confírmalo con tu gestor.")
    app.state.svc = svc
    servicios: dict[str, Service] = {}

    @app.middleware("http")
    async def solo_local(request, call_next):
        """Only this computer may talk to the API, also from a browser: the Host must be loopback (blocks
        DNS rebinding) and a browser Origin, if sent, must be loopback too (blocks other websites posting
        to 127.0.0.1). Programs (curl, Python, an accounting app) send no Origin and are unaffected."""
        if _host_only(request.headers.get("host", "")) not in LOOPBACK:
            return PlainTextResponse("Host no permitido: usa http://127.0.0.1", status_code=403)
        origin = request.headers.get("origin")
        if origin is not None and (urlsplit(origin).hostname or "") not in LOOPBACK:
            return PlainTextResponse("Origen no permitido", status_code=403)
        return await call_next(request)

    def svc_dep(x_cliente: str | None = Header(default=None, description="cliente (gestorías con varios clientes)"),
                cliente: str | None = Query(default=None, description="cliente; alternativa a la cabecera X-Cliente")) -> Service:
        slug = x_cliente or cliente
        if not slug:
            return svc
        if slug not in servicios:
            try:
                servicios[slug] = Service(config_for(cfg, slug))
            except ClienteError as e:
                raise HTTPException(404, str(e)) from e
        return servicios[slug]

    def auth(x_api_key: str | None = Header(default=None), key: str | None = Query(default=None, include_in_schema=False)):
        given = x_api_key or key  # ?key= only so download links from the local page work
        if cfg.api_key and not (given and hmac.compare_digest(given, cfg.api_key)):
            raise HTTPException(status_code=401, detail="X-Api-Key incorrecta o ausente")

    def public(d: dict, incluir_texto: bool = False) -> dict:
        if not incluir_texto:
            d = {k: v for k, v in d.items() if k != "texto_extraido"}
        return d

    @app.get("/v1/salud")
    def salud(svc: Service = Depends(svc_dep)):
        return {"estado": "ok", "version": __version__, "modo": svc.cfg.modo, "nivel": svc.cfg.nivel_info or None,
                "segundo_lector": svc.cfg.segundo_lector or None, "llm": svc.pipeline.llm_status(), "clientes": len(lista(cfg)), "qr_verifactu": qr_available(),
                "formatos": sorted(SUPPORTED), "documentos": svc.store.stats()}

    @app.get("/v1/clientes", dependencies=[Depends(auth)])
    def clientes():
        """Clientes dados de alta (cada uno con su registro y sus NIF)."""
        return lista(cfg)

    @app.post("/v1/clientes", dependencies=[Depends(auth)])
    def clientes_alta(body: ClienteIn):
        try:
            return alta(cfg, body.cliente, body.nombre, body.nifs)
        except ClienteError as e:
            raise HTTPException(422, str(e)) from e

    @app.get("/v1/categorias")
    def categorias():
        from .classify import CUENTA_PGC
        return [{"categoria": c, "cuenta_pgc_sugerida": CUENTA_PGC[c]} for c in [*CATEGORIAS, "ingreso"]]

    @app.post("/v1/documentos", dependencies=[Depends(auth)])
    async def subir(archivo: UploadFile = File(...), guardar: bool = Query(True), incluir_texto: bool = Query(False),
                    dividir: bool = Query(False, description="PDF con varias facturas (lote escaneado): una entrada por factura; "
                                                              "la respuesta pasa a ser {documentos: [...]}"), svc: Service = Depends(svc_dep)):
        data = await archivo.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "archivo demasiado grande (máx. 25 MB)")
        if not data:
            raise HTTPException(400, "archivo vacío")
        try:
            outs = svc.process_any(data, archivo.filename or "documento", guardar, dividir)
            if dividir or len(outs) != 1:  # batch PDF or e-mail with several attachments
                return {"documentos": [public(o, incluir_texto) for o in outs]}
            out = outs[0]
        except IngestError as e:
            raise HTTPException(422, str(e)) from e
        return public(out, incluir_texto)

    @app.post("/v1/texto", dependencies=[Depends(auth)])
    def texto(body: TextoIn, incluir_texto: bool = Query(False), svc: Service = Depends(svc_dep)):
        if not body.texto.strip():
            raise HTTPException(400, "texto vacío")
        return public(svc.process_text(body.texto, body.nombre, body.guardar), incluir_texto)

    @app.get("/v1/documentos", dependencies=[Depends(auth)])
    def listar(estado: str | None = None, desde: str | None = None, hasta: str | None = None, limite: int = 500, svc: Service = Depends(svc_dep)):
        return svc.store.list(estado, desde, hasta, limit=min(limite, 10000))

    @app.get("/v1/documentos/{doc_id}", dependencies=[Depends(auth)])
    def obtener(doc_id: int, svc: Service = Depends(svc_dep)):
        d = svc.store.get(doc_id)
        if not d:
            raise HTTPException(404, "documento no encontrado")
        return d

    @app.get("/v1/documentos/{doc_id}/original", dependencies=[Depends(auth)])
    def original(doc_id: int, svc: Service = Depends(svc_dep)):
        """El archivo original (PDF / imagen / texto) guardado en este equipo, para compararlo al revisar."""
        d = svc.store.get(doc_id)
        p = svc.original_path(d) if d else None
        if not p:
            raise HTTPException(404, "original no disponible")
        media = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".tif": "image/tiff", ".tiff": "image/tiff", ".webp": "image/webp"}.get(p.suffix, "text/plain; charset=utf-8")
        return FileResponse(p, media_type=media, headers={"Content-Disposition": "inline"})

    @app.get("/v1/revision", dependencies=[Depends(auth)])
    def revision(svc: Service = Depends(svc_dep)):
        return [{"id": d["id"], "archivo": d["archivo"], "motivos": d["resultado"].get("motivos_revision"),
                 "confianza": d["resultado"].get("confianza"), "emisor": d["resultado"].get("emisor"),
                 "numero": d["resultado"].get("numero"), "total": d["resultado"].get("total")}
                for d in svc.store.list("revision")]

    @app.post("/v1/documentos/{doc_id}/correccion", dependencies=[Depends(auth)])
    def corregir(doc_id: int, body: CorreccionIn, svc: Service = Depends(svc_dep)):
        if "categoria" in body.campos and body.campos["categoria"] not in [*CATEGORIAS, "ingreso"]:
            raise HTTPException(422, f"categoría desconocida: {body.campos['categoria']}")
        try:
            d = svc.store.correct(doc_id, body.campos, body.aprobar)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        if not d:
            raise HTTPException(404, "documento no encontrado")
        return d

    @app.get("/v1/resumen", dependencies=[Depends(auth)])
    def resumen_periodo(desde: str | None = None, hasta: str | None = None, svc: Service = Depends(svc_dep)):
        from .resumen import resumen
        return resumen(svc.store.list(None, desde, hasta, solo_facturas=True))

    @app.get("/v1/piloto", dependencies=[Depends(auth)])
    def piloto(desde: str | None = None, hasta: str | None = None, svc: Service = Depends(svc_dep)):
        """Informe del piloto: revisión y auditoría por muestreo sobre los documentos de este equipo."""
        from .piloto import informe
        return informe(svc.store.list(None, desde, hasta))

    @app.get("/v1/piloto/muestra", dependencies=[Depends(auth)])
    def piloto_muestra(n: int = Query(20, ge=1, le=200), semilla: int | None = None, svc: Service = Depends(svc_dep)):
        """Muestra aleatoria de facturas aceptadas automáticamente y aún no auditadas."""
        from .piloto import muestra
        return muestra(svc.store.list(), n, semilla)

    @app.post("/v1/documentos/{doc_id}/verificar", dependencies=[Depends(auth)])
    def verificar(doc_id: int, svc: Service = Depends(svc_dep)):
        """Marca un documento auditado como correcto (sin cambiar su estado)."""
        d = svc.store.correct(doc_id, {"verificado": True}, aprobar=False)
        if not d:
            raise HTTPException(404, "no existe")
        return d

    @app.get("/v1/exportar.csv", dependencies=[Depends(auth)])
    def exportar_csv(estado: str | None = None, desde: str | None = None, hasta: str | None = None,
                     decimal: str = Query("coma", pattern="^(coma|punto)$"), incluir_revision: bool = False, svc: Service = Depends(svc_dep)):
        docs = _export_docs(svc, estado, desde, hasta, incluir_revision)
        return Response(to_csv(docs, decimal_comma=(decimal == "coma")), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="facturas.csv"'})

    @app.get("/v1/exportar/libro-{libro}.csv", dependencies=[Depends(auth)])
    def exportar_libro(libro: str, estado: str | None = None, desde: str | None = None, hasta: str | None = None,
                       decimal: str = Query("coma", pattern="^(coma|punto)$"), incluir_revision: bool = False, svc: Service = Depends(svc_dep)):
        if libro not in ("recibidas", "expedidas"):
            raise HTTPException(404, "libro debe ser 'recibidas' o 'expedidas'")
        docs = _export_docs(svc, estado, desde, hasta, incluir_revision)
        return Response(to_libro_csv(docs, libro, decimal_comma=(decimal == "coma")), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="libro-{libro}.csv"'})

    @app.post("/v1/exportar/plantilla.csv", dependencies=[Depends(auth)])
    def exportar_plantilla(plantilla: dict, estado: str | None = None, desde: str | None = None, hasta: str | None = None,
                           incluir_revision: bool = False, svc: Service = Depends(svc_dep)):
        """Exporta con las columnas de tu programa contable: envía la plantilla JSON en el cuerpo (ver export/plantillas/)."""
        from .export import PlantillaError, to_template
        try:
            data = to_template(_export_docs(svc, estado, desde, hasta, incluir_revision), plantilla)
        except PlantillaError as e:
            raise HTTPException(422, str(e)) from e
        return Response(data, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="exportacion.csv"'})

    @app.get("/v1/exportar/terceros.csv", dependencies=[Depends(auth)])
    def exportar_terceros(desde: str | None = None, hasta: str | None = None, decimal: str = Query("coma", pattern="^(coma|punto)$"),
                          incluir_revision: bool = False, svc: Service = Depends(svc_dep)):
        """Proveedores y clientes (NIF, nombre, nº de facturas, categoría habitual) para darlos de alta en el programa contable."""
        from .export import to_terceros_csv
        docs = _export_docs(svc, None, desde, hasta, incluir_revision)
        return Response(to_terceros_csv(docs, decimal_comma=(decimal == "coma")), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="terceros.csv"'})

    @app.get("/v1/exportar.json", dependencies=[Depends(auth)])
    def exportar_json(estado: str | None = None, desde: str | None = None, hasta: str | None = None,
                      incluir_revision: bool = False, svc: Service = Depends(svc_dep)):
        return Response(to_json(_export_docs(svc, estado, desde, hasta, incluir_revision)), media_type="application/json")

    @app.get("/", response_class=HTMLResponse)
    def inicio():
        return HTML_HOME

    @app.get("/robots.txt", response_class=PlainTextResponse)
    def robots():
        return "User-agent: *\nDisallow: /\n"

    return app


def _export_docs(svc, estado, desde, hasta, incluir_revision):
    docs = svc.store.list(estado, desde, hasta, solo_facturas=True)
    docs = [d for d in docs if d["estado"] != "descartado"]
    if not incluir_revision and not estado:
        docs = [d for d in docs if d["estado"] in ("ok", "corregido")]
    return docs


HTML_HOME = r"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>FacturaLocal</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:system-ui,sans-serif;max-width:1100px;margin:1.5rem auto;padding:0 1rem;color:#1d2433}
h1{margin:.2rem 0}small{color:#667}nav button{margin-right:.4rem;padding:.4rem .9rem;border:1px solid #ccd;background:#f6f7fb;border-radius:6px;cursor:pointer}
nav button.on{background:#1d4ed8;color:#fff;border-color:#1d4ed8}.drop{border:2px dashed #99a;padding:1.6rem;text-align:center;border-radius:10px;margin:1rem 0}
.drop.over{background:#eef3ff}table{border-collapse:collapse;width:100%;margin-top:.6rem}td,th{border-bottom:1px solid #e3e5ec;padding:.35rem .45rem;font-size:.88rem;text-align:left;vertical-align:top}
th{background:#f6f7fb}.ok{color:#15803d;font-weight:600}.rev{color:#b45309;font-weight:600}.no{color:#667}.num{text-align:right;font-variant-numeric:tabular-nums}
.card{border:1px solid #e3e5ec;border-radius:10px;padding:.8rem 1rem;margin:.7rem 0}.card .why{color:#b45309;margin:.3rem 0}.card input,.card select{font-size:.85rem;padding:.15rem .3rem;width:9.5rem}
.card label{display:inline-block;margin:.2rem .6rem .2rem 0;font-size:.8rem;color:#445}.btn{padding:.3rem .7rem;border-radius:6px;border:1px solid #ccd;cursor:pointer;background:#fff}
.btn.p{background:#15803d;color:#fff;border-color:#15803d}.btn.d{color:#b91c1c}.hide{display:none}
</style></head><body>
<h1>FacturaLocal</h1><small>Lectura de facturas en este ordenador. Nada sale de tu equipo. Estimación, confírmalo con tu gestor.</small>
<div id="nivel" style="font-size:.85rem;color:#445;margin-top:.3rem"></div>
<nav style="margin:1rem 0"><button data-t="subir" class="on">Subir</button><button data-t="revision">Revisión <span id="nrev"></span></button><button data-t="registro">Registro</button><button data-t="piloto">Piloto</button>
<select id="cli" title="Cliente (gestorías)" style="margin-left:1rem;padding:.35rem"><option value="">Registro principal</option></select></nav>
<section id="subir"><div class="drop" id="drop"><input type="file" id="f" multiple accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.webp,.txt,.eml,.xml,.xsig">
<p>Arrastra aquí PDF, fotos de tickets, .txt o correos guardados (.eml) (o elígelos)</p>
<label style="font-size:.85rem"><input type="checkbox" id="div"> El PDF es un lote escaneado con varias facturas: sepáralas</label></div>
<table id="t"><thead><tr><th>Archivo</th><th>Emisor</th><th>NIF</th><th>Nº</th><th>Fecha</th><th class="num">Base</th><th class="num">IVA</th><th class="num">Total</th><th>Categoría</th><th>Estado</th></tr></thead><tbody></tbody></table></section>
<section id="revision" class="hide"><div id="cards"></div></section>
<section id="registro" class="hide"><p>Periodo: <select id="per"><option value="">Todo</option></select>
 <span id="resu" style="color:#445;margin-left:.6rem"></span></p><p><a id="csv" href="/v1/exportar.csv">Descargar CSV para la gestoría</a> · <a id="js" href="/v1/exportar.json">JSON</a> · <a id="lr" href="/v1/exportar/libro-recibidas.csv">Libro de recibidas</a> · <a id="le" href="/v1/exportar/libro-expedidas.csv">Libro de expedidas</a> · <a id="te" href="/v1/exportar/terceros.csv">Proveedores y clientes</a> · <a href="/docs">API</a></p>
<table id="reg"><thead><tr><th>#</th><th>Estado</th><th>Fecha</th><th>Nº</th><th>Dir.</th><th>Emisor</th><th class="num">Base</th><th class="num">IVA</th><th class="num">Total</th><th>Categoría</th><th>Archivo</th></tr></thead><tbody></tbody></table></section>
<section id="piloto" class="hide"><p>Mide cuánto acierta con <b>tus</b> facturas: compara cada factura de la muestra con su original
y márcala como correcta o corrige lo que esté mal. Las aceptadas sin revisión son el riesgo real.</p>
<pre id="pinf" style="background:#f6f7fb;padding:.7rem;border-radius:8px;white-space:pre-wrap"></pre>
<button class="btn" id="pmues">Sacar muestra de 20 para auditar</button><div id="pcards"></div></section>
<script>
const key = new URLSearchParams(location.search).get('key');
const H = key ? {'X-Api-Key': key} : {};
const LINKS = {csv: '/v1/exportar.csv', js: '/v1/exportar.json', lr: '/v1/exportar/libro-recibidas.csv', le: '/v1/exportar/libro-expedidas.csv', te: '/v1/exportar/terceros.csv'};
function periodo(){ const v = (document.getElementById('per') || {}).value || ''; if (!v) return {};
  const [y, t] = v.split('-'); const m0 = (Number(t) - 1) * 3 + 1, m1 = m0 + 2, last = new Date(Number(y), m1, 0).getDate();
  return {desde: `${y}-${String(m0).padStart(2, '0')}-01`, hasta: `${y}-${String(m1).padStart(2, '0')}-${last}`}; }
(() => { const sel = document.getElementById('per'); const y = new Date().getFullYear();
  for (const yy of [y, y - 1]) for (const t of [4, 3, 2, 1]) { const o = el('option', t + 'T ' + yy); o.value = yy + '-' + t; sel.appendChild(o); }
  sel.onchange = () => { setLinks(); loadReg(); }; })();
function setLinks(){ const q = new URLSearchParams(); if (key) q.set('key', key); if (H['X-Cliente']) q.set('cliente', H['X-Cliente']);
  for (const [k, v] of Object.entries(periodo())) q.set(k, v);
  for (const [id, u] of Object.entries(LINKS)) document.getElementById(id).href = u + (q.toString() ? '?' + q : ''); }
const MOT = {cuadre_total: 'Base + IVA no cuadra con el total', cuota_por_tipo: 'La cuota no corresponde al tipo de IVA',
  suma_bases: 'Las bases no suman la base total', tipo_iva: 'Tipo de IVA poco habitual', fecha: 'Fecha dudosa',
  nif_emisor: 'NIF del emisor no válido', nif_receptor: 'NIF del cliente no válido', numero: 'Falta el número de factura',
  signo: 'Signos de los importes incoherentes', duplicado: 'Posible duplicado', qr_fiscal: 'El QR fiscal no coincide',
  varias_facturas: 'Varias facturas en un mismo PDF', importe_deducido: 'Importe calculado, no impreso',
  discrepancia_modelo: 'Reglas y modelo no coinciden', rol_contradictorio: '¿Emisor y cliente intercambiados?', ocr_discrepante: 'Las dos lecturas OCR no coinciden', segundo_lector: 'Un segundo modelo lee otro dato',
  parece_factura: 'Descartado, pero parece una factura', deteccion_dudosa: '¿Es una factura?',
  confianza_global_baja: 'Confianza baja', impuesto_no_iva: 'Impuestos que no son IVA (IGIC/IPSI)', pdf_xml_distintos: 'El PDF y su XML no coinciden', descuadre: 'Base + IVA no cuadra con el total'};
const CAMPO = {'emisor.nif': 'NIF emisor', 'emisor.nombre': 'Emisor', 'receptor.nif': 'NIF cliente', numero: 'Número', fecha: 'Fecha',
  base_imponible: 'Base', cuota_iva: 'IVA', total: 'Total', categoria: 'Categoría', direccion: 'Ingreso/gasto'};
const TIPO = {no_factura: 'Documento que no es factura'};
const motivo = m => m.startsWith('baja_confianza:') ? 'Dudoso: ' + (CAMPO[m.slice(15)] || m.slice(15)).toLowerCase() : (MOT[m] || m);
const numES = s => { s = String(s).trim(); return Number(s.includes(',') ? s.replace(/\./g, '').replace(',', '.') : s); };
const eur = v => v == null ? '' : Number(v).toLocaleString('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2});
function el(tag, txt, cls){ const e = document.createElement(tag); if (txt != null) e.textContent = txt; if (cls) e.className = cls; return e; }
function row(tb, cells){ const tr = document.createElement('tr'); for (const [v, c] of cells) tr.appendChild(el('td', v, c)); tb.appendChild(tr); }
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  document.querySelectorAll('nav button').forEach(x => x.classList.toggle('on', x === b));
  for (const s of ['subir', 'revision', 'registro', 'piloto']) document.getElementById(s).classList.toggle('hide', s !== b.dataset.t);
  if (b.dataset.t === 'revision') loadRev(); if (b.dataset.t === 'registro') loadReg(); if (b.dataset.t === 'piloto') loadPil();
});
async function subir(files){
  for (const file of files) {
    const fd = new FormData(); fd.append('archivo', file);
    const div = document.getElementById('div').checked;
    const r = await fetch('/v1/documentos' + (div ? '?dividir=true' : ''), {method: 'POST', body: fd, headers: H});
    const j = await r.json(); const tb = document.querySelector('#t tbody');
    if (!r.ok) { row(tb, [[file.name], ['Error: ' + (j.detail || r.status), 'rev']]); continue; }
    for (const d of (j.documentos || [j])) { const x = d.resultado || {};
      const st = !x.es_factura ? (x.requiere_revision ? ['No es factura — revisar: ' + (x.motivos_revision || []).map(motivo).join(' · '), 'rev'] : ['No es factura', 'no']) : x.requiere_revision ? ['Revisar: ' + (x.motivos_revision || []).map(motivo).join(' · '), 'rev'] : ['OK', 'ok'];
      row(tb, [[d.archivo || file.name], [(x.emisor || {}).nombre], [(x.emisor || {}).nif], [x.numero], [x.fecha], [eur(x.base_imponible), 'num'],
               [eur(x.cuota_iva), 'num'], [eur(x.total), 'num'], [x.categoria], st]); }
  }
  countRev();
}
document.getElementById('f').onchange = e => subir(e.target.files);
const drop = document.getElementById('drop');
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); subir(e.dataTransfer.files); };
let CATS = [];
async function countRev(){ const r = await fetch('/v1/revision', {headers: H}); if (r.ok) { const n = (await r.json()).length; document.getElementById('nrev').textContent = n ? '(' + n + ')' : ''; } }
async function loadRev(){
  if (!CATS.length) CATS = (await (await fetch('/v1/categorias')).json()).map(c => c.categoria);
  const box = document.getElementById('cards'); box.replaceChildren();
  const items = await (await fetch('/v1/revision', {headers: H})).json();
  if (!items.length) box.appendChild(el('p', 'No hay documentos pendientes de revisión.'));
  for (const it of items) {
    const d = await (await fetch('/v1/documentos/' + it.id, {headers: H})).json(); const x = d.resultado;
    const c = el('div', null, 'card');
    c.appendChild(el('b', '#' + d.id + '  ' + (d.archivo || '')));
    c.appendChild(origLink(d));
    for (const v of (x.validaciones || []).filter(v => v.ok === false)) c.appendChild(el('div', '• ' + (MOT[v.regla] || v.regla) + ' — ' + v.detalle, 'why'));
    const vistos = new Set((x.validaciones || []).filter(v => v.ok === false).map(v => v.regla));
    for (const m of (x.motivos_revision || []).filter(m => !vistos.has(m))) c.appendChild(el('div', '• ' + motivo(m), 'why'));
    const sug = !x.es_factura && x.sugerencia_factura ? x.sugerencia_factura : null, src = sug || x;
    if (sug) c.appendChild(el('div', 'Se descartó como «no es factura», pero tiene NIF, número e importes que cuadran. Si es una factura, revisa los datos y pulsa «Es una factura: guardar»; si no, «Descartar».', 'why'));
    const fields = [['emisor.nombre', (src.emisor || {}).nombre], ['emisor.nif', (src.emisor || {}).nif], ['numero', src.numero], ['fecha', src.fecha],
                    ['base_imponible', src.base_imponible], ['cuota_iva', src.cuota_iva], ['total', src.total]];
    const inputs = {};
    for (const [k, v] of fields) { const l = el('label', (CAMPO[k] || k) + ' '); const i = document.createElement('input'); i.value = v ?? ''; inputs[k] = [i, v]; l.appendChild(i); c.appendChild(l); }
    for (const m of (x.motivos_revision || [])) { const f = m.startsWith('baja_confianza:') ? m.slice(15) : m === 'numero' ? 'numero' : null;
      if (f && inputs[f]) { inputs[f][0].style.background = '#fff3cd'; inputs[f][0].title = 'Dato dudoso: compáralo con el original'; } }
    const l = el('label', 'categoria '); const sel = document.createElement('select');
    for (const k of CATS) { const o = el('option', k); o.value = k; if (k === src.categoria) o.selected = true; sel.appendChild(o); }
    l.appendChild(sel); c.appendChild(l); c.appendChild(document.createElement('br'));
    const ok = el('button', sug ? 'Es una factura: guardar' : 'Aprobar con estos datos', 'btn p'); const del = el('button', 'Descartar', 'btn d');
    ok.onclick = async () => {
      const campos = {};
      for (const [k, [i, v]] of Object.entries(inputs)) { if (String(i.value) !== String(v ?? '')) campos[k] = ['base_imponible', 'cuota_iva', 'total'].includes(k) ? numES(i.value) : i.value; }
      if (sel.value !== x.categoria) campos.categoria = sel.value;
      if (sug) {  // confirm as an invoice: every field, not only the edited ones (the stored result has them empty)
        for (const [k, [i]] of Object.entries(inputs)) { const t = String(i.value).trim();
          campos[k] = t === '' ? null : (['base_imponible', 'cuota_iva', 'total'].includes(k) ? numES(t) : t); }
        const edited = campos.base_imponible !== sug.base_imponible || campos.cuota_iva !== sug.cuota_iva;
        const dg = sug.desglose_iva || [];
        Object.assign(campos, {es_factura: true, tipo_documento: sug.tipo_documento, direccion: sug.direccion, categoria: sel.value,
          'receptor.nif': (sug.receptor || {}).nif, 'receptor.nombre': (sug.receptor || {}).nombre,
          desglose_iva: !edited ? dg : (dg.length === 1 ? [{tipo: dg[0].tipo, base: campos.base_imponible, cuota: campos.cuota_iva}] : []),
          recargo_equivalencia: sug.recargo_equivalencia, retencion_irpf: sug.retencion_irpf});
      }
      if (!Object.keys(campos).length) campos.nota = 'aprobado sin cambios';
      await fetch('/v1/documentos/' + d.id + '/correccion', {method: 'POST', headers: {...H, 'Content-Type': 'application/json'}, body: JSON.stringify({campos})});
      loadRev(); countRev();
    };
    del.onclick = async () => { await fetch('/v1/documentos/' + d.id + '/correccion', {method: 'POST', headers: {...H, 'Content-Type': 'application/json'}, body: JSON.stringify({campos: {descartar: true}})}); loadRev(); countRev(); };
    c.appendChild(ok); c.appendChild(document.createTextNode(' ')); c.appendChild(del); box.appendChild(c);
  }
}
async function loadReg(){
  const tb = document.querySelector('#reg tbody'); tb.replaceChildren();
  const pq = new URLSearchParams(periodo());
  const docs = await (await fetch('/v1/documentos' + (pq.toString() ? '?' + pq : ''), {headers: H})).json();
  for (const d of docs.reverse()) { const x = d.final || d.resultado;
    // a non-invoice (delivery note, quote…) is not "ok": it is kept only as a record and left out of every total and export
    const nf = d.estado !== 'revision' && x.es_factura === false;
    const est = nf ? 'no es factura' : d.estado;
    row(tb, [[d.id], [est, d.estado === 'revision' ? 'rev' : (nf || d.estado === 'descartado') ? 'no' : 'ok'], [x.fecha], [x.numero], [x.direccion],
             [nf ? ((TIPO[x.tipo_documento] || 'no es factura') + ' · fuera de sumas y exportaciones') : (x.emisor || {}).nombre], [eur(x.base_imponible), 'num'], [eur(x.cuota_iva), 'num'], [eur(x.total), 'num'], [x.categoria], [d.archivo]]);
    if (((x.procesado || {}).original)) { const td = tb.lastChild.lastChild; td.appendChild(origLink(d)); } }
  const r = await (await fetch('/v1/resumen' + (pq.toString() ? '?' + pq : ''), {headers: H})).json();
  const g = r.gastos || {}, i = r.ingresos || {};
  document.getElementById('resu').textContent = `Gastos ${eur(g.total || 0)} € (IVA ${eur(g.iva || 0)}) · Ingresos ${eur(i.total || 0)} € (IVA ${eur(i.iva || 0)})` +
    (r.pendientes_de_revision ? ` · ${r.pendientes_de_revision} pendientes de revisión` : '') + ' · Estimación, confírmalo con tu gestor.';
}
function origLink(d){ const q = new URLSearchParams(); if (key) q.set('key', key); if (H['X-Cliente']) q.set('cliente', H['X-Cliente']);
  const pg = ((((d.resultado || {}).procesado || {}).original) || {}).paginas;
  const a = el('a', '  Ver original' + (pg ? ' (pág. ' + pg + ')' : '')); a.href = '/v1/documentos/' + d.id + '/original' + (q.toString() ? '?' + q : '');
  a.target = '_blank'; a.style.marginLeft = '.6rem'; return a; }
const pct = v => v == null ? '—' : (v * 100).toFixed(1).replace('.', ',') + ' %';
async function loadPil(){
  const r = await (await fetch('/v1/piloto', {headers: H})).json(); const a = r.auditoria;
  const fx = o => Object.entries(o).map(([k, v]) => k + ' ' + v).join(', ') || 'ninguno';
  document.getElementById('pinf').textContent =
    'Facturas: ' + r.facturas + ' · aceptadas automáticamente: ' + r.automaticas + ' (' + pct(r.tasa_automatica) + ')\n' +
    'A revisión: ' + r.enviadas_a_revision + ' · revisadas: ' + r.revisadas + ' · pendientes: ' + r.pendientes_revision + '\n' +
    'Campos corregidos en revisión: ' + fx(r.revision.campos_corregidos) + '\n' +
    (a.auditadas ? 'Auditoría: ' + a.auditadas + ' comprobadas, ' + a.con_error + ' con algún error → error silencioso ' + pct(a.tasa_error_silencioso) +
      ' (95 %: ' + pct(a.intervalo_95[0]) + ' – ' + pct(a.intervalo_95[1]) + ')' + (a.auditadas < 30 ? '  · muestra pequeña' : '')
      : 'Auditoría: aún ninguna. Saca una muestra.');
}
document.getElementById('pmues').onclick = async () => {
  const box = document.getElementById('pcards'); box.replaceChildren();
  const docs = await (await fetch('/v1/piloto/muestra?n=20', {headers: H})).json();
  if (!docs.length) box.appendChild(el('p', 'No quedan facturas aceptadas sin auditar.'));
  for (const d of docs) { const x = d.final; const c = el('div', null, 'card');
    c.appendChild(el('b', '#' + d.id + '  ' + (d.archivo || ''))); c.appendChild(origLink(d));
    c.appendChild(el('div', [(x.emisor || {}).nombre, (x.emisor || {}).nif, 'nº ' + x.numero, x.fecha, 'base ' + eur(x.base_imponible),
      'IVA ' + eur(x.cuota_iva), 'total ' + eur(x.total), x.categoria].join(' · ')));
    const ok = el('button', 'Correcta', 'btn p'); const mal = el('button', 'Tiene un error…', 'btn');
    ok.onclick = async () => { await fetch('/v1/documentos/' + d.id + '/verificar', {method: 'POST', headers: H}); c.remove(); loadPil(); };
    mal.onclick = () => { const k = prompt('Campo a corregir (numero, fecha, total, base_imponible, cuota_iva, emisor.nif, categoria):'); if (!k) return;
      const v = prompt('Valor correcto para ' + k + ':'); if (v == null) return;
      const campos = {}; campos[k] = ['base_imponible', 'cuota_iva', 'total'].includes(k) ? numES(v) : v;
      fetch('/v1/documentos/' + d.id + '/correccion', {method: 'POST', headers: {...H, 'Content-Type': 'application/json'}, body: JSON.stringify({campos})})
        .then(() => { c.remove(); loadPil(); }); };
    c.appendChild(ok); c.appendChild(document.createTextNode(' ')); c.appendChild(mal); box.appendChild(c); }
};
setLinks();
(async () => { const r = await fetch('/v1/clientes', {headers: H}); if (!r.ok) return; const sel = document.getElementById('cli');
  const cs = await r.json(); if (!cs.length) { sel.classList.add('hide'); return; }
  for (const c of cs) { const o = el('option', c.nombre + ' (' + c.cliente + ')'); o.value = c.cliente; sel.appendChild(o); }
  sel.onchange = () => { if (sel.value) H['X-Cliente'] = sel.value; else delete H['X-Cliente']; setLinks(); countRev();
    document.querySelector('#t tbody').replaceChildren(); const on = document.querySelector('nav button.on'); if (on) on.click(); };
})();
countRev();
fetch('/v1/salud').then(r => r.ok ? r.json() : null).then(j => { if (j && j.nivel && j.nivel.linea) document.getElementById('nivel').textContent = j.nivel.linea; });
</script></body></html>"""
