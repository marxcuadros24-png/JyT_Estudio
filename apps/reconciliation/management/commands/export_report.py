from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.core.models import Company
from apps.reconciliation.excel_report import default_report_filename, export_company_report


class Command(BaseCommand):
    help = "Exporta el reporte contable en Excel (.xlsx) con 3 hojas para una empresa."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--ruc", required=True, help="RUC de la empresa (11 dígitos)")
        parser.add_argument("--periodo", help="Periodo opcional YYYYMM para filtrar comprobantes")
        parser.add_argument("--output", type=Path, help="Ruta de salida .xlsx opcional")

    def handle(self, *args: Any, **options: Any) -> None:
        ruc = str(options["ruc"]).strip()
        company = Company.objects.filter(ruc=ruc).first()
        if company is None:
            raise CommandError(f"No existe una empresa registrada con RUC {ruc}")

        periodo: str | None = options.get("periodo")
        output: Path = options.get("output") or (
            Path(settings.REPORTS_OUTPUT_DIR) / default_report_filename(company, periodo=periodo)
        )
        saved_path = export_company_report(company, output, periodo=periodo)
        self.stdout.write(self.style.SUCCESS(f"Reporte Excel generado: {saved_path}"))
