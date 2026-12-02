from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import httpx
from django.conf import settings
from django.utils import timezone

from apps.core.jobs.runner import JobOutcome, execute_job
from apps.core.models import Company, EstadoJobRun, JobRun
from apps.sunat.auth import SunatAuthClient
from apps.sunat.models import TipoRegistro
from apps.sunat.sire_client import SireClient, upsert_comprobantes


def previous_periods(ref_date: date, count: int) -> list[str]:
    periods: list[str] = []
    year, month = ref_date.year, ref_date.month
    for _ in range(count):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        periods.append(f"{year}{month:02d}")
    return periods


def run_sire_sync_for_company(
    company: Company,
    *,
    periodos: Sequence[str] | None = None,
    registros: tuple[TipoRegistro, ...] = (TipoRegistro.COMPRA, TipoRegistro.VENTA),
    sire_client: SireClient | None = None,
) -> JobRun | None:
    target_periods = list(
        periodos if periodos else previous_periods(timezone.now().date(), int(settings.SIRE_PERIODOS_ATRAS))
    )

    def _task() -> JobOutcome:
        creds = company.get_sunat_credentials()
        total_saved = 0
        parse_errors = 0
        failures: list[str] = []

        def _execute(client: SireClient) -> None:
            nonlocal total_saved, parse_errors
            for periodo in target_periods:
                for registro in registros:
                    try:
                        parsed = client.obtener_propuesta(company, creds, registro, periodo)
                        total_saved += upsert_comprobantes(company, parsed.comprobantes)
                        parse_errors += len(parsed.errores)
                    except Exception as exc:
                        failures.append(f"{registro.value}-{periodo}: {type(exc).__name__}: {exc}")

        if sire_client is not None:
            _execute(sire_client)
        else:
            with httpx.Client(
                timeout=httpx.Timeout(settings.SUNAT_TIMEOUT_SECONDS, connect=10.0),
                headers={"User-Agent": "SunatAuto/1.0"},
            ) as http:
                auth = SunatAuthClient(http, settings.SUNAT_AUTH_URL, scope=settings.SUNAT_SCOPE)
                client = SireClient(
                    http,
                    auth,
                    settings.SUNAT_SIRE_BASE_URL,
                    poll_seconds=float(settings.SIRE_TICKET_POLL_SECONDS),
                    max_wait_seconds=float(settings.SIRE_TICKET_MAX_WAIT_SECONDS),
                )
                _execute(client)

        if failures:
            estado = EstadoJobRun.ERROR
            detalle = f"Guardados={total_saved}; fallos: " + " | ".join(failures)
        elif parse_errors:
            estado = EstadoJobRun.ADVERTENCIA
            detalle = f"Guardados={total_saved}; errores de parseo={parse_errors}"
        else:
            estado = EstadoJobRun.OK
            detalle = f"Sincronizados {total_saved} comprobantes ({', '.join(target_periods)})"
        return JobOutcome(estado=estado, registros_procesados=total_saved, detalle=detalle)

    return execute_job("sire_sync", _task, company=company)


def run_sire_sync_all_companies(
    *,
    periodos: Sequence[str] | None = None,
    registros: tuple[TipoRegistro, ...] = (TipoRegistro.COMPRA, TipoRegistro.VENTA),
) -> list[JobRun]:
    runs: list[JobRun] = []
    for company in Company.objects.filter(activo=True).order_by("id"):
        run = run_sire_sync_for_company(company, periodos=periodos, registros=registros)
        if run is not None:
            runs.append(run)
    return runs
