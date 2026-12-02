from __future__ import annotations

from django.contrib import admin
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.reconciliation.allocations import cancel_allocation
from apps.reconciliation.models import PaymentAllocation, ReviewQueueItem


@admin.register(PaymentAllocation)
class PaymentAllocationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "company",
        "comprobante",
        "voucher",
        "moneda_comprobante",
        "monto_aplicado",
        "score",
        "metodo",
        "activa",
        "creado_en",
    )
    list_filter = ("company", "metodo", "activa", "moneda_comprobante")
    readonly_fields = ("creado_en", "anulada_at")
    list_select_related = ("company", "comprobante", "voucher", "creado_por", "anulada_por")
    actions = ["anular_conciliaciones"]

    @admin.action(description="Anular conciliaciones seleccionadas (soft-cancel)")
    def anular_conciliaciones(self, request: HttpRequest, queryset: QuerySet[PaymentAllocation]) -> None:
        count = 0
        for alloc in queryset.filter(activa=True):
            cancel_allocation(alloc.pk, usuario=request.user, motivo="Anulado desde Django Admin")
            count += 1
        self.message_user(request, f"{count} conciliación(es) anulada(s).")


@admin.register(ReviewQueueItem)
class ReviewQueueItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "company",
        "entidad_tipo",
        "entidad_id",
        "motivo",
        "resuelto",
        "resuelto_por",
        "creado_en",
    )
    list_filter = ("company", "entidad_tipo", "resuelto")
    search_fields = ("motivo",)
    readonly_fields = ("creado_en", "resuelto_en")
    list_select_related = ("company", "resuelto_por")
    actions = ["marcar_resueltas"]

    @admin.action(description="Marcar revisiones seleccionadas como resueltas")
    def marcar_resueltas(self, request: HttpRequest, queryset: QuerySet[ReviewQueueItem]) -> None:
        count = 0
        for item in queryset.filter(resuelto=False):
            item.resolve(usuario=request.user)
            count += 1
        self.message_user(request, f"{count} revisión(es) marcada(s) como resuelta(s).")
