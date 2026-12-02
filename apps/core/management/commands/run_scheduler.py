from __future__ import annotations

import logging
import signal
from collections.abc import Callable
from datetime import datetime
from types import FrameType
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.core.alerts import build_dispatcher_from_settings, dispatch_grouped_error_alerts
from apps.core.jobs import (
    run_reconcile_all_companies,
    run_sire_sync_all_companies,
    run_voucher_ingest_all_companies,
)

logger = logging.getLogger(__name__)


def _wrap_db_safe(fn: Callable[[], Any]) -> Callable[[], None]:
    def _runner() -> None:
        close_old_connections()
        try:
            fn()
        except Exception:
            logger.exception("Error inesperado en job programado %s", fn.__name__)
        finally:
            close_old_connections()

    return _runner


def _sweep_alerts() -> None:
    with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0)) as http:
        dispatcher = build_dispatcher_from_settings(http)
        sent = dispatch_grouped_error_alerts(dispatcher)
        if sent:
            logger.info("Alertas agrupadas enviadas: %d grupo(s)", sent)


class Command(BaseCommand):
    help = (
        "Inicia APScheduler (max_instances=1 + MySQL GET_LOCK) para SIRE, vouchers, conciliación y alertas."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        tz = ZoneInfo(settings.DISPLAY_TIMEZONE)
        scheduler = BlockingScheduler(
            timezone=tz,
            job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 300},
        )

        scheduler.add_job(
            _wrap_db_safe(run_sire_sync_all_companies),
            CronTrigger.from_crontab(settings.SIRE_SYNC_CRON, timezone=tz),
            id="sire_sync",
        )
        scheduler.add_job(
            _wrap_db_safe(run_voucher_ingest_all_companies),
            IntervalTrigger(minutes=int(settings.VOUCHER_INGEST_MINUTES), timezone=tz),
            id="voucher_ingest",
            next_run_time=datetime.now(tz),
        )
        scheduler.add_job(
            _wrap_db_safe(run_reconcile_all_companies),
            IntervalTrigger(minutes=int(settings.RECONCILE_MINUTES), timezone=tz),
            id="reconcile",
        )
        scheduler.add_job(
            _wrap_db_safe(_sweep_alerts),
            IntervalTrigger(minutes=5, timezone=tz),
            id="alert_sweep",
        )

        def _shutdown(signum: int, _frame: FrameType | None) -> None:
            logger.info("Señal %s recibida; deteniendo scheduler...", signum)
            scheduler.shutdown(wait=False)

        signal.signal(signal.SIGTERM, _shutdown)
        self.stdout.write(
            self.style.SUCCESS(f"SunatAuto Scheduler iniciado (zona horaria {settings.DISPLAY_TIMEZONE})")
        )
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            self.stdout.write("Scheduler detenido.")
