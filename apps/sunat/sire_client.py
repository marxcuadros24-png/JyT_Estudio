"""Cliente SIRE de SUNAT con máquina de estados persistida en SireTicket (Django ORM)."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import httpx
from django.db import transaction
from tenacity.wait import wait_base

from apps.core.http_utils import DEFAULT_RETRY_WAIT, build_retrying, is_transient_http_error
from apps.core.models import Company, SunatCompanyCredentials
from apps.sunat.auth import SunatAuthClient
from apps.sunat.models import (
    ComprobanteSunat,
    EstadoPagoComprobante,
    EstadoSunatComprobante,
    EstadoTicketSire,
    SireTicket,
    TipoRegistro,
)
from apps.sunat.parsers import ParsedComprobante, SireParseResult, parse_sire_archive

logger = logging.getLogger(__name__)

_PERIODO_RE = re.compile(r"^\d{4}(0[1-9]|1[0-2])$")

ESTADO_TICKET_TERMINADO = "06"
CODIGO_PROCESO_EXPORTACION = "10"

CODIGO_LIBRO: Mapping[TipoRegistro, str] = {
    TipoRegistro.VENTA: "140000",
    TipoRegistro.COMPRA: "080000",
}

PROPUESTA_ENDPOINTS: Mapping[TipoRegistro, tuple[str, dict[str, str]]] = {
    TipoRegistro.VENTA: (
        "/rvie/propuesta/web/propuesta/{periodo}/exportapropuesta",
        {"codTipoArchivo": "0"},
    ),
    TipoRegistro.COMPRA: (
        "/rce/propuesta/web/propuesta/{periodo}/exportacioncomprobantepropuesta",
        {"codTipoArchivo": "0", "codOrigenEnvio": "2"},
    ),
}

TICKET_STATUS_PATH = "/rvierce/gestionprocesosmasivos/web/masivo/consultaestadotickets"
REPORT_DOWNLOAD_PATH = "/rvierce/gestionprocesosmasivos/web/masivo/archivoreporte"


class SireError(RuntimeError):
    """Error al interactuar con la API SIRE de SUNAT."""


class SireTicketTimeoutError(SireError):
    """El ticket SIRE no terminó dentro del tiempo máximo de espera."""


@dataclass(frozen=True, slots=True)
class ReportFile:
    nombre: str
    tipo: str


class SireClient:
    def __init__(
        self,
        http: httpx.Client,
        auth_client: SunatAuthClient,
        base_url: str,
        *,
        persist_tickets: bool = True,
        poll_seconds: float = 10.0,
        max_wait_seconds: float = 600.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        retry_attempts: int = 4,
        retry_wait: wait_base = DEFAULT_RETRY_WAIT,
    ) -> None:
        self._http = http
        self._auth = auth_client
        self._base_url = base_url.rstrip("/")
        self._persist_tickets = persist_tickets
        self._poll_seconds = poll_seconds
        self._max_wait_seconds = max_wait_seconds
        self._sleep = sleep
        self._clock = clock
        self._retrying = build_retrying(is_transient_http_error, retry_attempts, retry_wait)

    def obtener_propuesta(
        self,
        company: Company,
        credentials: SunatCompanyCredentials,
        registro: TipoRegistro,
        periodo: str,
    ) -> SireParseResult:
        ticket_id, ticket_row = self.solicitar_ticket(company, credentials, registro, periodo)
        archivos = self.esperar_ticket(company.pk, credentials, ticket_id, periodo, ticket_row=ticket_row)
        result = SireParseResult()
        for archivo in archivos:
            zip_bytes = self.descargar_archivo(company.pk, credentials, registro, archivo, periodo, ticket_id)
            result.extend(parse_sire_archive(zip_bytes, registro, periodo))
        logger.info(
            "SIRE company_id=%s %s %s: %d comprobantes, %d errores de parseo",
            company.pk,
            registro.value,
            periodo,
            len(result.comprobantes),
            len(result.errores),
        )
        return result

    def solicitar_ticket(
        self,
        company: Company,
        credentials: SunatCompanyCredentials,
        registro: TipoRegistro,
        periodo: str,
    ) -> tuple[str, SireTicket | None]:
        _validate_periodo(periodo)
        path_template, params = PROPUESTA_ENDPOINTS[registro]
        payload = self._get_json(company.pk, credentials, path_template.format(periodo=periodo), params)
        ticket_id = payload.get("numTicket") if isinstance(payload, dict) else None
        if not ticket_id:
            raise SireError(
                f"SUNAT no devolvió numTicket para company_id={company.pk} {registro.value} {periodo}"
            )
        ticket_str = str(ticket_id)
        ticket_row: SireTicket | None = None
        if self._persist_tickets:
            ticket_row, _ = SireTicket.objects.get_or_create(
                company=company,
                ticket_id=ticket_str,
                defaults={
                    "registro": registro,
                    "periodo": periodo,
                    "estado": EstadoTicketSire.PENDIENTE,
                    "intentos": 0,
                },
            )
        return ticket_str, ticket_row

    def esperar_ticket(
        self,
        company_id: int,
        credentials: SunatCompanyCredentials,
        ticket_id: str,
        periodo: str,
        *,
        ticket_row: SireTicket | None = None,
    ) -> list[ReportFile]:
        deadline = self._clock() + self._max_wait_seconds
        while True:
            if ticket_row is not None:
                ticket_row.estado = EstadoTicketSire.EN_PROCESO
                ticket_row.intentos += 1
                ticket_row.save(update_fields=["estado", "intentos", "actualizado_en"])

            registro_api = self._consultar_ticket(company_id, credentials, ticket_id, periodo)
            if registro_api is not None:
                estado = str(registro_api.get("codEstadoProceso", ""))
                descripcion = str(registro_api.get("desEstadoProceso", ""))
                if estado == ESTADO_TICKET_TERMINADO:
                    archivos = _extract_report_files(registro_api)
                    if ticket_row is not None:
                        ticket_row.estado = EstadoTicketSire.TERMINADO
                        ticket_row.archivo_nombre = archivos[0].nombre[:255] if archivos else None
                        ticket_row.ultimo_error = None
                        ticket_row.save(
                            update_fields=["estado", "archivo_nombre", "ultimo_error", "actualizado_en"]
                        )
                    return archivos
                if re.search(r"error|rechaz", descripcion, re.IGNORECASE):
                    msg = f"Ticket {ticket_id} falló en SUNAT ({estado}): {descripcion}"
                    if ticket_row is not None:
                        ticket_row.estado = EstadoTicketSire.ERROR
                        ticket_row.ultimo_error = msg[:2000]
                        ticket_row.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
                    raise SireError(msg)

            if self._clock() >= deadline:
                msg = f"Ticket {ticket_id} no terminó en {self._max_wait_seconds:.0f} s"
                if ticket_row is not None:
                    ticket_row.estado = EstadoTicketSire.ERROR
                    ticket_row.ultimo_error = msg[:2000]
                    ticket_row.save(update_fields=["estado", "ultimo_error", "actualizado_en"])
                raise SireTicketTimeoutError(msg)

            self._sleep(self._poll_seconds)

    def descargar_archivo(
        self,
        company_id: int,
        credentials: SunatCompanyCredentials,
        registro: TipoRegistro,
        archivo: ReportFile,
        periodo: str,
        ticket_id: str,
    ) -> bytes:
        response = self._get(
            company_id,
            credentials,
            REPORT_DOWNLOAD_PATH,
            {
                "nomArchivoReporte": archivo.nombre,
                "codTipoArchivoReporte": archivo.tipo,
                "codLibro": CODIGO_LIBRO[registro],
                "perTributario": periodo,
                "codProceso": CODIGO_PROCESO_EXPORTACION,
                "numTicket": ticket_id,
            },
        )
        return response.content

    def _consultar_ticket(
        self,
        company_id: int,
        credentials: SunatCompanyCredentials,
        ticket_id: str,
        periodo: str,
    ) -> dict[str, Any] | None:
        payload = self._get_json(
            company_id,
            credentials,
            TICKET_STATUS_PATH,
            {
                "perIni": periodo,
                "perFin": periodo,
                "page": "1",
                "perPage": "20",
                "numTicket": ticket_id,
            },
        )
        registros = payload.get("registros", []) if isinstance(payload, dict) else []
        for item in registros:
            if isinstance(item, dict) and str(item.get("numTicket")) == ticket_id:
                return item
        return None

    def _get_json(
        self,
        company_id: int,
        credentials: SunatCompanyCredentials,
        path: str,
        params: Mapping[str, str],
    ) -> Any:
        response = self._get(company_id, credentials, path, params)
        try:
            return response.json()
        except ValueError as exc:
            raise SireError(f"Respuesta no JSON de SUNAT en {path}") from exc

    def _get(
        self,
        company_id: int,
        credentials: SunatCompanyCredentials,
        path: str,
        params: Mapping[str, str],
    ) -> httpx.Response:
        url = f"{self._base_url}{path}"

        def call() -> httpx.Response:
            response = self._send(company_id, credentials, url, params)
            if response.status_code == 401:
                self._auth.invalidate(company_id)
                response = self._send(company_id, credentials, url, params)
            response.raise_for_status()
            return response

        return self._retrying.copy()(call)

    def _send(
        self,
        company_id: int,
        credentials: SunatCompanyCredentials,
        url: str,
        params: Mapping[str, str],
    ) -> httpx.Response:
        token = self._auth.get_token(company_id, credentials)
        return self._http.get(
            url,
            params=dict(params),
            headers={"Authorization": f"Bearer {token}"},
        )


@transaction.atomic
def upsert_comprobantes(company: Company, comprobantes: Sequence[ParsedComprobante]) -> int:
    """Inserta o actualiza comprobantes SIRE de forma idempotente preservando estado_pago."""
    if not comprobantes:
        return 0

    deduped: dict[tuple[TipoRegistro, str, str, str, str], ParsedComprobante] = {}
    for item in comprobantes:
        key = (item.registro, item.ruc_contraparte, item.tipo_comprobante, item.serie, item.numero)
        deduped[key] = item

    for (registro, ruc_contraparte, tipo_cp, serie, numero), item in deduped.items():
        is_anulado = item.estado_sunat == EstadoSunatComprobante.ANULADO
        defaults: dict[str, Any] = {
            "periodo": item.periodo,
            "fecha_emision": item.fecha_emision,
            "fecha_vencimiento": item.fecha_vencimiento,
            "razon_social_contraparte": (
                item.razon_social_contraparte[:255] if item.razon_social_contraparte else None
            ),
            "moneda": item.moneda,
            "tipo_cambio": item.tipo_cambio,
            "base_imponible": item.base_imponible,
            "igv": item.igv,
            "importe_total": item.importe_total,
            "doc_modificado_tipo": item.doc_modificado_tipo,
            "doc_modificado_serie": item.doc_modificado_serie,
            "doc_modificado_numero": item.doc_modificado_numero,
            "estado_sunat": item.estado_sunat,
            "raw_data": item.raw_data,
        }
        existing = ComprobanteSunat.objects.filter(
            company=company,
            registro=registro,
            ruc_contraparte=ruc_contraparte,
            tipo_comprobante=tipo_cp,
            serie=serie,
            numero=numero,
        ).first()
        if existing is not None:
            for field_name, value in defaults.items():
                setattr(existing, field_name, value)
            if is_anulado:
                existing.estado_pago = EstadoPagoComprobante.ANULADO
            existing.save()
        else:
            ComprobanteSunat.objects.create(
                company=company,
                registro=registro,
                ruc_contraparte=ruc_contraparte,
                tipo_comprobante=tipo_cp,
                serie=serie,
                numero=numero,
                estado_pago=(
                    EstadoPagoComprobante.ANULADO if is_anulado else EstadoPagoComprobante.PENDIENTE
                ),
                **defaults,
            )
    return len(deduped)


def _extract_report_files(registro: Mapping[str, Any]) -> list[ReportFile]:
    archivos: list[ReportFile] = []
    for item in registro.get("archivoReporte") or []:
        if not isinstance(item, dict) or not item.get("nomArchivoReporte"):
            continue
        tipo = item.get("codTipoArchivoReporte") or item.get("codTipoAchivoReporte") or "01"
        archivos.append(ReportFile(nombre=str(item["nomArchivoReporte"]), tipo=str(tipo)))
    return archivos


def _validate_periodo(periodo: str) -> None:
    if not _PERIODO_RE.match(periodo):
        raise ValueError(f"Periodo inválido '{periodo}', formato esperado YYYYMM")
