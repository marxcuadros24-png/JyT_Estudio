from __future__ import annotations

from django.db import transaction

from apps.core.models import Company
from apps.reconciliation.models import ReviewQueueItem, TipoEntidadRevision
from apps.vouchers.models import (
    EstadoConciliacionVoucher,
    VoucherFile,
    VoucherPago,
)
from apps.vouchers.schemas import NormalizedVoucher, ValidationResult


@transaction.atomic
def save_extracted_voucher(
    *,
    company: Company,
    voucher_file: VoucherFile,
    voucher: NormalizedVoucher,
    validation: ValidationResult,
) -> tuple[VoucherPago, bool]:
    """Persiste un voucher extraído. Ante conflicto de operación lo deriva a review_queue."""
    if voucher.numero_operacion:
        duplicate = VoucherPago.objects.filter(
            company=company,
            entidad=voucher.entidad.value,
            numero_operacion=voucher.numero_operacion,
            fecha_pago=voucher.fecha_pago,
            monto=voucher.monto,
        ).first()
        if duplicate is not None:
            ReviewQueueItem.enqueue(
                company=company,
                entidad_tipo=TipoEntidadRevision.VOUCHER,
                entidad_id=duplicate.pk,
                motivo=(
                    f"Conflicto de operación duplicada ({voucher.entidad.value} "
                    f"{voucher.numero_operacion}) desde archivo '{voucher_file.nombre}'"
                ),
            )
            return duplicate, False

    estado = (
        EstadoConciliacionVoucher.PENDIENTE if validation.ok else EstadoConciliacionVoucher.REVISION_MANUAL
    )
    row = VoucherPago.objects.create(
        company=company,
        voucher_file=voucher_file,
        file_sha256=voucher_file.file_sha256,
        direccion=voucher.direccion,
        entidad=voucher.entidad.value,
        numero_operacion=voucher.numero_operacion,
        fecha_pago=voucher.fecha_pago,
        moneda=voucher.moneda,
        monto=voucher.monto,
        titular_origen_destino=(
            voucher.titular_origen_destino[:255] if voucher.titular_origen_destino else None
        ),
        cuenta_destino_masked=voucher.cuenta_destino_masked,
        archivo_ruta=voucher_file.storage_uri,
        json_crudo=voucher.raw_item,
        validacion_ok=validation.ok,
        estado_conciliacion=estado,
    )
    if not validation.ok:
        ReviewQueueItem.enqueue(
            company=company,
            entidad_tipo=TipoEntidadRevision.VOUCHER,
            entidad_id=row.pk,
            motivo=f"Validación fallida: {validation.summary}",
        )
    return row, True
