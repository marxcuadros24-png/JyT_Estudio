from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import Company, Moneda
from apps.sunat.models import ComprobanteSunat
from apps.vouchers.models import VoucherPago


class MetodoConciliacion(models.TextChoices):
    AUTOMATICO = "AUTOMATICO", "Automático"
    MANUAL = "MANUAL", "Manual"


class TipoEntidadRevision(models.TextChoices):
    VOUCHER = "VOUCHER", "Voucher"
    COMPROBANTE = "COMPROBANTE", "Comprobante"


class PaymentAllocation(models.Model):
    """Imputación de pago voucher -> comprobante. Soporta multimoneda y soft-cancel."""

    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="allocations")
    comprobante = models.ForeignKey(ComprobanteSunat, on_delete=models.RESTRICT, related_name="allocations")
    voucher = models.ForeignKey(VoucherPago, on_delete=models.RESTRICT, related_name="allocations")
    moneda_comprobante = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.PEN)
    moneda_voucher = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.PEN)
    monto_aplicado = models.DecimalField(max_digits=12, decimal_places=2)
    monto_voucher_aplicado = models.DecimalField(max_digits=12, decimal_places=2)
    tipo_cambio_aplicado = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    metodo = models.CharField(
        max_length=15, choices=MetodoConciliacion.choices, default=MetodoConciliacion.AUTOMATICO
    )
    observacion = models.CharField(max_length=255, null=True, blank=True)
    # True cuando está activa; None al anular para permitir re-conciliación sin violar el UNIQUE.
    activa = models.BooleanField(null=True, blank=True, default=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="allocations_creadas",
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    anulada_at = models.DateTimeField(null=True, blank=True)
    anulada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="allocations_anuladas",
    )
    motivo_anulacion = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "payment_allocations"
        verbose_name = "Conciliación (Imputación)"
        verbose_name_plural = "Conciliaciones (Imputaciones)"
        ordering = ["-creado_en"]
        constraints = [
            models.UniqueConstraint(
                fields=["comprobante", "voucher", "activa"],
                name="uq_payment_allocations_activa",
            ),
            models.CheckConstraint(
                condition=Q(monto_aplicado__gt=0) & Q(monto_voucher_aplicado__gt=0),
                name="ck_payment_allocations_montos_positivos",
            ),
        ]
        indexes = [
            models.Index(fields=["company"], name="ix_allocations_company"),
            models.Index(fields=["comprobante", "activa"], name="ix_allocations_comp_activa"),
        ]

    def anular(self, *, usuario: Any | None = None, motivo: str = "") -> None:
        self.activa = None
        self.anulada_at = timezone.now()
        self.anulada_por = usuario
        self.motivo_anulacion = motivo[:255] if motivo else None
        self.save(update_fields=["activa", "anulada_at", "anulada_por", "motivo_anulacion"])

    def __str__(self) -> str:
        estado = "ACTIVA" if self.activa else "ANULADA"
        return f"Alloc #{self.pk} [{estado}] {self.moneda_comprobante} {self.monto_aplicado}"


class ReviewQueueItem(models.Model):
    """Cola de revisión manual: historial múltiple con máximo 1 abierta por entidad."""

    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="review_items")
    entidad_tipo = models.CharField(max_length=15, choices=TipoEntidadRevision.choices)
    entidad_id = models.BigIntegerField()
    motivo = models.CharField(max_length=255)
    candidatos_json = models.JSONField(null=True, blank=True)
    resuelto = models.BooleanField(default=False)
    abierta_flag = models.BooleanField(null=True, blank=True, default=True)
    version = models.PositiveIntegerField(default=1)
    resuelto_en = models.DateTimeField(null=True, blank=True)
    resuelto_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="revisiones_resueltas",
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "review_queue"
        verbose_name = "Ítem de Revisión Manual"
        verbose_name_plural = "Cola de Revisión Manual"
        ordering = ["resuelto", "-creado_en"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "entidad_tipo", "entidad_id", "abierta_flag"],
                name="uq_review_queue_una_abierta",
            ),
        ]
        indexes = [
            models.Index(fields=["company", "resuelto"], name="ix_review_queue_comp_resuelto"),
        ]

    @classmethod
    def enqueue(
        cls,
        *,
        company: Company,
        entidad_tipo: TipoEntidadRevision,
        entidad_id: int,
        motivo: str,
        candidatos: list[dict[str, Any]] | None = None,
    ) -> ReviewQueueItem:
        existing = cls.objects.filter(
            company=company,
            entidad_tipo=entidad_tipo,
            entidad_id=entidad_id,
            abierta_flag=True,
        ).first()
        if existing is not None:
            existing.motivo = motivo[:255]
            if candidatos is not None:
                existing.candidatos_json = candidatos
            existing.save(update_fields=["motivo", "candidatos_json"])
            return existing
        return cls.objects.create(
            company=company,
            entidad_tipo=entidad_tipo,
            entidad_id=entidad_id,
            motivo=motivo[:255],
            candidatos_json=candidatos,
            resuelto=False,
            abierta_flag=True,
        )

    def resolve(self, *, usuario: Any | None = None) -> None:
        self.resuelto = True
        self.abierta_flag = None
        self.version += 1
        self.resuelto_en = timezone.now()
        self.resuelto_por = usuario
        self.save(update_fields=["resuelto", "abierta_flag", "version", "resuelto_en", "resuelto_por"])

    def __str__(self) -> str:
        estado = "RESUELTO" if self.resuelto else "ABIERTO"
        return f"[{estado}] {self.entidad_tipo} #{self.entidad_id}: {self.motivo}"
