from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from apps.core.models import Company, ExchangeRate
from apps.reconciliation.allocations import (
    AllocationConflictError,
    AllocationRequest,
    apply_allocations,
    cancel_allocation,
    compute_comprobante_balance,
    compute_voucher_available,
)
from apps.reconciliation.matcher import ReconcileStatus, ReconciliationMatcher
from apps.reconciliation.models import PaymentAllocation, ReviewQueueItem
from apps.sunat.models import (
    ComprobanteSunat,
    EstadoPagoComprobante,
    EstadoSunatComprobante,
    TipoRegistro,
)
from apps.vouchers.models import (
    DireccionVoucher,
    EntidadFinanciera,
    EstadoConciliacionVoucher,
    VoucherPago,
)

EMPRESA_A_RUC = "20131312955"
EMPRESA_B_RUC = "20100047218"
CLIENTE_RUC = "20509876543"


def _make_company(ruc: str = EMPRESA_A_RUC, razon: str = "EMPRESA A S.A.C.") -> Company:
    company = Company(ruc=ruc, razon_social=razon)
    company.set_sunat_credentials(client_id="c", client_secret="s", usuario_sol="u", clave_sol="p")
    company.save()
    return company


def _make_comprobante(company: Company, **overrides: Any) -> ComprobanteSunat:
    defaults: dict[str, Any] = {
        "company": company,
        "registro": TipoRegistro.VENTA,
        "periodo": "202611",
        "tipo_comprobante": "01",
        "serie": "F001",
        "numero": "100",
        "fecha_emision": date(2026, 11, 10),
        "ruc_contraparte": CLIENTE_RUC,
        "razon_social_contraparte": "CLIENTE ALFA S.A.C.",
        "moneda": "PEN",
        "importe_total": Decimal("1180.00"),
    }
    defaults.update(overrides)
    return ComprobanteSunat.objects.create(**defaults)


def _make_voucher(company: Company, idx: int = 1, **overrides: Any) -> VoucherPago:
    defaults: dict[str, Any] = {
        "company": company,
        "file_sha256": f"{idx:064d}",
        "direccion": DireccionVoucher.INGRESO,
        "entidad": EntidadFinanciera.BCP,
        "numero_operacion": f"00000{idx}",
        "fecha_pago": date(2026, 11, 15),
        "moneda": "PEN",
        "monto": Decimal("1180.00"),
        "titular_origen_destino": "CLIENTE ALFA SAC",
        "archivo_ruta": f"archive/v{idx}.png",
        "json_crudo": {"documento_origen": CLIENTE_RUC},
        "validacion_ok": True,
    }
    defaults.update(overrides)
    return VoucherPago.objects.create(**defaults)


@pytest.mark.django_db
def test_exact_match_above_85_auto_reconciles() -> None:
    company = _make_company()
    comp = _make_comprobante(company)
    voucher = _make_voucher(company)

    result = ReconciliationMatcher().reconcile_voucher(voucher)

    assert result.status is ReconcileStatus.CONCILIADO
    assert result.score is not None and result.score >= Decimal("85.00")
    comp.refresh_from_db()
    voucher.refresh_from_db()
    assert comp.estado_pago == EstadoPagoComprobante.CONCILIADO
    assert voucher.estado_conciliacion == EstadoConciliacionVoucher.CONCILIADO
    assert compute_comprobante_balance(comp).saldo_pendiente == Decimal("0.00")
    assert compute_voucher_available(voucher) == Decimal("0.00")


@pytest.mark.django_db
def test_credit_note_07_reduces_invoice_balance_before_matching() -> None:
    company = _make_company()
    fac = _make_comprobante(company, importe_total=Decimal("1180.00"))
    # Nota de Crédito 07 por -180.00 referenciando F001-100
    _make_comprobante(
        company,
        tipo_comprobante="07",
        serie="FC01",
        numero="1",
        fecha_emision=date(2026, 11, 12),
        importe_total=Decimal("-180.00"),
        doc_modificado_tipo="01",
        doc_modificado_serie="F001",
        doc_modificado_numero="100",
    )

    balance = compute_comprobante_balance(fac)
    assert balance.notas_credito == Decimal("180.00")
    assert balance.saldo_pendiente == Decimal("1000.00")

    voucher = _make_voucher(company, monto=Decimal("1000.00"))
    result = ReconciliationMatcher().reconcile_voucher(voucher)

    assert result.status is ReconcileStatus.CONCILIADO
    fac.refresh_from_db()
    assert fac.estado_pago == EstadoPagoComprobante.CONCILIADO
    assert compute_comprobante_balance(fac).saldo_pendiente == Decimal("0.00")


@pytest.mark.django_db
def test_partial_payments_and_fifo_multiple_invoices() -> None:
    company = _make_company()
    fac = _make_comprobante(company, importe_total=Decimal("1000.00"))

    v1 = _make_voucher(company, idx=1, monto=Decimal("400.00"))
    res1 = ReconciliationMatcher().reconcile_voucher(v1)
    assert res1.status is ReconcileStatus.CONCILIADO
    fac.refresh_from_db()
    assert fac.estado_pago == EstadoPagoComprobante.PARCIAL
    assert compute_comprobante_balance(fac).saldo_pendiente == Decimal("600.00")

    v2 = _make_voucher(company, idx=2, monto=Decimal("600.00"))
    res2 = ReconciliationMatcher().reconcile_voucher(v2)
    assert res2.status is ReconcileStatus.CONCILIADO
    fac.refresh_from_db()
    assert fac.estado_pago == EstadoPagoComprobante.CONCILIADO

    # Pago FIFO de 1 voucher cubriendo 2 facturas del mismo cliente
    f_old = _make_comprobante(
        company, numero="201", fecha_emision=date(2026, 11, 1), importe_total=Decimal("300.00")
    )
    f_new = _make_comprobante(
        company, numero="202", fecha_emision=date(2026, 11, 5), importe_total=Decimal("200.00")
    )
    v_fifo = _make_voucher(company, idx=3, monto=Decimal("500.00"))

    res_fifo = ReconciliationMatcher().reconcile_voucher(v_fifo)
    assert res_fifo.status is ReconcileStatus.CONCILIADO
    assert len(res_fifo.allocation_ids) == 2
    f_old.refresh_from_db()
    f_new.refresh_from_db()
    assert f_old.estado_pago == EstadoPagoComprobante.CONCILIADO
    assert f_new.estado_pago == EstadoPagoComprobante.CONCILIADO


@pytest.mark.django_db
def test_tie_between_two_invoices_goes_to_review_queue() -> None:
    company = _make_company()
    _make_comprobante(company, numero="301", importe_total=Decimal("500.00"))
    _make_comprobante(company, numero="302", importe_total=Decimal("500.00"))
    voucher = _make_voucher(company, monto=Decimal("500.00"))

    result = ReconciliationMatcher().reconcile_voucher(voucher)

    assert result.status is ReconcileStatus.REVISION_MANUAL
    assert "Empate" in result.motivo
    voucher.refresh_from_db()
    assert voucher.estado_conciliacion == EstadoConciliacionVoucher.REVISION_MANUAL
    review = ReviewQueueItem.objects.get(company=company, entidad_id=voucher.pk)
    assert review.resuelto is False
    assert review.candidatos_json is not None and len(review.candidatos_json) == 2
    assert PaymentAllocation.objects.count() == 0


@pytest.mark.django_db
def test_score_below_85_without_identity_goes_to_review_queue() -> None:
    company = _make_company()
    _make_comprobante(company, importe_total=Decimal("500.00"))
    voucher = _make_voucher(
        company,
        monto=Decimal("500.00"),
        titular_origen_destino="NOMBRE DESCONOCIDO",
        json_crudo={},
    )

    result = ReconciliationMatcher().reconcile_voucher(voucher)

    assert result.status is ReconcileStatus.REVISION_MANUAL
    assert "Puntaje insuficiente" in result.motivo
    assert ReviewQueueItem.objects.filter(company=company, resuelto=False).count() == 1


@pytest.mark.django_db
def test_anulado_invoice_is_never_reconciled_and_company_isolation_holds() -> None:
    company_a = _make_company(EMPRESA_A_RUC, "EMPRESA A")
    company_b = _make_company(EMPRESA_B_RUC, "EMPRESA B")

    _make_comprobante(
        company_a,
        numero="401",
        estado_sunat=EstadoSunatComprobante.ANULADO,
        estado_pago=EstadoPagoComprobante.ANULADO,
    )
    comp_b = _make_comprobante(company_b, numero="402", importe_total=Decimal("1180.00"))
    voucher_a = _make_voucher(company_a, monto=Decimal("1180.00"))

    result = ReconciliationMatcher().reconcile_voucher(voucher_a)
    assert result.status is ReconcileStatus.REVISION_MANUAL
    assert PaymentAllocation.objects.count() == 0

    # Incluso forzando apply_allocations entre empresas distintas, debe lanzar AllocationConflictError
    with pytest.raises(AllocationConflictError, match="Aislamiento"):
        apply_allocations(
            voucher_id=voucher_a.pk,
            requests=[
                AllocationRequest(
                    comprobante_id=comp_b.pk,
                    monto_aplicado=Decimal("1180.00"),
                    monto_voucher_aplicado=Decimal("1180.00"),
                )
            ],
        )


@pytest.mark.django_db
def test_multicurrency_reconciliation_and_soft_cancel_recalculates_states() -> None:
    company = _make_company()
    ExchangeRate.objects.create(
        fecha=date(2026, 11, 15),
        moneda_origen="USD",
        moneda_destino="PEN",
        compra=Decimal("3.7400"),
        venta=Decimal("3.7500"),
    )
    # Factura en PEN por S/ 375.00 pagada con voucher en USD por $100.00 (TC venta 3.75)
    comp = _make_comprobante(company, moneda="PEN", importe_total=Decimal("375.00"))
    voucher = _make_voucher(company, moneda="USD", monto=Decimal("100.00"))

    result = ReconciliationMatcher().reconcile_voucher(voucher)
    assert result.status is ReconcileStatus.CONCILIADO

    alloc = PaymentAllocation.objects.get(pk=result.allocation_ids[0])
    assert alloc.moneda_voucher == "USD"
    assert alloc.moneda_comprobante == "PEN"
    assert alloc.monto_voucher_aplicado == Decimal("100.00")
    assert alloc.monto_aplicado == Decimal("375.00")
    assert alloc.tipo_cambio_aplicado == Decimal("3.7500")

    # Soft-cancel revierte estados de comprobante y voucher a PENDIENTE
    cancel_allocation(alloc.pk, motivo="Error de imputación")
    comp.refresh_from_db()
    voucher.refresh_from_db()
    assert comp.estado_pago == EstadoPagoComprobante.PENDIENTE
    assert voucher.estado_conciliacion == EstadoConciliacionVoucher.PENDIENTE
    assert compute_comprobante_balance(comp).saldo_pendiente == Decimal("375.00")
    assert compute_voucher_available(voucher) == Decimal("100.00")
