"""Orquestador de conciliación automática con umbrales estrictos y derivación a review_queue."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal
from enum import StrEnum

from apps.core.models import Company
from apps.reconciliation.allocations import (
    AllocationConflictError,
    AllocationRequest,
    apply_allocations,
    compute_comprobante_balance,
    compute_voucher_available,
    convert_amount,
    resolve_exchange_rate,
)
from apps.reconciliation.models import (
    MetodoConciliacion,
    ReviewQueueItem,
    TipoEntidadRevision,
)
from apps.reconciliation.scoring import (
    AmountMatch,
    ComprobanteSummary,
    ScoredCandidate,
    ScoringConfig,
    VoucherSummary,
    score_candidate,
)
from apps.sunat.models import (
    ComprobanteSunat,
    EstadoPagoComprobante,
    EstadoSunatComprobante,
    TipoRegistro,
)
from apps.vouchers.models import (
    DireccionVoucher,
    EstadoConciliacionVoucher,
    VoucherPago,
)

_ZERO = Decimal("0.00")


class ReconcileStatus(StrEnum):
    CONCILIADO = "CONCILIADO"
    REVISION_MANUAL = "REVISION_MANUAL"
    OMITIDO = "OMITIDO"


@dataclass(frozen=True, slots=True)
class ReconcileResult:
    voucher_id: int
    status: ReconcileStatus
    motivo: str
    score: Decimal | None = None
    allocation_ids: tuple[int, ...] = ()


@dataclass(slots=True)
class ReconcileBatchStats:
    procesados: int = 0
    conciliados: int = 0
    revision_manual: int = 0
    omitidos: int = 0
    errores: list[str] = field(default_factory=list)


class ReconciliationMatcher:
    def __init__(self, config: ScoringConfig | None = None) -> None:
        self._config = config or ScoringConfig()

    def reconcile_company(self, company: Company, *, batch_size: int = 200) -> ReconcileBatchStats:
        stats = ReconcileBatchStats()
        vouchers = list(
            VoucherPago.objects.filter(
                company=company,
                validacion_ok=True,
                estado_conciliacion__in=[
                    EstadoConciliacionVoucher.PENDIENTE,
                    EstadoConciliacionVoucher.PARCIAL,
                ],
            ).order_by("fecha_pago", "id")[:batch_size]
        )
        for voucher in vouchers:
            stats.procesados += 1
            try:
                res = self.reconcile_voucher(voucher)
            except Exception as exc:
                stats.errores.append(f"Voucher #{voucher.pk}: {exc}")
                continue
            if res.status is ReconcileStatus.CONCILIADO:
                stats.conciliados += 1
            elif res.status is ReconcileStatus.REVISION_MANUAL:
                stats.revision_manual += 1
            else:
                stats.omitidos += 1
        return stats

    def reconcile_voucher(self, voucher: VoucherPago) -> ReconcileResult:
        if not voucher.validacion_ok:
            return self._send_to_review(voucher, "Voucher no aprobó validación determinística", ())
        if not voucher.direccion:
            return self._send_to_review(voucher, "Dirección del voucher no definida (EGRESO/INGRESO)", ())

        saldo_disponible = compute_voucher_available(voucher)
        if saldo_disponible <= self._config.amount_tolerance:
            return ReconcileResult(voucher.pk, ReconcileStatus.OMITIDO, "Voucher ya aplicado totalmente")

        registro = TipoRegistro.COMPRA if voucher.direccion == DireccionVoucher.EGRESO else TipoRegistro.VENTA
        fecha_desde = voucher.fecha_pago - timedelta(days=self._config.days_after)
        fecha_hasta = voucher.fecha_pago + timedelta(days=self._config.days_before)

        comprobantes_qs = (
            ComprobanteSunat.objects.filter(
                company_id=voucher.company_id,
                registro=registro,
                estado_pago__in=[EstadoPagoComprobante.PENDIENTE, EstadoPagoComprobante.PARCIAL],
                fecha_emision__range=(fecha_desde, fecha_hasta),
            )
            .exclude(estado_sunat=EstadoSunatComprobante.ANULADO)
            .exclude(tipo_comprobante__in=["07", "08"])
        )

        voucher_summary = _build_voucher_summary(voucher, saldo_disponible)
        scored_with_rates: list[tuple[ScoredCandidate, Decimal | None, Decimal]] = []

        for comp in comprobantes_qs:
            balance = compute_comprobante_balance(comp)
            if balance.saldo_pendiente <= _ZERO:
                continue

            rate = resolve_exchange_rate(
                fecha=voucher.fecha_pago,
                moneda_voucher=voucher.moneda,
                moneda_comprobante=comp.moneda,
                fallback_rate=comp.tipo_cambio,
            )
            monto_en_comp = convert_amount(
                saldo_disponible,
                moneda_origen=voucher.moneda,
                moneda_destino=comp.moneda,
                tipo_cambio=rate,
            )
            if monto_en_comp is None:
                continue

            comp_summary = ComprobanteSummary(
                id=comp.pk,
                serie=comp.serie,
                numero=comp.numero,
                fecha_emision=comp.fecha_emision,
                fecha_vencimiento=comp.fecha_vencimiento,
                ruc_contraparte=comp.ruc_contraparte,
                razon_social_contraparte=comp.razon_social_contraparte,
                moneda=comp.moneda,
                importe_total=comp.importe_total,
                saldo_pendiente=balance.saldo_pendiente,
                tiene_pagos_previos=balance.total_pagado > _ZERO,
                monto_detraccion=comp.monto_detraccion,
            )
            candidate = score_candidate(
                voucher_summary,
                comp_summary,
                self._config,
                monto_en_moneda_comprobante=monto_en_comp,
            )
            if candidate is not None:
                scored_with_rates.append((candidate, rate, monto_en_comp))

        if not scored_with_rates:
            return self._send_to_review(
                voucher,
                f"Sin comprobantes {registro} pendientes compatibles en ventana de fechas",
                (),
            )

        scored_with_rates.sort(
            key=lambda entry: (
                -entry[0].score,
                entry[0].comprobante.fecha_emision,
                entry[0].comprobante.id,
            )
        )
        candidates = [entry[0] for entry in scored_with_rates]
        top_candidates = tuple(candidates[:5])
        best, best_rate, best_monto_comp = scored_with_rates[0]
        second = candidates[1] if len(candidates) > 1 else None

        # 1) Match único: exige score >= 85 y sin empate entre dos comprobantes.
        if best.amount_match in (AmountMatch.EXACT, AmountMatch.NET_DETRACCION):
            if best.score >= self._config.auto_threshold:
                if second is not None and (best.score - second.score) < self._config.min_tie_margin:
                    return self._send_to_review(
                        voucher,
                        f"Empate entre {best.comprobante.referencia} ({best.score}) y "
                        f"{second.comprobante.referencia} ({second.score})",
                        top_candidates,
                        score=best.score,
                    )
                req = AllocationRequest(
                    comprobante_id=best.comprobante.id,
                    monto_aplicado=min(best_monto_comp, best.comprobante.saldo_pendiente),
                    monto_voucher_aplicado=saldo_disponible,
                    tipo_cambio_aplicado=best_rate,
                    score=best.score,
                    observacion=(
                        f"Auto-conciliado ({best.amount_match.value}) con {best.comprobante.referencia}"
                    ),
                )
                return self._apply_or_review(voucher, (req,), top_candidates, best.score)

            return self._send_to_review(
                voucher,
                f"Puntaje insuficiente ({best.score} < {self._config.auto_threshold}) "
                f"para {best.comprobante.referencia}",
                top_candidates,
                score=best.score,
            )

        # 2) Pago parcial o FIFO de múltiples facturas de una misma contraparte identificada con certeza.
        grouped = self._try_counterparty_allocation(voucher, saldo_disponible, scored_with_rates)
        if grouped is not None:
            reqs, score_ref = grouped
            return self._apply_or_review(voucher, reqs, top_candidates, score_ref)

        return self._send_to_review(
            voucher,
            f"Coincidencia ambigua o sobrepago (mejor candidato {best.comprobante.referencia}, "
            f"score {best.score})",
            top_candidates,
            score=best.score,
        )

    def _try_counterparty_allocation(
        self,
        voucher: VoucherPago,
        saldo_disponible: Decimal,
        entries: Sequence[tuple[ScoredCandidate, Decimal | None, Decimal]],
    ) -> tuple[tuple[AllocationRequest, ...], Decimal] | None:
        # Solo aplica en misma moneda para pagos parciales/FIFO automáticos.
        strong = [
            entry
            for entry in entries
            if entry[0].identity_strong and entry[0].comprobante.moneda == voucher.moneda
        ]
        if not strong:
            return None

        counterparties = {
            entry[0].comprobante.ruc_contraparte or (entry[0].comprobante.razon_social_contraparte or "")
            for entry in strong
        }
        if len(counterparties) != 1:
            return None

        ordered = sorted(strong, key=lambda e: (e[0].comprobante.fecha_emision, e[0].comprobante.id))
        best_score = max(e[0].score for e in strong)
        tolerance = self._config.amount_tolerance

        # Pago parcial sobre un único comprobante pendiente de la contraparte
        if len(ordered) == 1:
            only = ordered[0][0]
            if only.amount_match is not AmountMatch.PARTIAL:
                return None
            req = AllocationRequest(
                comprobante_id=only.comprobante.id,
                monto_aplicado=saldo_disponible,
                monto_voucher_aplicado=saldo_disponible,
                score=best_score,
                observacion=f"Pago parcial automático de {only.comprobante.referencia}",
            )
            return (req,), best_score

        # Pago FIFO exacto que cubre 2+ comprobantes de la misma contraparte
        reqs: list[AllocationRequest] = []
        aplicado = _ZERO
        for candidate, _, _ in ordered:
            restante = saldo_disponible - aplicado
            if restante <= tolerance:
                break
            saldo_comp = candidate.comprobante.saldo_pendiente
            if saldo_comp > restante + tolerance:
                return None
            asignado = min(saldo_comp, restante)
            reqs.append(
                AllocationRequest(
                    comprobante_id=candidate.comprobante.id,
                    monto_aplicado=asignado,
                    monto_voucher_aplicado=asignado,
                    score=best_score,
                    observacion=f"Pago FIFO automático de {candidate.comprobante.referencia}",
                )
            )
            aplicado += asignado

        if not reqs or abs(saldo_disponible - aplicado) > tolerance:
            return None
        return tuple(reqs), best_score

    def _apply_or_review(
        self,
        voucher: VoucherPago,
        requests: Sequence[AllocationRequest],
        candidates: Sequence[ScoredCandidate],
        score: Decimal,
    ) -> ReconcileResult:
        try:
            allocs = apply_allocations(
                voucher_id=voucher.pk,
                requests=requests,
                metodo=MetodoConciliacion.AUTOMATICO,
                tolerance=self._config.amount_tolerance,
            )
        except AllocationConflictError as exc:
            return self._send_to_review(voucher, f"Conflicto al conciliar: {exc}", candidates, score=score)

        return ReconcileResult(
            voucher_id=voucher.pk,
            status=ReconcileStatus.CONCILIADO,
            motivo=f"Aplicado a {len(allocs)} comprobante(s)",
            score=score,
            allocation_ids=tuple(a.pk for a in allocs),
        )

    def _send_to_review(
        self,
        voucher: VoucherPago,
        motivo: str,
        candidates: Sequence[ScoredCandidate],
        *,
        score: Decimal | None = None,
    ) -> ReconcileResult:
        ReviewQueueItem.enqueue(
            company=voucher.company,
            entidad_tipo=TipoEntidadRevision.VOUCHER,
            entidad_id=voucher.pk,
            motivo=motivo,
            candidatos=[c.to_dict() for c in candidates],
        )
        if voucher.estado_conciliacion != EstadoConciliacionVoucher.REVISION_MANUAL:
            voucher.estado_conciliacion = EstadoConciliacionVoucher.REVISION_MANUAL
            voucher.save(update_fields=["estado_conciliacion"])
        return ReconcileResult(
            voucher_id=voucher.pk,
            status=ReconcileStatus.REVISION_MANUAL,
            motivo=motivo,
            score=score,
        )


def _build_voucher_summary(voucher: VoucherPago, saldo_disponible: Decimal) -> VoucherSummary:
    raw = voucher.json_crudo if isinstance(voucher.json_crudo, dict) else {}
    doc_contraparte: str | None = None
    if voucher.direccion == DireccionVoucher.INGRESO:
        doc_contraparte = raw.get("documento_origen")
    elif voucher.direccion == DireccionVoucher.EGRESO:
        doc_contraparte = raw.get("documento_destino")

    if doc_contraparte is not None:
        doc_contraparte = "".join(ch for ch in str(doc_contraparte) if ch.isdigit()) or None

    observaciones = raw.get("observaciones")
    return VoucherSummary(
        id=voucher.pk,
        fecha_pago=voucher.fecha_pago,
        moneda=voucher.moneda,
        saldo_disponible=saldo_disponible,
        titular_contraparte=voucher.titular_origen_destino,
        documento_contraparte=doc_contraparte,
        referencia_texto=str(observaciones) if observaciones else None,
    )
