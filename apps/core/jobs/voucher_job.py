from __future__ import annotations

from datetime import date
from pathlib import Path

from django.conf import settings
from google import genai

from apps.core.jobs.runner import JobOutcome, execute_job
from apps.core.models import Company, EstadoJobRun, JobRun
from apps.vouchers.base import VoucherExtractionError, VoucherExtractor
from apps.vouchers.folder_watcher import FolderWatcher
from apps.vouchers.gemini_extractor import GeminiVoucherExtractor
from apps.vouchers.models import EstadoArchivoVoucher, FuenteVoucher, VoucherFile
from apps.vouchers.services import save_extracted_voucher
from apps.vouchers.validators import validate_voucher


def _default_extractor() -> VoucherExtractor:
    if not settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY no configurada en .env")
    return GeminiVoucherExtractor(
        genai.Client(api_key=settings.GEMINI_API_KEY),
        settings.GEMINI_MODEL,
        max_file_bytes=int(settings.VOUCHER_MAX_FILE_MB) * 1_048_576,
    )


def run_voucher_ingest_for_company(
    company: Company,
    *,
    extractor: VoucherExtractor | None = None,
    inbox_dir: Path | None = None,
    archive_dir: Path | None = None,
    today: date | None = None,
) -> JobRun | None:
    """Ingiere vouchers desde carpeta local deduplicando por SHA-256 antes de llamar a la IA."""
    company_inbox = inbox_dir if inbox_dir is not None else Path(settings.VOUCHERS_INBOX_DIR) / company.ruc
    target_archive = archive_dir if archive_dir is not None else Path(settings.VOUCHERS_ARCHIVE_DIR)

    def _task() -> JobOutcome:
        watcher = FolderWatcher(company_inbox, target_archive)
        candidates = watcher.scan()
        if not candidates:
            return JobOutcome(EstadoJobRun.OK, 0, f"Sin archivos nuevos en {company_inbox}")

        ai = extractor or _default_extractor()
        nuevos = omitidos = rechazados = conflictos = 0
        errores: list[str] = []

        for cand in candidates:
            # Deduplicación obligatoria por SHA-256 ANTES de llamar a la IA (ahorra costos)
            if VoucherFile.objects.filter(company=company, file_sha256=cand.sha256).exists():
                omitidos += 1
                continue

            backup_path = watcher.backup_original(cand, company_ruc=company.ruc, ref_date=today)
            vfile = VoucherFile.objects.create(
                company=company,
                file_sha256=cand.sha256,
                nombre=cand.nombre[:255],
                storage_uri=str(backup_path)[:500],
                mime_type=cand.mime_type[:100],
                tamano_bytes=cand.tamano_bytes,
                fuente=FuenteVoucher.CARPETA,
                estado=EstadoArchivoVoucher.PENDIENTE,
            )

            try:
                output = ai.extract(
                    cand.to_document(),
                    company_ruc=company.ruc,
                    company_name=company.razon_social,
                )
            except VoucherExtractionError as exc:
                vfile.estado = EstadoArchivoVoucher.RECHAZADO
                vfile.detalle_error = str(exc)[:500]
                vfile.save(update_fields=["estado", "detalle_error"])
                rechazados += 1
                continue
            except Exception as exc:
                vfile.estado = EstadoArchivoVoucher.RECHAZADO
                vfile.detalle_error = f"{type(exc).__name__}: {exc}"[:500]
                vfile.save(update_fields=["estado", "detalle_error"])
                errores.append(f"{cand.nombre}: {type(exc).__name__}: {exc}")
                continue

            for normalized in output.vouchers:
                validation = validate_voucher(normalized, today=today)
                _, is_new = save_extracted_voucher(
                    company=company,
                    voucher_file=vfile,
                    voucher=normalized,
                    validation=validation,
                )
                if is_new:
                    nuevos += 1
                else:
                    conflictos += 1

            vfile.estado = EstadoArchivoVoucher.PROCESADO
            vfile.save(update_fields=["estado"])

        estado = (
            EstadoJobRun.ERROR
            if errores
            else EstadoJobRun.ADVERTENCIA
            if (rechazados or conflictos)
            else EstadoJobRun.OK
        )
        resumen = (
            f"nuevos={nuevos}, omitidos_sha={omitidos}, conflictos={conflictos}, "
            f"rechazados={rechazados}, errores={len(errores)}"
        )
        if errores:
            resumen = f"{resumen} | {' ; '.join(errores)}"
        return JobOutcome(estado=estado, registros_procesados=nuevos, detalle=resumen)

    return execute_job("voucher_ingest", _task, company=company)


def run_voucher_ingest_all_companies(*, extractor: VoucherExtractor | None = None) -> list[JobRun]:
    runs: list[JobRun] = []
    for company in Company.objects.filter(activo=True).order_by("id"):
        run = run_voucher_ingest_for_company(company, extractor=extractor)
        if run is not None:
            runs.append(run)
    return runs
