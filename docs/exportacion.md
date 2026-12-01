# Exportación CSV / JSON para la gestoría

`facturalocal exportar` y `GET /v1/exportar.csv` producen un CSV pensado para abrirse en Excel
o importarse en el programa contable de la gestoría.

- Separador `;`, fin de línea `CRLF`, UTF-8 **con BOM** (Excel en español lo abre bien).
- Decimales con coma por defecto (`--decimal punto` / `?decimal=punto` para punto).
- Por defecto solo exporta documentos **OK** y **corregidos**; los que están en revisión
  se añaden con `--incluir-revision`. Los descartados nunca se exportan.
- Fechas ISO `AAAA-MM-DD`. Filtros `--desde` / `--hasta` sobre la fecha de la factura.

## Columnas

| columna | contenido | uso típico en contabilidad |
|---|---|---|
| `id` | id interno del registro | trazabilidad |
| `estado` | `ok`, `corregido`, `revision` | |
| `fecha` | fecha de expedición | fecha del asiento / libro registro |
| `numero` | número de factura tal como aparece | nº factura proveedor / serie-número |
| `tipo_documento` | `factura`, `factura_simplificada`, `rectificativa` | tipo de factura (rectificativa = abono) |
| `direccion` | `gasto` o `ingreso` | libro de facturas recibidas / emitidas |
| `emisor_nif`, `emisor_nombre` | proveedor (en gastos) o tu empresa (en ingresos) | NIF y razón social del tercero |
| `receptor_nif`, `receptor_nombre` | cliente | |
| `base_imponible` | suma de bases | base total |
| `base_21`, `cuota_21` | base y cuota al 21 % | IVA soportado/repercutido general |
| `base_10`, `cuota_10` | base y cuota al 10 % | tipo reducido |
| `base_4`, `cuota_4` | base y cuota al 4 % | superreducido |
| `base_0` | base exenta / no sujeta / ISP | operaciones exentas |
| `base_otros`, `cuota_otros` | otros tipos (5 %, 2 %, 7,5 % de periodos transitorios) | |
| `cuota_iva` | suma de cuotas de IVA | |
| `recargo_equivalencia` | suma del recargo | comercio minorista en RE |
| `tipo_irpf`, `retencion_irpf` | % y importe retenido (positivo) | retenciones (modelo 111/115, lo decide el gestor) |
| `total` | importe a pagar/cobrar | importe total del asiento |
| `categoria` | categoría de gasto (ver tabla) | |
| `cuenta_pgc` | cuenta PGC orientativa (600, 621, 622, …) | **sugerencia**: el gestor decide |
| `confianza` | 0–1 | |
| `requiere_revision`, `motivos` | `si/no` y reglas fallidas separadas por `|` | |
| `archivo`, `sha256` | archivo original y huella | auditoría / adjuntar PDF |

### Mapeo orientativo a programas habituales

Los nombres de columnas de cada programa cambian según versión; lo habitual es:

| programa (importación de facturas recibidas) | columnas FacturaLocal |
|---|---|
| Fecha / Fecha expedición | `fecha` |
| Nº factura | `numero` |
| NIF proveedor / Razón social | `emisor_nif` / `emisor_nombre` |
| Base imponible / % IVA / Cuota (una fila por tipo) | `base_21`+`cuota_21`, `base_10`+`cuota_10`, `base_4`+`cuota_4` |
| Recargo equivalencia | `recargo_equivalencia` |
| Retención | `retencion_irpf` |
| Total | `total` |
| Cuenta de gasto | `cuenta_pgc` (revisar) |

Para facturas emitidas (`direccion = ingreso`) el tercero es el `receptor_*`.

## Libro registro (recibidas / expedidas)

`facturalocal exportar --formato libro-recibidas` (gastos) o `--formato libro-expedidas` (ingresos);
en la API `GET /v1/exportar/libro-recibidas.csv` y `GET /v1/exportar/libro-expedidas.csv` (mismos
filtros `desde`, `hasta`, `estado`, `decimal`, `incluir_revision`). También en la página local, pestaña *Registro*.

Como se llevan los libros registro de IVA: **una fila por tipo de IVA** de cada factura, ordenadas por
fecha, con ejercicio y trimestre. La estructura está inspirada en los libros registro de la AEAT pero
**no es un fichero oficial de importación**: es una base para que la gestoría la revise o la adapte a
su programa. Estimación, confírmalo con tu gestor.

| columna | contenido |
|---|---|
| `ejercicio`, `periodo` | año y trimestre (`1T`–`4T`) según la fecha de expedición |
| `fecha_expedicion` | fecha de la factura |
| `serie_numero` | número tal como aparece |
| `tipo_factura` | `completa`, `simplificada`, `rectificativa` |
| `nif_pais`, `nif_tercero`, `nombre_tercero` | proveedor (recibidas) o cliente (expedidas); país `ES` o el prefijo del VAT UE |
| `base_imponible`, `tipo_iva`, `cuota_iva` | de esa fila (tipo) |
| `tipo_recargo`, `cuota_recargo` | recargo de equivalencia repartido por tipo con los porcentajes generales (5,2 / 1,4 / 0,5) si cuadra con el total impreso; si no, el total va en la primera fila sin porcentaje |
| `retencion_irpf`, `total_factura` | importes de toda la factura, **solo en la primera fila** (así las sumas de columna son correctas) |
| `categoria`, `cuenta_pgc` | categoría y cuenta orientativa |
| `estado`, `id_registro` | trazabilidad con el registro local |

## Proveedores y clientes (alta de terceros)

`facturalocal exportar --formato terceros` / `GET /v1/exportar/terceros.csv`: una fila por proveedor
o cliente con `tipo`, `nif`, `nif_pais`, `nombre`, `facturas`, `total`, `categoria_habitual` y
`cuenta_grupo` (400 proveedores / 430 clientes; el número de subcuenta lo decide la gestoría). Sirve
para dar de alta los terceros en el programa contable antes de importar las facturas. Si corriges el
nombre de un proveedor en la revisión, se recuerda para sus siguientes facturas.

## Plantillas: las columnas que pida tu programa contable

Cada programa de contabilidad importa con sus propias columnas. En vez de prometer un formato
concreto, FacturaLocal exporta con una **plantilla JSON** que la gestoría ajusta una vez:

```bash
facturalocal exportar --plantilla export/plantillas/recibidas_generica.json --salida para_mi_programa.csv
```

API: `POST /v1/exportar/plantilla.csv` con la plantilla en el cuerpo (mismos filtros por query).

| clave | valores |
|---|---|
| `filas` | `factura` (una fila por factura, columnas del CSV estándar) o `tipo_iva` (una fila por tipo, columnas del libro registro) |
| `libro` | opcional: `recibidas` o `expedidas` para filtrar gastos o ingresos |
| `separador`, `decimal` | `;` / `,` / `\t` …; `coma` o `punto` |
| `formato_fecha` | formato `strftime`, p. ej. `%d/%m/%Y` |
| `cabecera`, `bom` | `true` / `false` |
| `columnas` | lista ordenada de `{"nombre": "...", "campo": "<columna>"}` o `{"nombre": "...", "valor": "texto fijo"}` |

Ejemplos: `export/plantillas/recibidas_generica.json` (libro de recibidas, una fila por tipo,
con cuenta de proveedor fija 400) y `export/plantillas/excel_simple.json`. Un campo desconocido da
un error con la lista de campos válidos.

## JSON

`facturalocal exportar --formato json` / `GET /v1/exportar.json`:

```json
{"documentos": [{"id": 1, "estado": "ok", "archivo": "f.pdf", "sha256": "…",
                 "factura": { …mismo objeto que devuelve la API, con correcciones aplicadas… }}],
 "aviso": "Estimación, confírmalo con tu gestor."}
```

## Categorías

| categoria | cuenta PGC orientativa |
|---|---|
| compras_mercaderias | 600 |
| alquiler | 621 |
| reparaciones_mantenimiento | 622 |
| servicios_profesionales | 623 |
| transporte_mensajeria | 624 |
| seguros | 625 |
| servicios_bancarios | 626 |
| publicidad_marketing | 627 |
| suministros | 628 |
| telefonia_internet, combustible_vehiculo, software_suscripciones, material_oficina, viajes_dietas, formacion, otros_gastos | 629 |
| equipos_informaticos | 217 (posible inmovilizado) |
| tributos_tasas | 631 |
| ingreso | 705 |

Estimación, confírmalo con tu gestor.
