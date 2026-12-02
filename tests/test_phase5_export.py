from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.management import call_command
from openpyxl import load_workbook

from apps.core.models import Company
from apps.reconciliation.excel_report import build_company_report_bytes
from apps.reconciliation.matcher import ReconciliationMatcher
from apps.reconciliation.models import ReviewQueueItem, TipoEntidadRevision
from apps.sunat.models import (
    ComprobanteSunat,
    EstadoPagoComprobante,
    EstadoSunatComprobante,
    TipoRegistro,
)
from apps.vouchers.models import DireccionVoucher, EntidadFinanciera, VoucherPago

EMPRESA_RUC = "20131312955"
CLIENTE_RUC = "20509876543"


@pytest.mark.django_db
def test_excel_report_contains_three_formatted_sheets_and_real_balances(tmp_path: Path) -> None:
    company = Company(ruc=EMPRESA_RUC, razon_social="JYT ESTUDIO CONTABLE S.A.C.")
    company.set_sunat_credentials(client_id="c", client_secret="s", usuario_sol="u", clave_sol="p")
    company.save()

    # 1) Factura conciliada
    f_ok = ComprobanteSunat.objects.create(
        company=company,
        registro=TipoRegistro.VENTA,
        periodo="202611",
        tipo_comprobante="01",
        serie="F001",
        numero="100",
        fecha_emision=date(2026, 11, 10),
        ruc_contraparte=CLIENTE_RUC,
        razon_social_contraparte="CLIENTE ALFA S.A.C.",
        moneda="PEN",
        importe_total=Decimal("1180.00"),
    )
    v_ok = VoucherPago.objects.create(
        company=company,
        file_sha256="1" * 64,
        direccion=DireccionVoucher.INGRESO,
        entidad=EntidadFinanciera.BCP,
        numero_operacion="100200",
        fecha_pago=date(2026, 11, 12),
        moneda="PEN",
        monto=Decimal("1180.00"),
        titular_origen_destino="CLIENTE ALFA SAC",
        archivo_ruta="archive/v1.png",
        json_crudo={"documento_origen": CLIENTE_RUC},
        validacion_ok=True,
    )
    ReconciliationMatcher().reconcile_voucher(v_ok)
    f_ok.refresh_from_db()
    assert f_ok.estado_pago == EstadoPagoComprobante.CONCILIADO

    # 2) Factura pendiente de 1000 con Nota de Crédito 07 por -200 -> saldo real 800
    ComprobanteSunat.objects.create(
        company=company,
        registro=TipoRegistro.VENTA,
        periodo="202611",
        tipo_comprobante="01",
        serie="F001",
        numero="101",
        fecha_emision=date(2026, 11, 15),
        ruc_contraparte=CLIENTE_RUC,
        razon_social_contraparte="CLIENTE ALFA S.A.C.",
        moneda="PEN",
        importe_total=Decimal("1000.00"),
    )
    ComprobanteSunat.objects.create(
        company=company,
        registro=TipoRegistro.VENTA,
        periodo="202611",
        tipo_comprobante="07",
        serie="FC01",
        numero="1",
        fecha_emision=date(2026, 11, 16),
        ruc_contraparte=CLIENTE_RUC,
        razon_social_contraparte="CLIENTE ALFA S.A.C.",
        moneda="PEN",
        importe_total=Decimal("-200.00"),
        doc_modificado_tipo="01",
        doc_modificado_serie="F001",
        doc_modificado_numero="101",
    )
    # Comprobante anulado (no debe aparecer en Pendientes)
    ComprobanteSunat.objects.create(
        company=company,
        registro=TipoRegistro.VENTA,
        periodo="202611",
        tipo_comprobante="01",
        serie="F001",
        numero="102",
        fecha_emision=date(2026, 11, 18),
        ruc_contraparte=CLIENTE_RUC,
        moneda="PEN",
        importe_total=Decimal("500.00"),
        estado_sunat=EstadoSunatComprobante.ANULADO,
        estado_pago=EstadoPagoComprobante.ANULADO,
    )

    # 3) Ítem en revisión manual
    ReviewQueueItem.enqueue(
        company=company,
        entidad_tipo=TipoEntidadRevision.VOUCHER,
        entidad_id=999,
        motivo="Empate entre F001-101 y F001-103",
        candidatos=[{"referencia": "F001-101", "score": "90.00", "saldo_pendiente": "800.00"}],
    )

    # Generar vía management command
    out_file = tmp_path / "reporte.xlsx"
    stdout = io.StringIO()
    call_command(
        "export_report",
        ruc=EMPRESA_RUC,
        periodo="202611",
        output=str(out_file),
        stdout=stdout,
    )
    assert out_file.exists()
    assert "Reporte Excel generado" in stdout.getvalue()

    wb = load_workbook(out_file)
    assert wb.sheetnames == ["Conciliados", "Pendientes", "Revisión Manual"]

    ws_conc = wb["Conciliados"]
    assert ws_conc.freeze_panes == "A2"
    assert ws_conc.cell(row=2, column=4).value == "F001-100"
    assert Decimal(str(ws_conc.cell(row=2, column=15).value)) == Decimal("1180")
    assert ws_conc.cell(row=3, column=14).value == "TOTAL"

    ws_pend = wb["Pendientes"]
    assert ws_pend.cell(row=2, column=4).value == "F001-101"
    # Col 10=Original(1000), Col 11=NC(200), Col 15=Saldo Pendiente(800)
    assert Decimal(str(ws_pend.cell(row=2, column=10).value)) == Decimal("1000")
    assert Decimal(str(ws_pend.cell(row=2, column=11).value)) == Decimal("200")
    assert Decimal(str(ws_pend.cell(row=2, column=15).value)) == Decimal("800")
    # Solo 1 pendiente (anulado y NC 07 no son filas independientes) + header + total = 3 filas
    assert ws_pend.max_row == 3

    ws_rev = wb["Revisión Manual"]
    assert ws_rev.max_row == 2
    assert "Empate" in str(ws_rev.cell(row=2, column=5).value)
    assert "F001-101" in str(ws_rev.cell(row=2, column=6).value)

    # También funciona en memoria para descarga desde Django Admin
    raw_bytes = build_company_report_bytes(company, periodo="202611")
    assert len(raw_bytes) > 1000
    wb_mem = load_workbook(io.BytesIO(raw_bytes))
    assert wb_mem.sheetnames == ["Conciliados", "Pendientes", "Revisión Manual"]
