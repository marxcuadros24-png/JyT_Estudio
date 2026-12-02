from __future__ import annotations

from django.contrib import admin

from apps.vouchers.models import VoucherFile, VoucherPago


@admin.register(VoucherFile)
class VoucherFileAdmin(admin.ModelAdmin):
    list_display = ("id", "company", "nombre", "fuente", "estado", "tamano_bytes", "creado_en")
    list_filter = ("company", "estado", "fuente")
    search_fields = ("nombre", "file_sha256", "storage_uri")
    readonly_fields = ("file_sha256", "creado_en")
    list_select_related = ("company",)


@admin.register(VoucherPago)
class VoucherPagoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "company",
        "direccion",
        "entidad",
        "numero_operacion",
        "fecha_pago",
        "moneda",
        "monto",
        "titular_origen_destino",
        "validacion_ok",
        "estado_conciliacion",
    )
    list_filter = (
        "company",
        "direccion",
        "entidad",
        "moneda",
        "validacion_ok",
        "estado_conciliacion",
    )
    search_fields = ("numero_operacion", "titular_origen_destino", "file_sha256")
    date_hierarchy = "fecha_pago"
    readonly_fields = ("file_sha256", "creado_en")
    list_select_related = ("company", "voucher_file")
