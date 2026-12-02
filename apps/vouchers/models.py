from __future__ import annotations

from django.db import models
from django.db.models import Q

from apps.core.models import Company, Moneda


class DireccionVoucher(models.TextChoices):
    EGRESO = "EGRESO", "Egreso (Pago a proveedor)"
    INGRESO = "INGRESO", "Ingreso (Cobro de cliente)"


class EntidadFinanciera(models.TextChoices):
    BCP = "BCP", "BCP"
    BBVA = "BBVA", "BBVA"
    INTERBANK = "INTERBANK", "Interbank"
    SCOTIABANK = "SCOTIABANK", "Scotiabank"
    YAPE = "YAPE", "Yape"
    PLIN = "PLIN", "Plin"
    BANBIF = "BANBIF", "BanBif"
    PICHINCHA = "PICHINCHA", "Banco Pichincha"
    BN = "BN", "Banco de la Nación"
    OTRO = "OTRO", "Otro"


class FuenteVoucher(models.TextChoices):
    CARPETA = "CARPETA", "Carpeta local"
    TELEGRAM = "TELEGRAM", "Telegram"
    CORREO = "CORREO", "Correo"
    MANUAL = "MANUAL", "Carga manual"


class EstadoArchivoVoucher(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    PROCESADO = "PROCESADO", "Procesado"
    RECHAZADO = "RECHAZADO", "Rechazado"


class EstadoConciliacionVoucher(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente"
    PARCIAL = "PARCIAL", "Parcial"
    CONCILIADO = "CONCILIADO", "Conciliado"
    REVISION_MANUAL = "REVISION_MANUAL", "Revisión manual"


class VoucherFile(models.Model):
    """Archivo original ingerido. Permite relación 1:N hacia VoucherPago (PDFs multipago)."""

    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="voucher_files")
    file_sha256 = models.CharField(max_length=64)
    nombre = models.CharField(max_length=255)
    storage_uri = models.CharField(max_length=500)
    mime_type = models.CharField(max_length=100)
    tamano_bytes = models.BigIntegerField(default=0)
    fuente = models.CharField(max_length=20, choices=FuenteVoucher.choices, default=FuenteVoucher.CARPETA)
    estado = models.CharField(
        max_length=20, choices=EstadoArchivoVoucher.choices, default=EstadoArchivoVoucher.PENDIENTE
    )
    detalle_error = models.CharField(max_length=500, null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "voucher_files"
        verbose_name = "Archivo de Voucher"
        verbose_name_plural = "Archivos de Vouchers"
        ordering = ["-creado_en"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "file_sha256"], name="uq_voucher_files_company_sha256"
            ),
            models.CheckConstraint(
                condition=Q(tamano_bytes__gte=0), name="ck_voucher_files_tamano_no_negativo"
            ),
        ]
        indexes = [
            models.Index(fields=["company", "estado"], name="ix_voucher_files_comp_estado"),
        ]

    def __str__(self) -> str:
        return f"{self.nombre} [{self.estado}]"


class VoucherPago(models.Model):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="vouchers")
    voucher_file = models.ForeignKey(
        VoucherFile, on_delete=models.SET_NULL, null=True, blank=True, related_name="vouchers"
    )
    file_sha256 = models.CharField(max_length=64)
    direccion = models.CharField(max_length=10, choices=DireccionVoucher.choices, null=True, blank=True)
    entidad = models.CharField(max_length=30, choices=EntidadFinanciera.choices)
    numero_operacion = models.CharField(max_length=40, null=True, blank=True)
    fecha_pago = models.DateField()
    moneda = models.CharField(max_length=3, choices=Moneda.choices, default=Moneda.PEN)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    titular_origen_destino = models.CharField(max_length=255, null=True, blank=True)
    cuenta_destino_masked = models.CharField(max_length=40, null=True, blank=True)
    archivo_ruta = models.CharField(max_length=500)
    json_crudo = models.JSONField(null=True, blank=True)
    validacion_ok = models.BooleanField(default=False)
    estado_conciliacion = models.CharField(
        max_length=20,
        choices=EstadoConciliacionVoucher.choices,
        default=EstadoConciliacionVoucher.PENDIENTE,
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "vouchers_pago"
        verbose_name = "Voucher de Pago"
        verbose_name_plural = "Vouchers de Pago"
        ordering = ["-fecha_pago", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "entidad", "numero_operacion", "fecha_pago", "monto"],
                name="uq_vouchers_pago_operacion",
            ),
            models.CheckConstraint(condition=Q(monto__gt=0), name="ck_vouchers_pago_monto_positivo"),
        ]
        indexes = [
            models.Index(
                fields=["company", "estado_conciliacion", "fecha_pago"],
                name="ix_vouchers_pago_estado",
            ),
        ]

    def __str__(self) -> str:
        op = self.numero_operacion or "SIN-OP"
        return f"{self.entidad} {op} ({self.moneda} {self.monto} - {self.fecha_pago})"
