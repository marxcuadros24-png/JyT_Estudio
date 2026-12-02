from __future__ import annotations

from decimal import Decimal

from django.db import models
from django.db.models import Q

from apps.core.models import Company, Moneda


class TipoRegistro(models.TextChoices):
    COMPRA = "COMPRA", "RCE (Compras)"
    VENTA = "VENTA", "RVIE (Ventas)"


class EstadoTicketSire(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    EN_PROCESO = "EN_PROCESO", "En proceso"
    TERMINADO = "TERMINADO", "Terminado"
    ERROR = "ERROR", "Error"


class EstadoSunatComprobante(models.TextChoices):
    VIGENTE = "VIGENTE", "Vigente"
    ANULADO = "ANULADO", "Anulado"
    RECTIFICADO = "RECTIFICADO", "Rectificado"


class EstadoPagoComprobante(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    PARCIAL = "PARCIAL", "Parcial"
    CONCILIADO = "CONCILIADO", "Conciliado"
    ANULADO = "ANULADO", "Anulado"


class SireTicket(models.Model):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="sire_tickets")
    registro = models.CharField(max_length=10, choices=TipoRegistro.choices)
    periodo = models.CharField(max_length=6)
    ticket_id = models.CharField(max_length=64)
    estado = models.CharField(
        max_length=15,
        choices=EstadoTicketSire.choices,
        default=EstadoTicketSire.PENDIENTE,
    )
    archivo_nombre = models.CharField(max_length=255, null=True, blank=True)
    intentos = models.IntegerField(default=0)
    ultimo_error = models.TextField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sire_tickets"
        verbose_name = "Ticket SIRE"
        verbose_name_plural = "Tickets SIRE"
        ordering = ["-creado_en"]
        constraints = [
            models.UniqueConstraint(fields=["company", "ticket_id"], name="uq_sire_tickets_company_ticket"),
        ]
        indexes = [
            models.Index(fields=["company", "estado"], name="ix_sire_tickets_company_estado"),
            models.Index(fields=["company", "registro", "periodo"], name="ix_sire_tickets_comp_periodo"),
        ]

    def __str__(self) -> str:
        return f"{self.ticket_id} ({self.registro} {self.periodo}) [{self.estado}]"


class ComprobanteSunat(models.Model):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="comprobantes")
    registro = models.CharField(max_length=10, choices=TipoRegistro.choices)
    periodo = models.CharField(max_length=6)
    tipo_comprobante = models.CharField(max_length=2)
    serie = models.CharField(max_length=20)
    numero = models.CharField(max_length=20)
    fecha_emision = models.DateField()
    fecha_vencimiento = models.DateField(null=True, blank=True)
    ruc_contraparte = models.CharField(max_length=15, default="", blank=True)
    razon_social_contraparte = models.CharField(max_length=255, null=True, blank=True)
    moneda = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.PEN)
    tipo_cambio = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    base_imponible = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    igv = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    importe_total = models.DecimalField(max_digits=12, decimal_places=2)
    monto_detraccion = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    monto_retencion = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    monto_percepcion = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    doc_modificado_tipo = models.CharField(max_length=2, null=True, blank=True)
    doc_modificado_serie = models.CharField(max_length=20, null=True, blank=True)
    doc_modificado_numero = models.CharField(max_length=20, null=True, blank=True)
    estado_sunat = models.CharField(
        max_length=15,
        choices=EstadoSunatComprobante.choices,
        default=EstadoSunatComprobante.VIGENTE,
    )
    estado_pago = models.CharField(
        max_length=15,
        choices=EstadoPagoComprobante.choices,
        default=EstadoPagoComprobante.PENDIENTE,
    )
    raw_data = models.JSONField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "comprobantes_sunat"
        verbose_name = "Comprobante SUNAT"
        verbose_name_plural = "Comprobantes SUNAT"
        ordering = ["-fecha_emision", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "company",
                    "registro",
                    "ruc_contraparte",
                    "tipo_comprobante",
                    "serie",
                    "numero",
                ],
                name="uq_comprobantes_sunat_natural_key",
            ),
            models.CheckConstraint(
                condition=Q(monto_detraccion__gte=0) & Q(monto_retencion__gte=0) & Q(monto_percepcion__gte=0),
                name="ck_comprobantes_tributos_no_negativos",
            ),
        ]
        indexes = [
            models.Index(
                fields=["company", "estado_pago", "moneda", "fecha_emision"],
                name="ix_comprobantes_pendientes",
            ),
            models.Index(
                fields=["company", "estado_pago", "ruc_contraparte"],
                name="ix_comprobantes_contraparte",
            ),
            models.Index(
                fields=["company", "estado_pago", "importe_total"],
                name="ix_comprobantes_monto",
            ),
            models.Index(
                fields=[
                    "company",
                    "doc_modificado_tipo",
                    "doc_modificado_serie",
                    "doc_modificado_numero",
                ],
                name="ix_comprobantes_doc_mod",
            ),
        ]

    @property
    def referencia(self) -> str:
        return f"{self.serie}-{self.numero}"

    def __str__(self) -> str:
        return (
            f"[{self.registro}] {self.tipo_comprobante} {self.serie}-{self.numero} "
            f"({self.moneda} {self.importe_total})"
        )
