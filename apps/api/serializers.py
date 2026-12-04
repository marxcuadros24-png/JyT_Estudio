from __future__ import annotations

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.api.permissions import get_user_company_role
from apps.core.models import Company, EstadoJobRun, JobRun
from apps.reconciliation.allocations import compute_comprobante_balance, compute_voucher_available
from apps.reconciliation.models import PaymentAllocation, ReviewQueueItem
from apps.sunat.models import ComprobanteSunat
from apps.vouchers.models import VoucherFile, VoucherPago
from apps.vouchers.validators import validate_ruc_mod11


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class CompanySerializer(serializers.ModelSerializer):
    """DTO de solo lectura: nunca expone secretos ni tokens cifrados; solo indicadores de estado."""

    credenciales_configuradas = serializers.SerializerMethodField()
    ultimo_sync_estado = serializers.SerializerMethodField()
    ultimo_sync_fecha = serializers.SerializerMethodField()
    errores_recientes = serializers.SerializerMethodField()
    rol_usuario = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            "id",
            "ruc",
            "razon_social",
            "activo",
            "creado_en",
            "credenciales_configuradas",
            "ultimo_sync_estado",
            "ultimo_sync_fecha",
            "errores_recientes",
            "rol_usuario",
        ]
        read_only_fields = fields

    def get_credenciales_configuradas(self, obj: Company) -> bool:
        return bool(
            obj.sunat_client_id_enc
            and obj.sunat_client_secret_enc
            and obj.sunat_user_enc
            and obj.sunat_pass_enc
        )

    def _last_sire(self, obj: Company) -> JobRun | None:
        cache: dict[int, JobRun | None] = self.context.setdefault("_last_sire_cache", {})
        if obj.pk not in cache:
            cache[obj.pk] = (
                JobRun.objects.filter(company=obj, job_name="sire_sync").order_by("-iniciado_en").first()
            )
        return cache[obj.pk]

    def get_ultimo_sync_estado(self, obj: Company) -> str | None:
        last = self._last_sire(obj)
        return last.estado if last else None

    def get_ultimo_sync_fecha(self, obj: Company) -> str | None:
        last = self._last_sire(obj)
        return last.iniciado_en.isoformat() if last else None

    def get_errores_recientes(self, obj: Company) -> int:
        errors_map: dict[int, int] | None = self.context.get("_errors_count_map")
        if errors_map is not None:
            return errors_map.get(obj.pk, 0)
        return JobRun.objects.filter(company=obj, estado=EstadoJobRun.ERROR, alerta_enviada=False).count()

    def get_rol_usuario(self, obj: Company) -> str | None:
        roles_map: dict[int, str | None] | None = self.context.get("_roles_map")
        if roles_map is not None:
            return roles_map.get(obj.pk)
        request = self.context.get("request")
        if request is None:
            return None
        return get_user_company_role(request.user, obj)


class CompanyWriteSerializer(serializers.Serializer):
    ruc = serializers.CharField(max_length=11)
    razon_social = serializers.CharField(max_length=255)
    client_id = serializers.CharField(required=False, allow_blank=False, write_only=True)
    client_secret = serializers.CharField(required=False, allow_blank=False, write_only=True)
    usuario_sol = serializers.CharField(required=False, allow_blank=False, write_only=True)
    clave_sol = serializers.CharField(required=False, allow_blank=False, write_only=True)
    activo = serializers.BooleanField(default=True)

    def validate_ruc(self, value: str) -> str:
        cleaned = value.strip()
        if not validate_ruc_mod11(cleaned):
            raise serializers.ValidationError("RUC inválido según dígito verificador módulo 11.")
        return cleaned

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if self.instance is None:
            for field in ("client_id", "client_secret", "usuario_sol", "clave_sol"):
                if not attrs.get(field):
                    raise serializers.ValidationError({field: "Obligatorio al registrar la empresa."})
        return attrs


class ComprobanteSerializer(serializers.ModelSerializer):
    referencia = serializers.CharField(read_only=True)
    notas_credito = serializers.SerializerMethodField()
    importe_exigible = serializers.SerializerMethodField()
    total_pagado = serializers.SerializerMethodField()
    saldo_pendiente = serializers.SerializerMethodField()

    class Meta:
        model = ComprobanteSunat
        fields = [
            "id",
            "registro",
            "periodo",
            "tipo_comprobante",
            "serie",
            "numero",
            "referencia",
            "fecha_emision",
            "fecha_vencimiento",
            "ruc_contraparte",
            "razon_social_contraparte",
            "moneda",
            "tipo_cambio",
            "base_imponible",
            "igv",
            "importe_total",
            "monto_detraccion",
            "monto_retencion",
            "monto_percepcion",
            "doc_modificado_tipo",
            "doc_modificado_serie",
            "doc_modificado_numero",
            "estado_sunat",
            "estado_pago",
            "notas_credito",
            "importe_exigible",
            "total_pagado",
            "saldo_pendiente",
        ]

    def _balance(self, obj: ComprobanteSunat) -> Any:
        cache: dict[int, Any] = self.context.setdefault("_balance_cache", {})
        if obj.pk not in cache:
            cache[obj.pk] = compute_comprobante_balance(obj)
        return cache[obj.pk]

    def get_notas_credito(self, obj: ComprobanteSunat) -> str:
        return str(self._balance(obj).notas_credito)

    def get_importe_exigible(self, obj: ComprobanteSunat) -> str:
        return str(self._balance(obj).importe_exigible)

    def get_total_pagado(self, obj: ComprobanteSunat) -> str:
        return str(self._balance(obj).total_pagado)

    def get_saldo_pendiente(self, obj: ComprobanteSunat) -> str:
        return str(self._balance(obj).saldo_pendiente)


class VoucherSerializer(serializers.ModelSerializer):
    saldo_disponible = serializers.SerializerMethodField()

    class Meta:
        model = VoucherPago
        fields = [
            "id",
            "file_sha256",
            "direccion",
            "entidad",
            "numero_operacion",
            "fecha_pago",
            "moneda",
            "monto",
            "saldo_disponible",
            "titular_origen_destino",
            "cuenta_destino_masked",
            "validacion_ok",
            "estado_conciliacion",
            "creado_en",
        ]

    def get_saldo_disponible(self, obj: VoucherPago) -> str:
        cache: dict[int, Decimal] | None = self.context.get("_available_cache")
        if cache is not None and obj.pk in cache:
            return str(cache[obj.pk])
        return str(compute_voucher_available(obj))


class VoucherFileStatusSerializer(serializers.ModelSerializer):
    vouchers_count = serializers.SerializerMethodField()

    class Meta:
        model = VoucherFile
        fields = [
            "id",
            "nombre",
            "file_sha256",
            "mime_type",
            "tamano_bytes",
            "estado",
            "detalle_error",
            "vouchers_count",
            "creado_en",
        ]

    def get_vouchers_count(self, obj: VoucherFile) -> int:
        return obj.vouchers.count()


class PaymentAllocationSerializer(serializers.ModelSerializer):
    comprobante_referencia = serializers.CharField(source="comprobante.referencia", read_only=True)
    comprobante_contraparte = serializers.CharField(
        source="comprobante.razon_social_contraparte", read_only=True
    )
    voucher_entidad = serializers.CharField(source="voucher.entidad", read_only=True)
    voucher_operacion = serializers.CharField(source="voucher.numero_operacion", read_only=True)
    voucher_fecha = serializers.DateField(source="voucher.fecha_pago", read_only=True)
    creado_por_username = serializers.CharField(source="creado_por.username", read_only=True, default=None)
    anulada_por_username = serializers.CharField(source="anulada_por.username", read_only=True, default=None)

    class Meta:
        model = PaymentAllocation
        fields = [
            "id",
            "comprobante_id",
            "comprobante_referencia",
            "comprobante_contraparte",
            "voucher_id",
            "voucher_entidad",
            "voucher_operacion",
            "voucher_fecha",
            "moneda_comprobante",
            "moneda_voucher",
            "monto_aplicado",
            "monto_voucher_aplicado",
            "tipo_cambio_aplicado",
            "score",
            "metodo",
            "observacion",
            "activa",
            "creado_por_username",
            "creado_en",
            "anulada_at",
            "anulada_por_username",
            "motivo_anulacion",
        ]


class CancelAllocationSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class ReviewQueueItemSerializer(serializers.ModelSerializer):
    voucher = serializers.SerializerMethodField()
    candidatos_json = serializers.SerializerMethodField()
    resuelto_por_username = serializers.CharField(
        source="resuelto_por.username", read_only=True, default=None
    )

    class Meta:
        model = ReviewQueueItem
        fields = [
            "id",
            "entidad_tipo",
            "entidad_id",
            "motivo",
            "candidatos_json",
            "resuelto",
            "version",
            "resuelto_en",
            "resuelto_por_username",
            "creado_en",
            "voucher",
        ]

    def _voucher_obj(self, obj: ReviewQueueItem) -> VoucherPago | None:
        if obj.entidad_tipo != "VOUCHER":
            return None
        vouchers_map: dict[int, VoucherPago] = self.context.get("vouchers_map", {})
        return vouchers_map.get(obj.entidad_id)

    def get_voucher(self, obj: ReviewQueueItem) -> dict[str, Any] | None:
        voucher = self._voucher_obj(obj)
        if voucher is None:
            return None
        return dict(VoucherSerializer(voucher).data)

    def get_candidatos_json(self, obj: ReviewQueueItem) -> list[dict[str, Any]] | None:
        """Enriquece cada candidato con monto_sugerido calculado en Decimal en el servidor."""
        if not obj.candidatos_json:
            return obj.candidatos_json
        voucher = self._voucher_obj(obj)
        voucher_disp = compute_voucher_available(voucher) if voucher is not None else None
        enriched: list[dict[str, Any]] = []
        for cand in obj.candidatos_json:
            item = dict(cand)
            try:
                comp_saldo = Decimal(str(item.get("saldo_pendiente", "0.00")))
                suggested = min(voucher_disp, comp_saldo) if voucher_disp is not None else comp_saldo
                item["monto_sugerido"] = f"{suggested:.2f}"
            except Exception:
                item["monto_sugerido"] = str(item.get("saldo_pendiente", "0.00"))
            enriched.append(item)
        return enriched


class ManualReconcileSerializer(serializers.Serializer):
    comprobante_id = serializers.IntegerField(min_value=1)
    monto_aplicado = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    version = serializers.IntegerField(min_value=1)
    observacion = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class ResolveReviewSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)


class JobRunSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobRun
        fields = [
            "id",
            "job_name",
            "estado",
            "registros_procesados",
            "detalle",
            "alerta_enviada",
            "iniciado_en",
            "finalizado_en",
        ]


class TriggerJobSerializer(serializers.Serializer):
    job = serializers.ChoiceField(choices=["sire", "vouchers", "reconcile"])
    periodo = serializers.RegexField(regex=r"^\d{4}(0[1-9]|1[0-2])$", required=False)
