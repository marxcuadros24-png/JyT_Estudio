from __future__ import annotations

import io
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
import respx
from django.core.management import call_command

from apps.core.alerts import (
    AlertDispatcher,
    SmtpChannel,
    TelegramChannel,
    compute_error_fingerprint,
    dispatch_grouped_error_alerts,
)
from apps.core.jobs import (
    JobOutcome,
    execute_job,
    previous_periods,
    run_reconcile_for_company,
    run_voucher_ingest_for_company,
)
from apps.core.models import Company, EstadoJobRun, JobRun
from apps.sunat.models import ComprobanteSunat, EstadoPagoComprobante, TipoRegistro
from apps.vouchers.base import ExtractionOutput, VoucherDocument
from apps.vouchers.models import DireccionVoucher, EntidadFinanciera, VoucherPago
from apps.vouchers.schemas import NormalizedVoucher

EMPRESA_RUC = "20131312955"
CLIENTE_RUC = "20509876543"
TODAY = date(2026, 12, 1)


def _make_company() -> Company:
    company = Company(ruc=EMPRESA_RUC, razon_social="JYT ESTUDIO CONTABLE S.A.C.")
    company.set_sunat_credentials(client_id="c", client_secret="s", usuario_sol="u", clave_sol="p")
    company.save()
    return company


def test_previous_periods_crosses_year() -> None:
    assert previous_periods(date(2027, 2, 10), 3) == ["202701", "202612", "202611"]


@pytest.mark.django_db
def test_execute_job_records_running_to_error_and_groups_alerts() -> None:
    company = _make_company()

    def failing() -> JobOutcome:
        raise RuntimeError("SUNAT timeout en ticket 12345")

    run1 = execute_job("sire_sync", failing, company=company)
    run2 = execute_job(
        "sire_sync",
        lambda: (_ for _ in ()).throw(RuntimeError("SUNAT timeout en ticket 99999")),
        company=company,
    )
    assert run1 is not None and run2 is not None
    assert run1.estado == EstadoJobRun.ERROR
    assert run1.finalizado_en is not None
    # Mismo fingerprint pese a distinto número de ticket -> agrupa alertas
    assert run1.error_fingerprint == run2.error_fingerprint
    assert run1.error_fingerprint == compute_error_fingerprint(
        "sire_sync", "RuntimeError: SUNAT timeout en ticket 0"
    )

    fake_channel = MagicMock()
    fake_channel.name = "mock"
    dispatcher = AlertDispatcher([fake_channel])

    sent_groups = dispatch_grouped_error_alerts(dispatcher)
    assert sent_groups == 1
    assert fake_channel.send.call_count == 1
    subject, body = fake_channel.send.call_args.args
    assert "2 ocurrencia(s)" in subject
    assert EMPRESA_RUC in body

    # Ambos JobRun quedan marcados como alertados -> segunda corrida envía 0
    assert JobRun.objects.filter(alerta_enviada=True).count() == 2
    assert dispatch_grouped_error_alerts(dispatcher) == 0


def test_telegram_and_smtp_channels_never_leak_secrets() -> None:
    with respx.mock(assert_all_called=True) as router:
        route_ok = router.post("https://api.telegram.org/botOK-TOKEN/sendMessage").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        router.post("https://api.telegram.org/botSECRET-TOKEN-XYZ/sendMessage").mock(
            return_value=httpx.Response(500)
        )
        with httpx.Client() as http:
            TelegramChannel(http, "OK-TOKEN", "123").send("Asunto", "Cuerpo")
            assert json.loads(route_ok.calls[0].request.content)["chat_id"] == "123"

            dispatcher = AlertDispatcher([TelegramChannel(http, "SECRET-TOKEN-XYZ", "123")])
            with patch("apps.core.alerts.logger") as log:
                assert dispatcher.notify("S", "B") is False
            assert "SECRET-TOKEN-XYZ" not in str(log.error.call_args)

    with patch("apps.core.alerts.smtplib.SMTP") as smtp_cls:
        SmtpChannel("smtp.test", 587, "bot@jyt.pe", ["ops@jyt.pe"], username="u", password="p").send("S", "B")
    smtp = smtp_cls.return_value
    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with("u", "p")


@pytest.mark.django_db
def test_voucher_ingest_job_deduplicates_sha256_before_calling_ai(tmp_path: Path) -> None:
    company = _make_company()
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    inbox.mkdir()
    (inbox / "pago1.png").write_bytes(b"\x89PNG-v1")

    class CountingExtractor:
        def __init__(self) -> None:
            self.calls = 0

        def extract(
            self,
            document: VoucherDocument,
            *,
            company_ruc: str | None = None,
            company_name: str | None = None,
        ) -> ExtractionOutput:
            self.calls += 1
            return ExtractionOutput(
                vouchers=(
                    NormalizedVoucher(
                        entidad=EntidadFinanciera.BCP,
                        direccion=DireccionVoucher.INGRESO,
                        monto=Decimal("500.00"),
                        moneda="PEN",
                        fecha_pago=date(2026, 11, 25),
                        numero_operacion="555666",
                        titular_origen="CLIENTE ALFA SAC",
                        documento_origen=CLIENTE_RUC,
                    ),
                ),
                raw_batch={"ok": True},
            )

    extractor = CountingExtractor()
    run1 = run_voucher_ingest_for_company(
        company, extractor=extractor, inbox_dir=inbox, archive_dir=archive, today=TODAY
    )
    run2 = run_voucher_ingest_for_company(
        company, extractor=extractor, inbox_dir=inbox, archive_dir=archive, today=TODAY
    )

    assert run1 is not None and run1.estado == EstadoJobRun.OK and run1.registros_procesados == 1
    assert run2 is not None and run2.estado == EstadoJobRun.OK and run2.registros_procesados == 0
    # La IA solo fue invocada 1 vez: la segunda corrida omitió por SHA-256
    assert extractor.calls == 1
    assert VoucherPago.objects.filter(company=company).count() == 1


@pytest.mark.django_db
def test_reconcile_job_and_run_jobs_command() -> None:
    company = _make_company()
    comp = ComprobanteSunat.objects.create(
        company=company,
        registro=TipoRegistro.VENTA,
        periodo="202611",
        tipo_comprobante="01",
        serie="F001",
        numero="77",
        fecha_emision=date(2026, 11, 20),
        ruc_contraparte=CLIENTE_RUC,
        razon_social_contraparte="CLIENTE ALFA S.A.C.",
        moneda="PEN",
        importe_total=Decimal("500.00"),
    )
    VoucherPago.objects.create(
        company=company,
        file_sha256="9" * 64,
        direccion=DireccionVoucher.INGRESO,
        entidad=EntidadFinanciera.BCP,
        numero_operacion="777888",
        fecha_pago=date(2026, 11, 22),
        moneda="PEN",
        monto=Decimal("500.00"),
        titular_origen_destino="CLIENTE ALFA SAC",
        archivo_ruta="archive/v9.png",
        json_crudo={"documento_origen": CLIENTE_RUC},
        validacion_ok=True,
    )

    out = io.StringIO()
    call_command("run_jobs", job="reconcile", ruc=EMPRESA_RUC, stdout=out)
    assert "reconcile: OK" in out.getvalue()
    comp.refresh_from_db()
    assert comp.estado_pago == EstadoPagoComprobante.CONCILIADO

    run_again = run_reconcile_for_company(company)
    assert run_again is not None and run_again.registros_procesados == 0
