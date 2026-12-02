from __future__ import annotations

import logging
import traceback
from collections.abc import Callable
from dataclasses import dataclass

from django.conf import settings
from django.utils import timezone

from apps.core.alerts import compute_error_fingerprint
from apps.core.locks import mysql_advisory_lock
from apps.core.models import Company, EstadoJobRun, JobRun

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class JobOutcome:
    estado: EstadoJobRun = EstadoJobRun.OK
    registros_procesados: int = 0
    detalle: str = ""


def execute_job(
    job_name: str,
    fn: Callable[[], JobOutcome],
    *,
    company: Company | None = None,
    lock_timeout_seconds: int | None = None,
) -> JobRun | None:
    """Ejecuta un job protegido por MySQL GET_LOCK y registra ciclo RUNNING -> OK/ADVERTENCIA/ERROR."""
    timeout = (
        lock_timeout_seconds
        if lock_timeout_seconds is not None
        else int(getattr(settings, "LOCK_TIMEOUT_SECONDS", 5))
    )
    lock_key = f"sunatauto:{job_name}:{company.pk if company else 'global'}"

    with mysql_advisory_lock(lock_key, timeout_seconds=timeout) as acquired:
        if not acquired:
            logger.warning("Job %s omitido: lock '%s' ocupado por otra instancia", job_name, lock_key)
            return None

        run = JobRun.objects.create(
            company=company,
            job_name=job_name[:64],
            estado=EstadoJobRun.RUNNING,
            registros_procesados=0,
            iniciado_en=timezone.now(),
            finalizado_en=None,
        )
        try:
            outcome = fn()
        except Exception as exc:
            logger.exception("Job %s falló (company=%s)", job_name, company.ruc if company else "global")
            detail = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=12)}"
            run.estado = EstadoJobRun.ERROR
            run.detalle = detail[:4000]
            run.error_fingerprint = compute_error_fingerprint(job_name, f"{type(exc).__name__}: {exc}")
            run.finalizado_en = timezone.now()
            run.save(update_fields=["estado", "detalle", "error_fingerprint", "finalizado_en"])
            return run

        run.estado = outcome.estado
        run.registros_procesados = outcome.registros_procesados
        run.detalle = outcome.detalle[:4000] if outcome.detalle else None
        if outcome.estado == EstadoJobRun.ERROR:
            run.error_fingerprint = compute_error_fingerprint(job_name, outcome.detalle)
        run.finalizado_en = timezone.now()
        run.save(
            update_fields=[
                "estado",
                "registros_procesados",
                "detalle",
                "error_fingerprint",
                "finalizado_en",
            ]
        )
        return run
