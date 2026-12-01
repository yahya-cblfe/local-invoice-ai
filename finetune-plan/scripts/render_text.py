"""Text layouts. Amounts on the page are locale-formatted; gold stays canonical."""

from __future__ import annotations

import unicodedata
from decimal import Decimal

from scripts.catalog import CATEGORY_PRINT, LABELS
from scripts.invoice_build import Invoice
from scripts.money import currency_amount, format_amount


def _money(value: str, invoice: Invoice) -> str:
    return currency_amount(Decimal(value), invoice.language, invoice.currency)


def _rate(value: str, language: str) -> str:
    """Print a VAT rate. Fractional rates keep the invoice's decimal mark."""
    number = Decimal(value)
    if number == number.to_integral_value():
        return str(int(number))
    text = f"{number:.2f}"
    if language in ("en_GB", "en_IE"):
        return text
    return text.replace(".", ",")


def _category_phrase(invoice: Invoice) -> str:
    return CATEGORY_PRINT[invoice.language][invoice.categoria]


def _email_slug(name: str) -> str:
    decomposed = unicodedata.normalize("NFD", name)
    ascii_name = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    slug = "".join(char.lower() if char.isalnum() else "." for char in ascii_name)
    while ".." in slug:
        slug = slug.replace("..", ".")
    return slug.strip(".") or "facturacion"


def total_token(invoice: Invoice, gold: dict) -> str:
    """The exact total substring the renderer puts in the summary."""
    return _money(gold["total"], invoice)


def _priced_line(invoice: Invoice, line: dict, labels: dict) -> str:
    """Quantity, unit price, optional discount, VAT rate and line base.

    A zero discount is omitted. The Spanish prompt says to emit 0.00 then.
    """
    parts = [
        f"{format_amount(Decimal(line['cantidad']), invoice.language)} x",
        _money(line["precio_unitario"], invoice),
    ]
    if Decimal(line["descuento_pct"]) != 0:
        parts.append(
            f"{labels['disc']} {format_amount(Decimal(line['descuento_pct']), invoice.language)}%"
        )
    parts.append(f"{labels['vat']} {format_amount(Decimal(line['tipo_iva']), invoice.language)}%")
    parts.append(_money(line["base"], invoice))
    return " ".join(parts)


def _party_block(title: str, nombre: str, direccion: str, tax_label: str, tax: str) -> list[str]:
    return [title, nombre, direccion, f"{tax_label}: {tax}"]


def _side_by_side(left: list[str], right: list[str]) -> list[str]:
    """Two columns, unless the left party would run into the right-hand tax id."""
    if any(len(line) > 38 for line in left):
        return [*left, "", *right]
    return [f"{left_line:<40} {right_line}" for left_line, right_line in zip(left, right)]


def _cell(value: str) -> str:
    """Semicolons are the tabla separator. A description must not add a column."""
    return value.replace(";", ",").replace("\n", " ").replace("\r", " ")


def _lines_table(invoice: Invoice, gold: dict, labels: dict) -> list[str]:
    # Do not clip the description. The gold string has to be on the page,
    # and several catalog phrases are longer than 42 characters.
    header = "  ".join(
        [labels["desc"], labels["qty"], labels["price"], labels["disc"], labels["vat"], labels["base_col"]]
    )
    rows = [header]
    for line in gold["lineas"]:
        rows.append(
            "  ".join(
                [
                    line["descripcion"],
                    format_amount(Decimal(line["cantidad"]), invoice.language),
                    _money(line["precio_unitario"], invoice),
                    format_amount(Decimal(line["descuento_pct"]), invoice.language),
                    format_amount(Decimal(line["tipo_iva"]), invoice.language),
                    _money(line["base"], invoice),
                ]
            )
        )
    return rows


_ON = {
    "es": "sobre",
    "ca": "sobre",
    "pt": "sobre",
    "fr": "sur",
    "it": "su",
    "de": "auf",
    "en_GB": "on",
    "en_IE": "on",
}


def _summary(invoice: Invoice, gold: dict, labels: dict) -> list[str]:
    rows = [f"{labels['base']}: {_money(gold['base_imponible'], invoice)}"]
    on = _ON[invoice.language]
    for row in gold["desglose_iva"]:
        rows.append(
            f"{labels['vat']} {_rate(row['tipo'], invoice.language)}% {on} {_money(row['base'], invoice)}: {_money(row['cuota'], invoice)}"
        )
        if Decimal(row["recargo_cuota"]) != 0:
            rows.append(
                f"{labels['surcharge']} {_rate(row['recargo_tipo'], invoice.language)}%: {_money(row['recargo_cuota'], invoice)}"
            )
    if Decimal(gold["irpf"]["cuota"]) != 0:
        name = gold["irpf"]["impuesto"] or labels["withholding"]
        rows.append(f"{name} {_rate(gold['irpf']['tipo'], invoice.language)}%: {_money(gold['irpf']['cuota'], invoice)}")
    rows.append(f"{labels['total']}: {_money(gold['total'], invoice)}")
    return rows


def _meta(invoice: Invoice, labels: dict) -> list[str]:
    rows = [
        f"{labels['number']}: {invoice.numero}",
        f"{labels['date']}: {invoice.date_printed}",
    ]
    if invoice.category_printed:
        rows.append(f"{labels['category']}: {_category_phrase(invoice)}")
    if invoice.iban:
        rows.append(f"{labels['iban']}: {invoice.iban}")
    return rows


def render_clasica(invoice: Invoice, gold: dict, labels: dict) -> str:
    issuer = _party_block(
        labels["issuer"], invoice.emisor.nombre, invoice.emisor.direccion, labels["tax"], invoice.issuer_tax_printed
    )
    lines = [labels["rect"] if invoice.rectificativa else labels["title"], ""]
    if invoice.receptor is None:
        lines.extend(issuer)
    else:
        client = _party_block(
            labels["client"],
            invoice.receptor.nombre,
            invoice.receptor.direccion,
            labels["tax"],
            invoice.client_tax_printed or "",
        )
        lines.extend(_side_by_side(issuer, client))
    lines.append("")
    lines.extend(_meta(invoice, labels))
    lines.append("")
    lines.extend(_lines_table(invoice, gold, labels))
    lines.append("")
    lines.extend(_summary(invoice, gold, labels))
    lines.append("")
    lines.append(labels["copy"])
    return "\n".join(lines)


def render_cliente_primero(invoice: Invoice, gold: dict, labels: dict) -> str:
    if invoice.receptor is None:
        return render_clasica(invoice, gold, labels)
    client = _party_block(
        labels["client"],
        invoice.receptor.nombre,
        invoice.receptor.direccion,
        labels["tax"],
        invoice.client_tax_printed or "",
    )
    issuer = _party_block(
        labels["issuer"], invoice.emisor.nombre, invoice.emisor.direccion, labels["tax"], invoice.issuer_tax_printed
    )
    lines = [labels["title"], ""]
    lines.extend(_side_by_side(client, issuer))
    lines.append("")
    lines.extend(_meta(invoice, labels))
    lines.append("")
    lines.extend(_lines_table(invoice, gold, labels))
    lines.append("")
    lines.extend(_summary(invoice, gold, labels))
    return "\n".join(lines)


def render_moderna(invoice: Invoice, gold: dict, labels: dict) -> str:
    title = labels["simple"] if invoice.simplified else labels["rect"] if invoice.rectificativa else labels["title"]
    lines = [
        title,
        f"{labels['issuer']}: {invoice.emisor.nombre}",
        invoice.emisor.direccion,
        f"{labels['tax']}: {invoice.issuer_tax_printed}",
    ]
    if invoice.receptor is not None:
        lines.extend(
            [
                f"{labels['client']}: {invoice.receptor.nombre}",
                invoice.receptor.direccion,
                f"{labels['tax']}: {invoice.client_tax_printed}",
            ]
        )
    lines.extend(_meta(invoice, labels))
    lines.append("")
    for index, line in enumerate(gold["lineas"], start=1):
        lines.append(f"{index}. {line['descripcion']}")
        lines.append("   " + _priced_line(invoice, line, labels))
    lines.append("")
    lines.extend(_summary(invoice, gold, labels))
    return "\n".join(lines)


def render_simplificada(invoice: Invoice, gold: dict, labels: dict) -> str:
    lines = [
        labels["simple"],
        invoice.emisor.nombre,
        invoice.emisor.direccion,
        f"{labels['tax']}: {invoice.issuer_tax_printed}",
        f"{labels['number']}: {invoice.numero}",
        f"{labels['date']}: {invoice.date_printed}",
        "",
    ]
    for line in gold["lineas"]:
        # A ticket that only prints the line base hides the factorisation.
        # Quantity, unit price and a non-zero discount have to be visible.
        lines.append(f"{line['descripcion']}  {_priced_line(invoice, line, labels)}")
    lines.append("")
    lines.extend(_summary(invoice, gold, labels))
    return "\n".join(lines)


def render_tabla(invoice: Invoice, gold: dict, labels: dict) -> str:
    lines = [
        ";".join(
            [
                _cell(labels["issuer"]),
                _cell(invoice.emisor.nombre),
                _cell(invoice.issuer_tax_printed),
                _cell(invoice.emisor.direccion),
            ]
        )
    ]
    if invoice.receptor is not None:
        lines.append(
            ";".join(
                [
                    _cell(labels["client"]),
                    _cell(invoice.receptor.nombre),
                    _cell(invoice.client_tax_printed or ""),
                    _cell(invoice.receptor.direccion),
                ]
            )
        )
    lines.append(
        ";".join(
            [
                _cell(labels["number"]),
                _cell(invoice.numero),
                _cell(labels["date"]),
                _cell(invoice.date_printed),
            ]
        )
    )
    # Localized headers and locale amounts. A canonical "resumen;1234.56;..." row
    # would teach the model to copy the gold JSON instead of reading the invoice.
    lines.append(
        ";".join(
            [labels["desc"], labels["qty"], labels["price"], labels["disc"], labels["vat"], labels["base_col"]]
        )
    )
    for line in gold["lineas"]:
        lines.append(
            ";".join(
                [
                    _cell(line["descripcion"]),
                    format_amount(Decimal(line["cantidad"]), invoice.language),
                    format_amount(Decimal(line["precio_unitario"]), invoice.language),
                    format_amount(Decimal(line["descuento_pct"]), invoice.language),
                    format_amount(Decimal(line["tipo_iva"]), invoice.language),
                    format_amount(Decimal(line["base"]), invoice.language),
                ]
            )
        )
    lines.append(f"{labels['base']};{_money(gold['base_imponible'], invoice)}")
    lines.append(f"{labels['quota']};{_money(gold['cuota_iva'], invoice)}")
    if Decimal(gold["recargo_equivalencia"]) != 0:
        lines.append(f"{labels['surcharge']};{_money(gold['recargo_equivalencia'], invoice)}")
    if Decimal(gold["irpf"]["cuota"]) != 0:
        name = gold["irpf"]["impuesto"] or labels["withholding"]
        lines.append(f"{name} {_rate(gold['irpf']['tipo'], invoice.language)}%;{_money(gold['irpf']['cuota'], invoice)}")
    lines.append(f"{labels['total']};{_money(gold['total'], invoice)}")
    if invoice.category_printed:
        lines.append(f"{labels['category']};{_category_phrase(invoice)}")
    if invoice.iban:
        lines.append(f"{labels['iban']};{invoice.iban}")
    return "\n".join(lines)


_EMAIL = {
    "es": ("De", "Asunto", "Hola,", "Adjuntamos la factura del periodo.", "Saludos,"),
    "ca": ("De", "Assumpte", "Hola,", "Adjuntem la factura del període.", "Salutacions,"),
    "pt": ("De", "Assunto", "Olá,", "Segue a fatura em anexo.", "Cumprimentos,"),
    "fr": ("De", "Objet", "Bonjour,", "Veuillez trouver la facture ci-jointe.", "Cordialement,"),
    "it": ("Da", "Oggetto", "Buongiorno,", "In allegato la fattura.", "Cordiali saluti,"),
    "de": ("Von", "Betreff", "Guten Tag,", "anbei die Rechnung.", "Mit freundlichen Grüßen,"),
    "en_GB": ("From", "Subject", "Hello,", "Please find the invoice attached.", "Regards,"),
    "en_IE": ("From", "Subject", "Hello,", "Please find the invoice attached.", "Regards,"),
}


def render_email(invoice: Invoice, gold: dict, labels: dict) -> str:
    body = render_clasica(invoice, gold, labels)
    sender = invoice.emisor.nombre
    slug = _email_slug(sender)
    who, subject, hello, attached, closing = _EMAIL[invoice.language]
    lines = [
        f"{who}: {sender} <{slug}@example.com>",
        f"{subject}: {labels['title']} {invoice.numero}",
        "",
        hello,
        "",
        attached,
        "",
        body,
        "",
        closing,
        sender,
    ]
    return "\n".join(lines)


RENDERERS = {
    "clasica": render_clasica,
    "cliente_primero": render_cliente_primero,
    "moderna": render_moderna,
    "simplificada": render_simplificada,
    "tabla": render_tabla,
    "email": render_email,
}


def render_invoice(invoice: Invoice, gold: dict) -> str:
    labels = LABELS[invoice.language]
    renderer = RENDERERS.get(invoice.layout, render_clasica)
    if invoice.simplified and invoice.layout == "simplificada":
        renderer = render_simplificada
    return renderer(invoice, gold, labels)
