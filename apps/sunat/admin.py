from __future__ import annotations

from django.contrib import admin

from apps.sunat.models import ComprobanteSunat, SireTicket


@admin.register(SireTicket)
class SireTicketAdmin(admin.ModelAdmin):
    list_display = (
        "ticket_id",
        "company",
        "registro",
        "periodo",
        "estado",
        "intentos",
        "archivo_nombre",
        "actualizado_en",
    )
    list_filter = ("estado", "registro", "periodo", "company")
    search_fields = ("ticket_id", "archivo_nombre", "ultimo_error")
    readonly_fields = ("creado_en", "actualizado_en")


@admin.register(ComprobanteSunat)
class ComprobanteSunatAdmin(admin.ModelAdmin):
    list_display = (
        "referencia",
        "company",
        "registro",
        "periodo",
        "tipo_comprobante",
        "fecha_emision",
        "ruc_contraparte",
        "razon_social_contraparte",
        "moneda",
        "importe_total",
        "estado_sunat",
        "estado_pago",
    )
    list_filter = (
        "company",
        "registro",
        "periodo",
        "tipo_comprobante",
        "moneda",
        "estado_sunat",
        "estado_pago",
    )
    search_fields = ("serie", "numero", "ruc_contraparte", "razon_social_contraparte")
    date_hierarchy = "fecha_emision"
    list_select_related = ("company",)
