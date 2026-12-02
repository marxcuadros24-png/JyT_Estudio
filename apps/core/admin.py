from __future__ import annotations

from typing import Any

from django import forms
from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse

from apps.core.models import Company, CompanyMembership, ExchangeRate, JobRun
from apps.reconciliation.excel_report import build_company_report_bytes, default_report_filename
from apps.vouchers.validators import validate_ruc_mod11


class CompanyAdminForm(forms.ModelForm):
    """Formulario seguro: cifra credenciales SUNAT sin mostrar nunca los valores guardados."""

    client_id = forms.CharField(
        required=False,
        label="SUNAT Client ID",
        help_text="Dejar vacío al editar para mantener el valor cifrado actual.",
    )
    client_secret = forms.CharField(
        required=False,
        label="SUNAT Client Secret",
        widget=forms.PasswordInput(render_value=False),
        help_text="Dejar vacío al editar para mantener el secreto actual.",
    )
    usuario_sol = forms.CharField(
        required=False,
        label="Usuario SOL (sin RUC)",
        help_text="Dejar vacío al editar para mantener el valor actual.",
    )
    clave_sol = forms.CharField(
        required=False,
        label="Clave SOL",
        widget=forms.PasswordInput(render_value=False),
        help_text="Dejar vacío al editar para mantener la clave actual.",
    )

    class Meta:
        model = Company
        fields = ["ruc", "razon_social", "activo"]

    def clean_ruc(self) -> str:
        ruc = str(self.cleaned_data["ruc"]).strip()
        if not validate_ruc_mod11(ruc):
            raise forms.ValidationError("RUC inválido según dígito verificador módulo 11 de SUNAT.")
        return ruc

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        if self.instance.pk is None:
            for field in ("client_id", "client_secret", "usuario_sol", "clave_sol"):
                if not cleaned.get(field):
                    self.add_error(field, "Obligatorio al registrar una nueva empresa.")
        return cleaned

    def save(self, commit: bool = True) -> Company:
        company: Company = super().save(commit=False)
        client_id = self.cleaned_data.get("client_id")
        client_secret = self.cleaned_data.get("client_secret")
        usuario_sol = self.cleaned_data.get("usuario_sol")
        clave_sol = self.cleaned_data.get("clave_sol")

        if any((client_id, client_secret, usuario_sol, clave_sol)):
            if company.pk is not None and not all((client_id, client_secret, usuario_sol, clave_sol)):
                current = company.get_sunat_credentials()
                client_id = client_id or current.client_id
                client_secret = client_secret or current.client_secret
                usuario_sol = usuario_sol or current.usuario_sol
                clave_sol = clave_sol or current.clave_sol
            company.set_sunat_credentials(
                client_id=str(client_id),
                client_secret=str(client_secret),
                usuario_sol=str(usuario_sol),
                clave_sol=str(clave_sol),
            )
        if commit:
            company.save()
        return company


class CompanyMembershipInline(admin.TabularInline):
    model = CompanyMembership
    extra = 1
    autocomplete_fields = ("user",)


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    form = CompanyAdminForm
    inlines = [CompanyMembershipInline]
    list_display = ("id", "ruc", "razon_social", "activo", "creado_en")
    list_filter = ("activo",)
    search_fields = ("ruc", "razon_social")
    readonly_fields = ("creado_en",)
    actions = ["descargar_reporte_excel"]

    @admin.action(description="Descargar reporte contable (.xlsx)")
    def descargar_reporte_excel(
        self, request: HttpRequest, queryset: QuerySet[Company]
    ) -> HttpResponse | None:
        if queryset.count() != 1:
            self.message_user(
                request,
                "Seleccione exactamente una empresa para descargar su reporte Excel.",
                level=messages.WARNING,
            )
            return None
        company = queryset.first()
        assert company is not None
        content = build_company_report_bytes(company)
        filename = default_report_filename(company)
        response = HttpResponse(
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


@admin.register(ExchangeRate)
class ExchangeRateAdmin(admin.ModelAdmin):
    list_display = ("fecha", "moneda_origen", "moneda_destino", "compra", "venta", "fuente")
    list_filter = ("moneda_origen", "moneda_destino", "fuente")
    date_hierarchy = "fecha"


@admin.register(JobRun)
class JobRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "job_name",
        "company",
        "estado",
        "registros_procesados",
        "alerta_enviada",
        "iniciado_en",
        "finalizado_en",
    )
    list_filter = ("estado", "job_name", "alerta_enviada", "company")
    search_fields = ("job_name", "detalle", "error_fingerprint")
    readonly_fields = (
        "company",
        "job_name",
        "estado",
        "registros_procesados",
        "detalle",
        "error_fingerprint",
        "alerta_enviada",
        "iniciado_en",
        "finalizado_en",
    )
