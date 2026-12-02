from __future__ import annotations

from django.conf import settings

from apps.core.jobs.runner import JobOutcome, execute_job
from apps.core.models import Company, EstadoJobRun, JobRun
from apps.reconciliation.matcher import ReconciliationMatcher
from apps.reconciliation.scoring import ScoringConfig


def _build_matcher() -> ReconciliationMatcher:
    return ReconciliationMatcher(
        ScoringConfig(
            auto_threshold=settings.MATCH_AUTO_SCORE_THRESHOLD,
            amount_tolerance=settings.MATCH_AMOUNT_TOLERANCE,
            days_before=int(settings.MATCH_DAYS_BEFORE),
            days_after=int(settings.MATCH_DAYS_AFTER),
        )
    )


def run_reconcile_for_company(company: Company, *, batch_size: int = 200) -> JobRun | None:
    def _task() -> JobOutcome:
        stats = _build_matcher().reconcile_company(company, batch_size=batch_size)
        estado = EstadoJobRun.ERROR if stats.errores else EstadoJobRun.OK
        detalle = (
            f"procesados={stats.procesados}, conciliados={stats.conciliados}, "
            f"revision_manual={stats.revision_manual}, omitidos={stats.omitidos}"
        )
        if stats.errores:
            detalle = f"{detalle} | {' ; '.join(stats.errores)}"
        return JobOutcome(
            estado=estado,
            registros_procesados=stats.conciliados,
            detalle=detalle,
        )

    return execute_job("reconcile", _task, company=company)


def run_reconcile_all_companies(*, batch_size: int = 200) -> list[JobRun]:
    runs: list[JobRun] = []
    for company in Company.objects.filter(activo=True).order_by("id"):
        run = run_reconcile_for_company(company, batch_size=batch_size)
        if run is not None:
            runs.append(run)
    return runs
