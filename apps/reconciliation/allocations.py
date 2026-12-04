"""Gestión transaccional de saldos, pagos parciales, notas de crédito (07) y soft-cancel."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.db.models import Sum

from apps.core.models import ExchangeRate
from apps.reconciliation.models import MetodoConciliacion, PaymentAllocation
from apps.sunat.models import (
    ComprobanteSunat,
    EstadoPagoComprobante,
    EstadoSunatComprobante,
)
from apps.vouchers.models import EstadoConciliacionVoucher, VoucherPago

_CENT = Decimal("0.01")
_ZERO = Decimal("0.00")


class AllocationConflictError(RuntimeError):
    """Violación de invariante contable al aplicar una conciliación."""


@dataclass(frozen=True, slots=True)
class ComprobanteBalance:
    importe_original: Decimal
    notas_credito: Decimal
    notas_debito: Decimal
    tributos_netos: Decimal
    importe_exigible: Decimal
    total_pagado: Decimal
    saldo_pendiente: Decimal


@dataclass(frozen=True, slots=True)
class AllocationRequest:
    comprobante_id: int
    monto_aplicado: Decimal
    monto_voucher_aplicado: Decimal
    tipo_cambio_aplicado: Decimal | None = None
    score: Decimal | None = None
    observacion: str | None = None


def compute_comprobante_balance(comprobante: ComprobanteSunat) -> ComprobanteBalance:
    """Calcula el saldo real descontando Notas de Crédito (07), detracciones/retenciones y pagos activos."""
    if comprobante.estado_sunat == EstadoSunatComprobante.ANULADO or comprobante.tipo_comprobante in (
        "07",
        "08",
    ):
        return ComprobanteBalance(
            importe_original=comprobante.importe_total,
            notas_credito=_ZERO,
            notas_debito=_ZERO,
            tributos_netos=_ZERO,
            importe_exigible=_ZERO,
            total_pagado=_ZERO,
            saldo_pendiente=_ZERO,
        )

    ajustes = ComprobanteSunat.objects.filter(
        company_id=comprobante.company_id,
        registro=comprobante.registro,
        ruc_contraparte=comprobante.ruc_contraparte,
        doc_modificado_tipo=comprobante.tipo_comprobante,
        doc_modificado_serie=comprobante.serie,
        doc_modificado_numero=comprobante.numero,
    ).exclude(estado_sunat=EstadoSunatComprobante.ANULADO)

    notas_credito = _ZERO
    notas_debito = _ZERO
    for doc in ajustes:
        if doc.tipo_comprobante == "07":
            notas_credito += abs(doc.importe_total)
        elif doc.tipo_comprobante == "08":
            notas_debito += abs(doc.importe_total)

    tributos_netos = comprobante.monto_percepcion - comprobante.monto_detraccion - comprobante.monto_retencion
    importe_exigible = max(
        _ZERO,
        (comprobante.importe_total - notas_credito + notas_debito + tributos_netos).quantize(
            _CENT, rounding=ROUND_HALF_UP
        ),
    )

    pagado_agg = PaymentAllocation.objects.filter(comprobante_id=comprobante.pk, activa=True).aggregate(
        total=Sum("monto_aplicado")
    )
    total_pagado = (pagado_agg["total"] or _ZERO).quantize(_CENT, rounding=ROUND_HALF_UP)
    saldo = max(_ZERO, (importe_exigible - total_pagado).quantize(_CENT, rounding=ROUND_HALF_UP))

    return ComprobanteBalance(
        importe_original=comprobante.importe_total,
        notas_credito=notas_credito,
        notas_debito=notas_debito,
        tributos_netos=tributos_netos,
        importe_exigible=importe_exigible,
        total_pagado=total_pagado,
        saldo_pendiente=saldo,
    )


def compute_voucher_available(voucher: VoucherPago) -> Decimal:
    """Devuelve el saldo del voucher aún no aplicado en conciliaciones activas."""
    agg = PaymentAllocation.objects.filter(voucher_id=voucher.pk, activa=True).aggregate(
        total=Sum("monto_voucher_aplicado")
    )
    usado = (agg["total"] or _ZERO).quantize(_CENT, rounding=ROUND_HALF_UP)
    return max(_ZERO, (voucher.monto - usado).quantize(_CENT, rounding=ROUND_HALF_UP))


def compute_comprobantes_balances_bulk(
    comprobantes: Sequence[ComprobanteSunat],
) -> dict[int, ComprobanteBalance]:
    """Calcula saldos reales en O(1) queries (2 consultas totales) para evitar N+1 en listados y KPIs."""
    result: dict[int, ComprobanteBalance] = {}
    elegibles: list[ComprobanteSunat] = []
    for comp in comprobantes:
        if comp.estado_sunat == EstadoSunatComprobante.ANULADO or comp.tipo_comprobante in ("07", "08"):
            result[comp.pk] = ComprobanteBalance(
                importe_original=comp.importe_total,
                notas_credito=_ZERO,
                notas_debito=_ZERO,
                tributos_netos=_ZERO,
                importe_exigible=_ZERO,
                total_pagado=_ZERO,
                saldo_pendiente=_ZERO,
            )
        else:
            elegibles.append(comp)

    if not elegibles:
        return result

    comp_ids = [c.pk for c in elegibles]
    company_ids = {c.company_id for c in elegibles}
    series = {c.serie for c in elegibles}

    pagados_qs = (
        PaymentAllocation.objects.filter(comprobante_id__in=comp_ids, activa=True)
        .values("comprobante_id")
        .annotate(total=Sum("monto_aplicado"))
    )
    pagados_map: dict[int, Decimal] = {
        row["comprobante_id"]: (row["total"] or _ZERO).quantize(_CENT, rounding=ROUND_HALF_UP)
        for row in pagados_qs
    }

    notas_qs = (
        ComprobanteSunat.objects.filter(
            company_id__in=company_ids,
            tipo_comprobante__in=["07", "08"],
            doc_modificado_serie__in=series,
        )
        .exclude(estado_sunat=EstadoSunatComprobante.ANULADO)
        .only(
            "company_id",
            "registro",
            "ruc_contraparte",
            "tipo_comprobante",
            "importe_total",
            "doc_modificado_tipo",
            "doc_modificado_serie",
            "doc_modificado_numero",
        )
    )
    nc_map: dict[tuple[int, str, str, str, str, str], Decimal] = {}
    nd_map: dict[tuple[int, str, str, str, str, str], Decimal] = {}
    for doc in notas_qs:
        key = (
            doc.company_id,
            doc.registro,
            doc.ruc_contraparte,
            doc.doc_modificado_tipo or "",
            doc.doc_modificado_serie or "",
            doc.doc_modificado_numero or "",
        )
        if doc.tipo_comprobante == "07":
            nc_map[key] = nc_map.get(key, _ZERO) + abs(doc.importe_total)
        elif doc.tipo_comprobante == "08":
            nd_map[key] = nd_map.get(key, _ZERO) + abs(doc.importe_total)

    for comp in elegibles:
        key = (
            comp.company_id,
            comp.registro,
            comp.ruc_contraparte,
            comp.tipo_comprobante,
            comp.serie,
            comp.numero,
        )
        notas_credito = nc_map.get(key, _ZERO)
        notas_debito = nd_map.get(key, _ZERO)
        tributos_netos = comp.monto_percepcion - comp.monto_detraccion - comp.monto_retencion
        importe_exigible = max(
            _ZERO,
            (comp.importe_total - notas_credito + notas_debito + tributos_netos).quantize(
                _CENT, rounding=ROUND_HALF_UP
            ),
        )
        total_pagado = pagados_map.get(comp.pk, _ZERO)
        saldo = max(_ZERO, (importe_exigible - total_pagado).quantize(_CENT, rounding=ROUND_HALF_UP))
        result[comp.pk] = ComprobanteBalance(
            importe_original=comp.importe_total,
            notas_credito=notas_credito,
            notas_debito=notas_debito,
            tributos_netos=tributos_netos,
            importe_exigible=importe_exigible,
            total_pagado=total_pagado,
            saldo_pendiente=saldo,
        )
    return result


def compute_vouchers_available_bulk(vouchers: Sequence[VoucherPago]) -> dict[int, Decimal]:
    """Devuelve saldos disponibles de vouchers en 1 sola consulta agregada."""
    if not vouchers:
        return {}
    ids = [v.pk for v in vouchers]
    usados_qs = (
        PaymentAllocation.objects.filter(voucher_id__in=ids, activa=True)
        .values("voucher_id")
        .annotate(total=Sum("monto_voucher_aplicado"))
    )
    usados_map: dict[int, Decimal] = {
        row["voucher_id"]: (row["total"] or _ZERO).quantize(_CENT, rounding=ROUND_HALF_UP)
        for row in usados_qs
    }
    return {
        v.pk: max(_ZERO, (v.monto - usados_map.get(v.pk, _ZERO)).quantize(_CENT, rounding=ROUND_HALF_UP))
        for v in vouchers
    }


def resolve_exchange_rate(
    *,
    fecha: date,
    moneda_voucher: str,
    moneda_comprobante: str,
    fallback_rate: Decimal | None = None,
) -> Decimal | None:
    """Obtiene el tipo de cambio para convertir monto de moneda_voucher a moneda_comprobante."""
    if moneda_voucher == moneda_comprobante:
        return None
    rate_row = (
        ExchangeRate.objects.filter(
            moneda_origen="USD",
            moneda_destino="PEN",
            fecha__lte=fecha,
            fecha__gte=fecha - timedelta(days=7),
        )
        .order_by("-fecha")
        .first()
    )
    if rate_row is not None:
        return rate_row.venta if moneda_voucher == "USD" else rate_row.compra
    return fallback_rate


def convert_amount(
    monto: Decimal,
    *,
    moneda_origen: str,
    moneda_destino: str,
    tipo_cambio: Decimal | None,
) -> Decimal | None:
    if moneda_origen == moneda_destino:
        return monto.quantize(_CENT, rounding=ROUND_HALF_UP)
    if tipo_cambio is None or tipo_cambio <= _ZERO:
        return None
    if moneda_origen == "USD" and moneda_destino == "PEN":
        return (monto * tipo_cambio).quantize(_CENT, rounding=ROUND_HALF_UP)
    if moneda_origen == "PEN" and moneda_destino == "USD":
        return (monto / tipo_cambio).quantize(_CENT, rounding=ROUND_HALF_UP)
    return None


@transaction.atomic
def apply_allocations(
    *,
    voucher_id: int,
    requests: Sequence[AllocationRequest],
    metodo: MetodoConciliacion = MetodoConciliacion.AUTOMATICO,
    usuario: Any | None = None,
    tolerance: Decimal = Decimal("0.05"),
) -> list[PaymentAllocation]:
    """Aplica imputaciones en una sola transacción con SELECT ... FOR UPDATE en orden determinístico."""
    if not requests:
        raise ValueError("Se requiere al menos una imputación para aplicar.")

    voucher = VoucherPago.objects.select_for_update().get(pk=voucher_id)
    if not voucher.validacion_ok:
        raise AllocationConflictError(f"Voucher #{voucher_id} no pasó validación determinística.")

    comp_ids = sorted({req.comprobante_id for req in requests})
    locked_comps = {
        comp.pk: comp
        for comp in ComprobanteSunat.objects.select_for_update().filter(pk__in=comp_ids).order_by("pk")
    }
    if len(locked_comps) != len(comp_ids):
        raise AllocationConflictError("Uno o más comprobantes no existen.")

    saldo_voucher = compute_voucher_available(voucher)
    total_voucher_solicitado = sum((req.monto_voucher_aplicado for req in requests), _ZERO)
    if total_voucher_solicitado > saldo_voucher + tolerance:
        raise AllocationConflictError(
            f"Voucher #{voucher_id} sin saldo suficiente: disponible {saldo_voucher}, "
            f"solicitado {total_voucher_solicitado}."
        )

    created: list[PaymentAllocation] = []
    for req in requests:
        comp = locked_comps[req.comprobante_id]
        if comp.company_id != voucher.company_id:
            raise AllocationConflictError(
                f"Aislamiento violado: voucher empresa {voucher.company_id} vs comprobante {comp.company_id}."
            )
        if comp.estado_sunat == EstadoSunatComprobante.ANULADO:
            raise AllocationConflictError(f"Comprobante {comp.referencia} está ANULADO en SUNAT.")

        balance = compute_comprobante_balance(comp)
        if req.monto_aplicado > balance.saldo_pendiente + tolerance:
            raise AllocationConflictError(
                f"Saldo insuficiente en {comp.referencia}: pendiente {balance.saldo_pendiente}, "
                f"solicitado {req.monto_aplicado}."
            )

        monto_comp = min(req.monto_aplicado, balance.saldo_pendiente)
        monto_vouch = min(req.monto_voucher_aplicado, saldo_voucher)
        if monto_comp <= _ZERO or monto_vouch <= _ZERO:
            raise AllocationConflictError(f"Monto aplicable no positivo para {comp.referencia}.")

        alloc = PaymentAllocation.objects.create(
            company_id=voucher.company_id,
            comprobante=comp,
            voucher=voucher,
            moneda_comprobante=comp.moneda,
            moneda_voucher=voucher.moneda,
            monto_aplicado=monto_comp,
            monto_voucher_aplicado=monto_vouch,
            tipo_cambio_aplicado=req.tipo_cambio_aplicado,
            score=req.score,
            metodo=metodo,
            observacion=req.observacion[:255] if req.observacion else None,
            activa=True,
            creado_por=usuario,
        )
        created.append(alloc)
        saldo_voucher = max(_ZERO, saldo_voucher - monto_vouch)
        _refresh_comprobante_estado(comp, tolerance)

    _refresh_voucher_estado(voucher, tolerance)
    return created


@transaction.atomic
def cancel_allocation(
    allocation_id: int,
    *,
    usuario: Any | None = None,
    motivo: str = "",
    tolerance: Decimal = Decimal("0.05"),
) -> PaymentAllocation:
    """Anula lógicamente una conciliación y recalcula los estados de comprobante y voucher."""
    alloc = PaymentAllocation.objects.select_for_update().get(pk=allocation_id)
    if not alloc.activa:
        return alloc

    voucher = VoucherPago.objects.select_for_update().get(pk=alloc.voucher_id)
    comp = ComprobanteSunat.objects.select_for_update().get(pk=alloc.comprobante_id)

    alloc.anular(usuario=usuario, motivo=motivo)
    _refresh_comprobante_estado(comp, tolerance)
    _refresh_voucher_estado(voucher, tolerance)
    return alloc


def _refresh_comprobante_estado(comp: ComprobanteSunat, tolerance: Decimal) -> None:
    if comp.estado_sunat == EstadoSunatComprobante.ANULADO:
        new_estado = EstadoPagoComprobante.ANULADO
    else:
        balance = compute_comprobante_balance(comp)
        if balance.total_pagado <= _ZERO:
            new_estado = EstadoPagoComprobante.PENDIENTE
        elif balance.saldo_pendiente <= tolerance:
            new_estado = EstadoPagoComprobante.CONCILIADO
        else:
            new_estado = EstadoPagoComprobante.PARCIAL
    if comp.estado_pago != new_estado:
        comp.estado_pago = new_estado
        comp.save(update_fields=["estado_pago"])


def _refresh_voucher_estado(voucher: VoucherPago, tolerance: Decimal) -> None:
    disponible = compute_voucher_available(voucher)
    if disponible <= tolerance:
        new_estado = EstadoConciliacionVoucher.CONCILIADO
    elif disponible < voucher.monto:
        new_estado = EstadoConciliacionVoucher.PARCIAL
    else:
        new_estado = EstadoConciliacionVoucher.PENDIENTE
    if voucher.estado_conciliacion != new_estado:
        voucher.estado_conciliacion = new_estado
        voucher.save(update_fields=["estado_conciliacion"])
