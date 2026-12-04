"""Adaptadores HTTP RESTful (Clean Architecture) con aislamiento por usuario, control optimista y async."""

from __future__ import annotations

import hashlib
import logging
import re
import threading
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import close_old_connections, transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from google import genai
from rest_framework import permissions, status
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.permissions import authorized_companies_qs, get_authorized_company
from apps.api.serializers import (
    CancelAllocationSerializer,
    CompanySerializer,
    CompanyWriteSerializer,
    ComprobanteSerializer,
    JobRunSerializer,
    LoginSerializer,
    ManualReconcileSerializer,
    PaymentAllocationSerializer,
    ResolveReviewSerializer,
    ReviewQueueItemSerializer,
    TriggerJobSerializer,
    VoucherFileStatusSerializer,
    VoucherSerializer,
)
from apps.core.alerts import compute_error_fingerprint
from apps.core.crypto import CryptoError
from apps.core.jobs import (
    run_reconcile_for_company,
    run_sire_sync_for_company,
    run_voucher_ingest_for_company,
)
from apps.core.models import Company, CompanyMembership, EstadoJobRun, JobRun, RolEmpresa
from apps.reconciliation.allocations import (
    AllocationConflictError,
    AllocationRequest,
    apply_allocations,
    cancel_allocation,
    compute_comprobantes_balances_bulk,
    compute_vouchers_available_bulk,
    convert_amount,
    resolve_exchange_rate,
)
from apps.reconciliation.excel_report import build_company_report_bytes, default_report_filename
from apps.reconciliation.models import (
    MetodoConciliacion,
    PaymentAllocation,
    ReviewQueueItem,
    TipoEntidadRevision,
)
from apps.sunat.models import ComprobanteSunat, EstadoPagoComprobante, EstadoSunatComprobante
from apps.vouchers.base import VoucherDocument, VoucherExtractionError
from apps.vouchers.gemini_extractor import GeminiVoucherExtractor
from apps.vouchers.models import (
    EstadoArchivoVoucher,
    FuenteVoucher,
    VoucherFile,
    VoucherPago,
)
from apps.vouchers.services import save_extracted_voucher
from apps.vouchers.validators import inspect_uploaded_file, validate_voucher

logger = logging.getLogger(__name__)
_ZERO = Decimal("0.00")


def _paginate(
    request: Request, qs: object, default_size: int = 50, max_size: int = 200
) -> tuple[list[object], int, int, int]:
    try:
        page = max(1, int(request.query_params.get("page", "1")))
        page_size = min(max_size, max(1, int(request.query_params.get("page_size", str(default_size)))))
    except ValueError:
        page, page_size = 1, default_size
    total = qs.count()  # type: ignore[attr-defined]
    offset = (page - 1) * page_size
    items = list(qs[offset : offset + page_size])  # type: ignore[index]
    return items, total, page, page_size


class AuthCsrfView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        return Response({"csrfToken": get_token(request._request)})


class AuthLoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request._request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None or not user.is_active:
            return Response(
                {"detail": "Credenciales inválidas o usuario inactivo."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        login(request._request, user)
        return Response(
            {
                "id": user.pk,
                "username": user.get_username(),
                "email": getattr(user, "email", ""),
                "is_staff": user.is_staff,
                "is_superuser": user.is_superuser,
            }
        )


class AuthLogoutView(APIView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        logout(request._request)
        return Response({"detail": "Sesión cerrada."})


class AuthMeView(APIView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        user = request.user
        return Response(
            {
                "id": user.pk,
                "username": user.get_username(),
                "email": getattr(user, "email", ""),
                "is_staff": user.is_staff,
                "is_superuser": user.is_superuser,
            }
        )


class CompanyListCreateView(APIView):
    @extend_schema(operation_id="companies_list", responses={200: CompanySerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = authorized_companies_qs(request.user).order_by("id")
        if request.query_params.get("only_active") == "true":
            qs = qs.filter(activo=True)
        companies = list(qs)
        company_ids = [c.pk for c in companies]

        last_sire_map: dict[int, JobRun | None] = {cid: None for cid in company_ids}
        if company_ids:
            for run in (
                JobRun.objects.filter(company_id__in=company_ids, job_name="sire_sync")
                .order_by("company_id", "-iniciado_en")
                .only("id", "company_id", "estado", "iniciado_en")
            ):
                if last_sire_map[run.company_id] is None:
                    last_sire_map[run.company_id] = run

            errors_rows = (
                JobRun.objects.filter(
                    company_id__in=company_ids,
                    estado=EstadoJobRun.ERROR,
                    alerta_enviada=False,
                )
                .values("company_id")
                .annotate(total=Count("id"))
            )
            errors_count_map = {row["company_id"]: row["total"] for row in errors_rows}

            if request.user.is_superuser:
                roles_map: dict[int, str | None] = {cid: RolEmpresa.ADMIN.value for cid in company_ids}
            else:
                memberships = CompanyMembership.objects.filter(
                    user=request.user, company_id__in=company_ids
                ).values_list("company_id", "rol")
                roles_map = {cid: rol for cid, rol in memberships}
        else:
            errors_count_map = {}
            roles_map = {}

        return Response(
            CompanySerializer(
                companies,
                many=True,
                context={
                    "request": request,
                    "_last_sire_cache": last_sire_map,
                    "_errors_count_map": errors_count_map,
                    "_roles_map": roles_map,
                },
            ).data
        )

    @extend_schema(
        operation_id="companies_create",
        request=CompanyWriteSerializer,
        responses={201: CompanySerializer},
    )
    def post(self, request: Request) -> Response:
        if not (request.user.is_superuser or request.user.is_staff):
            return Response(
                {"detail": "Solo usuarios administradores pueden registrar nuevas empresas."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = CompanyWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if Company.objects.filter(ruc=data["ruc"]).exists():
            return Response(
                {"ruc": ["Ya existe una empresa registrada con ese RUC."]},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            with transaction.atomic():
                company = Company(
                    ruc=data["ruc"],
                    razon_social=" ".join(data["razon_social"].split()),
                    activo=data.get("activo", True),
                )
                company.set_sunat_credentials(
                    client_id=data["client_id"],
                    client_secret=data["client_secret"],
                    usuario_sol=data["usuario_sol"],
                    clave_sol=data["clave_sol"],
                )
                company.save()
                CompanyMembership.objects.get_or_create(
                    user=request.user,
                    company=company,
                    defaults={"rol": RolEmpresa.ADMIN},
                )
        except CryptoError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response(
            CompanySerializer(company, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class CompanyDetailView(APIView):
    @extend_schema(operation_id="companies_detail", responses={200: CompanySerializer})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        return Response(CompanySerializer(company, context={"request": request}).data)

    @extend_schema(
        operation_id="companies_partial_update",
        request=CompanyWriteSerializer,
        responses={200: CompanySerializer},
    )
    def patch(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id, require_admin=True)
        serializer = CompanyWriteSerializer(instance=company, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "razon_social" in data:
            company.razon_social = " ".join(data["razon_social"].split())
        if "activo" in data:
            company.activo = data["activo"]

        cred_keys = ("client_id", "client_secret", "usuario_sol", "clave_sol")
        if any(k in data for k in cred_keys):
            current = company.get_sunat_credentials()
            company.set_sunat_credentials(
                client_id=data.get("client_id", current.client_id),
                client_secret=data.get("client_secret", current.client_secret),
                usuario_sol=data.get("usuario_sol", current.usuario_sol),
                clave_sol=data.get("clave_sol", current.clave_sol),
            )
        company.save()
        return Response(CompanySerializer(company, context={"request": request}).data)


class CompanyDashboardView(APIView):
    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        periodo = request.query_params.get("periodo")

        allocs_qs = PaymentAllocation.objects.filter(company=company, activa=True)
        comps_pend_qs = (
            ComprobanteSunat.objects.filter(
                company=company,
                estado_pago__in=[EstadoPagoComprobante.PENDIENTE, EstadoPagoComprobante.PARCIAL],
            )
            .exclude(estado_sunat=EstadoSunatComprobante.ANULADO)
            .exclude(tipo_comprobante__in=["07", "08"])
            .defer("raw_data")
        )
        if periodo:
            allocs_qs = allocs_qs.filter(comprobante__periodo=periodo)
            comps_pend_qs = comps_pend_qs.filter(periodo=periodo)

        conciliado_pen = (
            allocs_qs.filter(moneda_comprobante="PEN").aggregate(t=Sum("monto_aplicado"))["t"] or _ZERO
        )
        conciliado_usd = (
            allocs_qs.filter(moneda_comprobante="USD").aggregate(t=Sum("monto_aplicado"))["t"] or _ZERO
        )

        pendiente_pen = _ZERO
        pendiente_usd = _ZERO
        pendientes_count = 0
        pending_list = list(comps_pend_qs)
        balances_map = compute_comprobantes_balances_bulk(pending_list)
        for comp in pending_list:
            bal = balances_map[comp.pk]
            if bal.saldo_pendiente <= _ZERO:
                continue
            pendientes_count += 1
            if comp.moneda == "PEN":
                pendiente_pen += bal.saldo_pendiente
            else:
                pendiente_usd += bal.saldo_pendiente

        review_open = ReviewQueueItem.objects.filter(company=company, resuelto=False).count()
        vouchers_total = VoucherPago.objects.filter(company=company).count()
        recent_jobs = JobRun.objects.filter(company=company).order_by("-iniciado_en")[:8]
        last_sire = (
            JobRun.objects.filter(company=company, job_name="sire_sync").order_by("-iniciado_en").first()
        )

        return Response(
            {
                "company": CompanySerializer(company, context={"request": request}).data,
                "kpis": {
                    "conciliaciones_activas": allocs_qs.count(),
                    "conciliado_pen": str(conciliado_pen),
                    "conciliado_usd": str(conciliado_usd),
                    "pendientes_count": pendientes_count,
                    "pendiente_pen": str(pendiente_pen),
                    "pendiente_usd": str(pendiente_usd),
                    "review_queue_abiertos": review_open,
                    "vouchers_total": vouchers_total,
                    "ultimo_sync_sire": JobRunSerializer(last_sire).data if last_sire else None,
                },
                "recent_jobs": JobRunSerializer(recent_jobs, many=True).data,
            }
        )


class ComprobanteListView(APIView):
    @extend_schema(responses={200: ComprobanteSerializer(many=True)})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        qs = ComprobanteSunat.objects.filter(company=company).defer("raw_data")

        registro = request.query_params.get("registro")
        if registro:
            qs = qs.filter(registro=registro)
        periodo = request.query_params.get("periodo")
        if periodo:
            qs = qs.filter(periodo=periodo)
        estado_pago = request.query_params.get("estado_pago")
        if estado_pago:
            qs = qs.filter(estado_pago=estado_pago)
        moneda = request.query_params.get("moneda")
        if moneda:
            qs = qs.filter(moneda=moneda)
        query = (request.query_params.get("q") or "").strip()
        if query:
            qs = qs.filter(
                Q(serie__icontains=query)
                | Q(numero__icontains=query)
                | Q(ruc_contraparte__icontains=query)
                | Q(razon_social_contraparte__icontains=query)
            )

        rows, total, page, page_size = _paginate(request, qs.order_by("-fecha_emision", "-id"))
        balances_map = compute_comprobantes_balances_bulk(rows)  # type: ignore[arg-type]
        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "results": ComprobanteSerializer(
                    rows, many=True, context={"_balance_cache": balances_map}
                ).data,
            }
        )


class VoucherListView(APIView):
    @extend_schema(responses={200: VoucherSerializer(many=True)})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        qs = VoucherPago.objects.filter(company=company).defer("json_crudo")

        direccion = request.query_params.get("direccion")
        if direccion:
            qs = qs.filter(direccion=direccion)
        estado = request.query_params.get("estado_conciliacion")
        if estado:
            qs = qs.filter(estado_conciliacion=estado)
        entidad = request.query_params.get("entidad")
        if entidad:
            qs = qs.filter(entidad=entidad)
        query = (request.query_params.get("q") or "").strip()
        if query:
            qs = qs.filter(Q(numero_operacion__icontains=query) | Q(titular_origen_destino__icontains=query))

        rows, total, page, page_size = _paginate(request, qs.order_by("-fecha_pago", "-id"))
        available_map = compute_vouchers_available_bulk(rows)  # type: ignore[arg-type]
        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "results": VoucherSerializer(
                    rows, many=True, context={"_available_cache": available_map}
                ).data,
            }
        )


def _process_voucher_file_background(
    company_id: int,
    voucher_file_id: int,
    content: bytes,
    mime_type: str,
    max_bytes: int,
) -> None:
    close_old_connections()
    try:
        company = Company.objects.get(pk=company_id)
        vfile = VoucherFile.objects.get(pk=voucher_file_id)
        extractor = GeminiVoucherExtractor(
            genai.Client(api_key=settings.GEMINI_API_KEY),
            settings.GEMINI_MODEL,
            max_file_bytes=max_bytes,
        )
        try:
            output = extractor.extract(
                VoucherDocument(vfile.nombre, content, mime_type, vfile.file_sha256),
                company_ruc=company.ruc,
                company_name=company.razon_social,
            )
        except VoucherExtractionError as exc:
            vfile.estado = EstadoArchivoVoucher.RECHAZADO
            vfile.detalle_error = str(exc)[:500]
            vfile.save(update_fields=["estado", "detalle_error"])
            return

        for item in output.vouchers:
            val = validate_voucher(item)
            save_extracted_voucher(company=company, voucher_file=vfile, voucher=item, validation=val)
        vfile.estado = EstadoArchivoVoucher.PROCESADO
        vfile.detalle_error = None
        vfile.save(update_fields=["estado", "detalle_error"])
    except Exception as exc:
        logger.exception("Fallo procesando VoucherFile #%s en segundo plano", voucher_file_id)
        VoucherFile.objects.filter(pk=voucher_file_id).update(
            estado=EstadoArchivoVoucher.RECHAZADO,
            detalle_error=f"{type(exc).__name__}: {exc}"[:500],
        )
    finally:
        close_old_connections()


class VoucherUploadView(APIView):
    parser_classes = [MultiPartParser]

    @extend_schema(request=OpenApiTypes.BINARY, responses={202: VoucherFileStatusSerializer})
    def post(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id, require_write=True)
        uploaded = request.FILES.get("file")
        if uploaded is None:
            return Response({"detail": "Debe adjuntar un archivo en el campo 'file'."}, status=400)

        max_bytes = int(settings.VOUCHER_MAX_FILE_MB) * 1_048_576
        if uploaded.size is not None and (uploaded.size == 0 or uploaded.size > max_bytes):
            return Response(
                {"detail": f"Archivo vacío o excede el límite de {settings.VOUCHER_MAX_FILE_MB} MB."},
                status=400,
            )

        content = uploaded.read(max_bytes + 1)
        if not content or len(content) > max_bytes:
            return Response(
                {"detail": f"Archivo vacío o excede el límite de {settings.VOUCHER_MAX_FILE_MB} MB."},
                status=400,
            )

        # Validación real por magic bytes y número de páginas en PDF (no confiar en la extensión)
        try:
            real_mime, _pages = inspect_uploaded_file(content, max_pdf_pages=10)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)

        sha256 = hashlib.sha256(content).hexdigest()
        if VoucherFile.objects.filter(company=company, file_sha256=sha256).exists():
            return Response(
                {
                    "detail": (
                        "Este archivo ya fue procesado anteriormente para esta empresa "
                        "(SHA-256 duplicado)."
                    ),
                    "duplicated": True,
                },
                status=status.HTTP_409_CONFLICT,
            )

        if not settings.GEMINI_API_KEY:
            return Response(
                {"detail": "GEMINI_API_KEY no configurada en el servidor."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        today = date.today()
        target_dir = (
            Path(settings.VOUCHERS_ARCHIVE_DIR) / company.ruc / f"{today.year:04d}" / f"{today.month:02d}"
        )
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(uploaded.name).name)[:180] or "voucher"
        backup_path = target_dir / f"{sha256[:12]}_{safe_name}"
        backup_path.write_bytes(content)

        vfile = VoucherFile.objects.create(
            company=company,
            file_sha256=sha256,
            nombre=safe_name[:255],
            storage_uri=str(backup_path)[:500],
            mime_type=real_mime,
            tamano_bytes=len(content),
            fuente=FuenteVoucher.MANUAL,
            estado=EstadoArchivoVoucher.PENDIENTE,
        )

        worker = threading.Thread(
            target=_process_voucher_file_background,
            args=(company.pk, vfile.pk, content, real_mime, max_bytes),
            daemon=True,
        )
        worker.start()
        return Response(VoucherFileStatusSerializer(vfile).data, status=status.HTTP_202_ACCEPTED)


class VoucherFileStatusView(APIView):
    @extend_schema(responses={200: VoucherFileStatusSerializer})
    def get(self, request: Request, company_id: int, file_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        vfile = get_object_or_404(VoucherFile, pk=file_id, company=company)
        return Response(VoucherFileStatusSerializer(vfile).data)


class ReviewQueueListView(APIView):
    @extend_schema(responses={200: ReviewQueueItemSerializer(many=True)})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        only_open = request.query_params.get("resuelto", "false").lower() != "true"
        qs = ReviewQueueItem.objects.filter(company=company).select_related("resuelto_por")
        if only_open:
            qs = qs.filter(resuelto=False)
        items = list(qs.order_by("-creado_en", "-id")[:100])

        voucher_ids = [i.entidad_id for i in items if i.entidad_tipo == TipoEntidadRevision.VOUCHER]
        vouchers_map = {v.pk: v for v in VoucherPago.objects.filter(company=company, pk__in=voucher_ids)}
        serializer = ReviewQueueItemSerializer(items, many=True, context={"vouchers_map": vouchers_map})
        return Response(serializer.data)


def _conflict_message_for_review(item: ReviewQueueItem) -> str:
    if item.resuelto:
        who = item.resuelto_por.username if item.resuelto_por else "otro usuario"
        when = item.resuelto_en.strftime("%Y-%m-%d %H:%M UTC") if item.resuelto_en else ""
        return f"Este caso ya fue resuelto por {who} ({when}). Recargue la lista."
    return "Este caso fue modificado por otro usuario. Recargue la lista antes de continuar."


class ReviewQueueReconcileView(APIView):
    @extend_schema(request=ManualReconcileSerializer, responses={201: PaymentAllocationSerializer})
    def post(self, request: Request, company_id: int, item_id: int) -> Response:
        company = get_authorized_company(request.user, company_id, require_write=True)
        serializer = ManualReconcileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        with transaction.atomic():
            item = (
                ReviewQueueItem.objects.select_for_update()
                .select_related("resuelto_por")
                .filter(pk=item_id, company=company)
                .first()
            )
            if item is None:
                return Response({"detail": "Caso de revisión no encontrado."}, status=404)
            if item.resuelto or item.version != data["version"]:
                return Response(
                    {"detail": _conflict_message_for_review(item), "conflict": True},
                    status=status.HTTP_409_CONFLICT,
                )
            if item.entidad_tipo != TipoEntidadRevision.VOUCHER:
                return Response(
                    {"detail": "Solo se admite conciliación asistida para ítems de tipo VOUCHER."},
                    status=400,
                )

            voucher = get_object_or_404(VoucherPago, pk=item.entidad_id, company=company)
            comp = get_object_or_404(ComprobanteSunat, pk=data["comprobante_id"], company=company)

            if not voucher.validacion_ok:
                voucher.validacion_ok = True
                voucher.save(update_fields=["validacion_ok"])

            monto_comp: Decimal = data["monto_aplicado"]
            rate = resolve_exchange_rate(
                fecha=voucher.fecha_pago,
                moneda_voucher=voucher.moneda,
                moneda_comprobante=comp.moneda,
                fallback_rate=comp.tipo_cambio,
            )
            monto_voucher = (
                monto_comp
                if voucher.moneda == comp.moneda
                else convert_amount(
                    monto_comp,
                    moneda_origen=comp.moneda,
                    moneda_destino=voucher.moneda,
                    tipo_cambio=rate,
                )
            )
            if monto_voucher is None:
                return Response(
                    {"detail": "No hay tipo de cambio disponible para conciliar entre PEN y USD."},
                    status=400,
                )

            try:
                allocs = apply_allocations(
                    voucher_id=voucher.pk,
                    requests=[
                        AllocationRequest(
                            comprobante_id=comp.pk,
                            monto_aplicado=monto_comp,
                            monto_voucher_aplicado=monto_voucher,
                            tipo_cambio_aplicado=rate,
                            observacion=data.get("observacion") or "Conciliación manual desde panel web",
                        )
                    ],
                    metodo=MetodoConciliacion.MANUAL,
                    usuario=request.user,
                )
            except AllocationConflictError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

            item.resolve(usuario=request.user)

        return Response(PaymentAllocationSerializer(allocs[0]).data, status=status.HTTP_201_CREATED)


class ReviewQueueResolveView(APIView):
    @extend_schema(request=ResolveReviewSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, company_id: int, item_id: int) -> Response:
        company = get_authorized_company(request.user, company_id, require_write=True)
        serializer = ResolveReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            item = (
                ReviewQueueItem.objects.select_for_update()
                .select_related("resuelto_por")
                .filter(pk=item_id, company=company)
                .first()
            )
            if item is None:
                return Response({"detail": "Caso de revisión no encontrado."}, status=404)
            if item.resuelto or item.version != serializer.validated_data["version"]:
                return Response(
                    {"detail": _conflict_message_for_review(item), "conflict": True},
                    status=status.HTTP_409_CONFLICT,
                )
            item.resolve(usuario=request.user)
        return Response({"id": item.pk, "resuelto": True, "version": item.version})


class AllocationListView(APIView):
    @extend_schema(responses={200: PaymentAllocationSerializer(many=True)})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        qs = (
            PaymentAllocation.objects.filter(company=company)
            .select_related("comprobante", "voucher", "creado_por", "anulada_por")
            .order_by("-creado_en", "-id")
        )
        if request.query_params.get("only_active") == "true":
            qs = qs.filter(activa=True)
        return Response(PaymentAllocationSerializer(qs[:200], many=True).data)


class AllocationCancelView(APIView):
    @extend_schema(request=CancelAllocationSerializer, responses={200: PaymentAllocationSerializer})
    def post(self, request: Request, company_id: int, allocation_id: int) -> Response:
        company = get_authorized_company(request.user, company_id, require_write=True)
        alloc = get_object_or_404(PaymentAllocation, pk=allocation_id, company=company)
        serializer = CancelAllocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = cancel_allocation(
            alloc.pk,
            usuario=request.user,
            motivo=serializer.validated_data["motivo"] or "Anulado desde panel web",
        )
        return Response(PaymentAllocationSerializer(updated).data)


class JobRunListView(APIView):
    @extend_schema(operation_id="jobs_runs_list", responses={200: JobRunSerializer(many=True)})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        runs = JobRun.objects.filter(company=company).order_by("-iniciado_en")[:50]
        return Response(JobRunSerializer(runs, many=True).data)


class JobRunDetailView(APIView):
    @extend_schema(operation_id="jobs_runs_detail", responses={200: JobRunSerializer})
    def get(self, request: Request, company_id: int, run_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        run = get_object_or_404(JobRun, pk=run_id, company=company)
        return Response(JobRunSerializer(run).data)


def _run_background_job(run_id: int, company_id: int, job_type: str, periodo: str | None) -> None:
    close_old_connections()
    try:
        company = Company.objects.get(pk=company_id)
        if job_type == "reconcile":
            result_run = run_reconcile_for_company(company)
        elif job_type == "vouchers":
            result_run = run_voucher_ingest_for_company(company)
        else:
            result_run = run_sire_sync_for_company(company, periodos=[periodo] if periodo else None)

        run = JobRun.objects.get(pk=run_id)
        if result_run is None:
            run.estado = EstadoJobRun.ADVERTENCIA
            run.detalle = "Omitido: otro worker mantenía el lock activo."
        else:
            run.estado = result_run.estado
            run.registros_procesados = result_run.registros_procesados
            run.detalle = result_run.detalle
            run.error_fingerprint = result_run.error_fingerprint
            # Limpia el registro duplicado creado por execute_job para dejar un único JobRun limpio
            if result_run.pk != run.pk:
                result_run.delete()
        run.finalizado_en = timezone.now()
        run.save()
    except Exception as exc:
        logger.exception("Job asíncrono #%s (%s) falló", run_id, job_type)
        summary = f"{type(exc).__name__}: {exc}"
        JobRun.objects.filter(pk=run_id).update(
            estado=EstadoJobRun.ERROR,
            detalle=summary[:1000],
            error_fingerprint=compute_error_fingerprint(job_type, summary),
            finalizado_en=timezone.now(),
        )
    finally:
        close_old_connections()


class JobTriggerView(APIView):
    """Lanza un job en segundo plano y devuelve 202 Accepted con job_run_id de inmediato."""

    @extend_schema(request=TriggerJobSerializer, responses={202: JobRunSerializer})
    def post(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id, require_write=True)
        serializer = TriggerJobSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job_type = serializer.validated_data["job"]
        periodo = serializer.validated_data.get("periodo")
        job_name = {"sire": "sire_sync", "vouchers": "voucher_ingest", "reconcile": "reconcile"}[job_type]

        # Rechaza ejecuciones duplicadas mientras exista una corrida RUNNING reciente (< 30 min)
        recent_cutoff = timezone.now() - timedelta(minutes=30)
        already_running = JobRun.objects.filter(
            company=company,
            job_name=job_name,
            estado=EstadoJobRun.RUNNING,
            iniciado_en__gte=recent_cutoff,
        ).first()
        if already_running is not None:
            return Response(
                {
                    "detail": f"Ya existe una ejecución de '{job_name}' en curso (#{already_running.pk}).",
                    "job_run_id": already_running.pk,
                },
                status=status.HTTP_409_CONFLICT,
            )

        run = JobRun.objects.create(
            company=company,
            job_name=job_name,
            estado=EstadoJobRun.RUNNING,
            registros_procesados=0,
            iniciado_en=timezone.now(),
            finalizado_en=None,
        )

        # En entorno de test síncrono opcional o producción con thread daemon
        worker = threading.Thread(
            target=_run_background_job,
            args=(run.pk, company.pk, job_type, periodo),
            daemon=True,
        )
        worker.start()
        return Response(
            {"job_run_id": run.pk, **JobRunSerializer(run).data},
            status=status.HTTP_202_ACCEPTED,
        )


class CompanyAlertsView(APIView):
    """Devuelve alertas/fallos recientes de la empresa (jobs en ERROR/ADVERTENCIA y archivos rechazados)."""

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, company_id: int) -> Response:
        company = get_authorized_company(request.user, company_id)
        failed_jobs = JobRun.objects.filter(
            company=company,
            estado__in=[EstadoJobRun.ERROR, EstadoJobRun.ADVERTENCIA],
        ).order_by("-iniciado_en")[:30]
        rejected_files = VoucherFile.objects.filter(
            company=company,
            estado=EstadoArchivoVoucher.RECHAZADO,
        ).order_by("-creado_en")[:30]

        return Response(
            {
                "failed_jobs": JobRunSerializer(failed_jobs, many=True).data,
                "rejected_files": VoucherFileStatusSerializer(rejected_files, many=True).data,
            }
        )


class ExcelReportDownloadView(APIView):
    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request: Request, company_id: int) -> HttpResponse:
        company = get_authorized_company(request.user, company_id)
        periodo = (request.query_params.get("periodo") or "").strip() or None
        if periodo is not None and not re.fullmatch(r"\d{6}", periodo):
            return Response(
                {"detail": "El parámetro 'periodo' debe tener formato YYYYMM."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        registro = request.query_params.get("registro") or None
        estado_pago = request.query_params.get("estado_pago") or None
        moneda = request.query_params.get("moneda") or None
        content = build_company_report_bytes(
            company,
            periodo=periodo,
            registro=registro,
            estado_pago=estado_pago,
            moneda=moneda,
        )
        filename = default_report_filename(company, periodo=periodo)
        response = HttpResponse(
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
