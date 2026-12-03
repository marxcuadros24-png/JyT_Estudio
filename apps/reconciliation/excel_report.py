"""Exportación de reportes contables en Excel (.xlsx) con 3 hojas formateadas.

Hojas:
  1. Conciliados     -> PaymentAllocation activas con detalle de comprobante y voucher.
  2. Pendientes      -> Comprobantes PENDIENTE/PARCIAL con saldo real (descontando NC 07 y tributos).
  3. Revisión Manual -> Cola abierta de ReviewQueueItem con motivo y candidatos sugeridos.
"""

from __future__ import annotations

import io
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from apps.core.models import Company
from apps.reconciliation.allocations import compute_comprobante_balance
from apps.reconciliation.models import PaymentAllocation, ReviewQueueItem
from apps.sunat.models import (
    ComprobanteSunat,
    EstadoPagoComprobante,
    EstadoSunatComprobante,
)

_HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
_TOTAL_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_BOLD_FONT = Font(name="Calibri", size=11, bold=True)
_MONEY_FMT = "#,##0.00"
_RATE_FMT = "#,##0.0000"
_DATE_FMT = "yyyy-mm-dd"


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_excel_text(value: Any) -> Any:
    """Neutraliza Excel/CSV Formula Injection anteponiendo apóstrofe a textos peligrosos."""
    if isinstance(value, str) and value and value[0] in _FORMULA_PREFIXES:
        return f"'{value}"
    return value


def _append_safe_row(ws: Worksheet, values: list[Any]) -> None:
    ws.append([sanitize_excel_text(v) for v in values])


def build_company_workbook(
    company: Company,
    *,
    periodo: str | None = None,
    registro: str | None = None,
    estado_pago: str | None = None,
    moneda: str | None = None,
) -> Workbook:
    wb = Workbook()
    ws_conciliados = wb.active
    assert ws_conciliados is not None
    ws_conciliados.title = "Conciliados"
    ws_pendientes = wb.create_sheet(title="Pendientes")
    ws_revision = wb.create_sheet(title="Revisión Manual")

    _populate_conciliados(ws_conciliados, company, periodo=periodo, registro=registro, moneda=moneda)
    _populate_pendientes(
        ws_pendientes,
        company,
        periodo=periodo,
        registro=registro,
        estado_pago=estado_pago,
        moneda=moneda,
    )
    _populate_revision(ws_revision, company)
    return wb


def build_company_report_bytes(
    company: Company,
    *,
    periodo: str | None = None,
    registro: str | None = None,
    estado_pago: str | None = None,
    moneda: str | None = None,
) -> bytes:
    wb = build_company_workbook(
        company,
        periodo=periodo,
        registro=registro,
        estado_pago=estado_pago,
        moneda=moneda,
    )
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_company_report(
    company: Company,
    output_path: Path | str,
    *,
    periodo: str | None = None,
) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = build_company_workbook(company, periodo=periodo)
    wb.save(path)
    return path


def default_report_filename(company: Company, *, periodo: str | None = None) -> str:
    safe_ruc = re.sub(r"[^0-9]", "", company.ruc)
    raw_suffix = periodo or date.today().strftime("%Y%m%d")
    safe_suffix = re.sub(r"[^A-Za-z0-9_-]", "", raw_suffix) or date.today().strftime("%Y%m%d")
    return f"reporte_contable_{safe_ruc}_{safe_suffix}.xlsx"


def _populate_conciliados(
    ws: Worksheet,
    company: Company,
    *,
    periodo: str | None,
    registro: str | None = None,
    moneda: str | None = None,
) -> None:
    headers = [
        "Periodo",
        "Registro",
        "Tipo CP",
        "Referencia",
        "Fecha Emisión",
        "RUC Contraparte",
        "Razón Social",
        "Moneda CP",
        "Entidad",
        "Nro Operación",
        "Fecha Pago",
        "Moneda Voucher",
        "Monto Voucher",
        "Tipo Cambio",
        "Monto Aplicado (CP)",
        "Score",
        "Método",
        "Observación",
    ]
    _write_header(ws, headers)

    qs = (
        PaymentAllocation.objects.filter(company=company, activa=True)
        .select_related("comprobante", "voucher")
        .order_by("comprobante__fecha_emision", "id")
    )
    if periodo:
        qs = qs.filter(comprobante__periodo=periodo)
    if registro:
        qs = qs.filter(comprobante__registro=registro)
    if moneda:
        qs = qs.filter(moneda_comprobante=moneda)

    total_aplicado = Decimal("0.00")
    for alloc in qs:
        c = alloc.comprobante
        v = alloc.voucher
        total_aplicado += alloc.monto_aplicado
        _append_safe_row(
            ws,
            [
                c.periodo,
                c.registro,
                c.tipo_comprobante,
                c.referencia,
                c.fecha_emision,
                c.ruc_contraparte,
                c.razon_social_contraparte or "",
                alloc.moneda_comprobante,
                v.entidad,
                v.numero_operacion or "",
                v.fecha_pago,
                alloc.moneda_voucher,
                alloc.monto_voucher_aplicado,
                alloc.tipo_cambio_aplicado,
                alloc.monto_aplicado,
                alloc.score,
                alloc.metodo,
                alloc.observacion or "",
            ],
        )

    last_data_row = ws.max_row
    if last_data_row >= 2:
        total_row = last_data_row + 1
        ws.cell(row=total_row, column=14, value="TOTAL").font = _BOLD_FONT
        total_cell = ws.cell(row=total_row, column=15, value=total_aplicado)
        total_cell.font = _BOLD_FONT
        total_cell.number_format = _MONEY_FMT
        for col in range(1, len(headers) + 1):
            ws.cell(row=total_row, column=col).fill = _TOTAL_FILL

    _apply_formats(
        ws,
        date_cols={5, 11},
        money_cols={13, 15, 16},
        rate_cols={14},
    )


def _populate_pendientes(
    ws: Worksheet,
    company: Company,
    *,
    periodo: str | None,
    registro: str | None = None,
    estado_pago: str | None = None,
    moneda: str | None = None,
) -> None:
    headers = [
        "Periodo",
        "Registro",
        "Tipo CP",
        "Referencia",
        "Fecha Emisión",
        "Fecha Vencimiento",
        "RUC Contraparte",
        "Razón Social",
        "Moneda",
        "Importe Original",
        "Notas Crédito (07)",
        "Detrac./Retenc.",
        "Importe Exigible",
        "Total Pagado",
        "Saldo Pendiente",
        "Estado Pago",
    ]
    _write_header(ws, headers)

    estados = (
        [estado_pago]
        if estado_pago in (EstadoPagoComprobante.PENDIENTE, EstadoPagoComprobante.PARCIAL)
        else [EstadoPagoComprobante.PENDIENTE, EstadoPagoComprobante.PARCIAL]
    )
    qs = (
        ComprobanteSunat.objects.filter(company=company, estado_pago__in=estados)
        .exclude(estado_sunat=EstadoSunatComprobante.ANULADO)
        .exclude(tipo_comprobante__in=["07", "08"])
        .order_by("fecha_emision", "id")
    )
    if periodo:
        qs = qs.filter(periodo=periodo)
    if registro:
        qs = qs.filter(registro=registro)
    if moneda:
        qs = qs.filter(moneda=moneda)

    total_saldo = Decimal("0.00")
    for comp in qs:
        bal = compute_comprobante_balance(comp)
        total_saldo += bal.saldo_pendiente
        _append_safe_row(
            ws,
            [
                comp.periodo,
                comp.registro,
                comp.tipo_comprobante,
                comp.referencia,
                comp.fecha_emision,
                comp.fecha_vencimiento,
                comp.ruc_contraparte,
                comp.razon_social_contraparte or "",
                comp.moneda,
                bal.importe_original,
                bal.notas_credito,
                comp.monto_detraccion + comp.monto_retencion,
                bal.importe_exigible,
                bal.total_pagado,
                bal.saldo_pendiente,
                comp.estado_pago,
            ],
        )

    last_data_row = ws.max_row
    if last_data_row >= 2:
        total_row = last_data_row + 1
        ws.cell(row=total_row, column=14, value="TOTAL SALDO").font = _BOLD_FONT
        total_cell = ws.cell(row=total_row, column=15, value=total_saldo)
        total_cell.font = _BOLD_FONT
        total_cell.number_format = _MONEY_FMT
        for col in range(1, len(headers) + 1):
            ws.cell(row=total_row, column=col).fill = _TOTAL_FILL

    _apply_formats(
        ws,
        date_cols={5, 6},
        money_cols={10, 11, 12, 13, 14, 15},
        rate_cols=set(),
    )


def _populate_revision(ws: Worksheet, company: Company) -> None:
    headers = [
        "ID Revisión",
        "Tipo Entidad",
        "ID Entidad",
        "Fecha Creación (UTC)",
        "Motivo",
        "Candidatos Sugeridos",
    ]
    _write_header(ws, headers)

    qs = ReviewQueueItem.objects.filter(company=company, resuelto=False).order_by("creado_en", "id")
    for item in qs:
        _append_safe_row(
            ws,
            [
                item.pk,
                item.entidad_tipo,
                item.entidad_id,
                item.creado_en.strftime("%Y-%m-%d %H:%M:%S"),
                item.motivo,
                _format_candidates(item.candidatos_json),
            ],
        )

    _apply_formats(ws, date_cols=set(), money_cols=set(), rate_cols=set())


def _format_candidates(candidatos: list[dict[str, Any]] | None) -> str:
    if not candidatos:
        return ""
    parts: list[str] = []
    for c in candidatos:
        ref = c.get("referencia", "?")
        score = c.get("score", "?")
        saldo = c.get("saldo_pendiente", "?")
        parts.append(f"{ref} (score={score}, saldo={saldo})")
    return " | ".join(parts)


def _write_header(ws: Worksheet, headers: list[str]) -> None:
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"


def _apply_formats(
    ws: Worksheet,
    *,
    date_cols: set[int],
    money_cols: set[int],
    rate_cols: set[int],
) -> None:
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for cell in row:
            if cell.value is None:
                continue
            col_idx = cell.column
            if col_idx in date_cols:
                cell.number_format = _DATE_FMT
            elif col_idx in money_cols and isinstance(cell.value, (int, Decimal)):
                cell.number_format = _MONEY_FMT
            elif col_idx in rate_cols and isinstance(cell.value, (int, Decimal)):
                cell.number_format = _RATE_FMT

    for col_idx in range(1, ws.max_column + 1):
        max_len = 0
        col_letter = get_column_letter(col_idx)
        for row_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 55)
