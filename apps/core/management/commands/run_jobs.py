from __future__ import annotations

from typing import Any

import httpx
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.core.alerts import build_dispatcher_from_settings, dispatch_grouped_error_alerts
from apps.core.jobs import (
    run_reconcile_for_company,
    run_sire_sync_for_company,
    run_voucher_ingest_for_company,
)
from apps.core.models import Company
from apps.sunat.models import TipoRegistro


class Command(BaseCommand):
    help = "Ejecuta manualmente jobs de SunatAuto (sire, vouchers, reconcile, alerts o all)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--job",
            required=True,
            choices=["sire", "vouchers", "reconcile", "alerts", "all"],
            help="Job a ejecutar",
        )
        parser.add_argument("--ruc", help="RUC específico (por defecto todas las empresas activas)")
        parser.add_argument("--periodo", action="append", help="Periodo YYYYMM (repetible, solo SIRE)")
        parser.add_argument(
            "--registro",
            choices=[TipoRegistro.COMPRA.value, TipoRegistro.VENTA.value],
            help="Filtrar solo COMPRA (RCE) o VENTA (RVIE)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        job: str = options["job"]
        ruc: str | None = options.get("ruc")
        periodos: list[str] | None = options.get("periodo")
        registro_opt: str | None = options.get("registro")
        registros = (
            (TipoRegistro(registro_opt),) if registro_opt else (TipoRegistro.COMPRA, TipoRegistro.VENTA)
        )

        if ruc:
            company = Company.objects.filter(ruc=ruc.strip()).first()
            if company is None:
                raise CommandError(f"Empresa no encontrada para RUC {ruc}")
            companies = [company]
        else:
            companies = list(Company.objects.filter(activo=True).order_by("id"))

        for company in companies:
            if job in ("sire", "all"):
                run = run_sire_sync_for_company(company, periodos=periodos, registros=registros)
                self._report("sire_sync", company, run)
            if job in ("vouchers", "all"):
                run = run_voucher_ingest_for_company(company)
                self._report("voucher_ingest", company, run)
            if job in ("reconcile", "all"):
                run = run_reconcile_for_company(company)
                self._report("reconcile", company, run)

        if job in ("alerts", "all"):
            with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0)) as http:
                dispatcher = build_dispatcher_from_settings(http)
                sent = dispatch_grouped_error_alerts(dispatcher)
                self.stdout.write(f"Alertas agrupadas enviadas: {sent}")

    def _report(self, name: str, company: Company, run: Any) -> None:
        if run is None:
            self.stdout.write(f"[{company.ruc}] {name}: OMITIDO (lock ocupado)")
            return
        self.stdout.write(
            f"[{company.ruc}] {name}: {run.estado} "
            f"(registros={run.registros_procesados}) - {run.detalle or ''}"
        )
