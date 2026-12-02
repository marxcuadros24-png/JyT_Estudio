from __future__ import annotations

import io
import json
import zipfile
from datetime import date, time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from django.core.management import call_command
from django.db import IntegrityError
from tenacity import wait_none

from apps.core.crypto import CredentialCipher, CryptoError
from apps.core.locks import mysql_advisory_lock
from apps.core.models import Company, SunatCompanyCredentials
from apps.reconciliation.models import (
    MetodoConciliacion,
    PaymentAllocation,
    ReviewQueueItem,
    TipoEntidadRevision,
)
from apps.sunat.auth import SunatAuthClient, SunatAuthError
from apps.sunat.models import (
    ComprobanteSunat,
    EstadoPagoComprobante,
    EstadoSunatComprobante,
    EstadoTicketSire,
    SireTicket,
    TipoRegistro,
)
from apps.sunat.parsers import SireParseError, parse_sire_archive, parse_sire_text
from apps.sunat.sire_client import SireClient, SireTicketTimeoutError, upsert_comprobantes
from apps.vouchers.base import VoucherDocument, VoucherExtractionError, VoucherExtractor
from apps.vouchers.folder_watcher import FolderWatcher, compute_file_sha256
from apps.vouchers.gemini_extractor import GeminiVoucherExtractor
from apps.vouchers.models import (
    DireccionVoucher,
    EntidadFinanciera,
    EstadoConciliacionVoucher,
    VoucherFile,
    VoucherPago,
)
from apps.vouchers.schemas import VoucherExtractionBatch, VoucherExtractionItem
from apps.vouchers.services import save_extracted_voucher
from apps.vouchers.validators import (
    mask_account,
    normalize_extraction_item,
    validate_ruc_mod11,
    validate_voucher,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
AUTH_URL = "https://api-seguridad.sunat.gob.pe/v1/clientessol"
SIRE_URL = "https://api-sire.sunat.gob.pe/v1/contribuyente/migeigv/libros"
EMPRESA_RUC = "20131312955"
CLIENTE_RUC = "20100047218"
TODAY = date(2026, 12, 1)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _load_json(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def _zip_fixture(name: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(name, (FIXTURES_DIR / name).read_bytes())
    return buf.getvalue()


def _make_item(**overrides: Any) -> VoucherExtractionItem:
    data: dict[str, Any] = {
        "entidad": EntidadFinanciera.BCP,
        "direccion": DireccionVoucher.INGRESO,
        "monto": "1,250.50",
        "moneda": "PEN",
        "fecha_pago": "2026-11-28",
        "hora_pago": "3:45 p. m.",
        "numero_operacion": "0012-3456",
        "titular_origen": "CLIENTE ALFA S.A.C.",
        "documento_origen": CLIENTE_RUC,
        "titular_destino": "JYT ESTUDIO CONTABLE S.A.C.",
        "documento_destino": EMPRESA_RUC,
        "cuenta_destino": "191-12345678-0-99",
    }
    data.update(overrides)
    return VoucherExtractionItem.model_validate(data)


# --- FASE 1: Base, Seguridad, Comandos y Constraints ---


def test_fernet_cipher_and_generate_key_command() -> None:
    out = io.StringIO()
    call_command("generate_key", stdout=out)
    key = out.getvalue().strip()
    cipher = CredentialCipher(key)
    enc = cipher.encrypt("clave-sol")
    assert enc != "clave-sol"
    assert cipher.decrypt(enc) == "clave-sol"

    with pytest.raises(CryptoError):
        CredentialCipher("invalida")


@pytest.mark.django_db
def test_register_company_command_encrypts_and_is_idempotent() -> None:
    out = io.StringIO()
    call_command(
        "register_company",
        ruc=EMPRESA_RUC,
        razon_social="JYT ESTUDIO CONTABLE S.A.C.",
        client_id="cid-01",
        client_secret="SUPER-SECRET-99",
        usuario_sol="MODDATOS",
        clave_sol="CLAVE-SOL-99",
        stdout=out,
    )
    output = out.getvalue()
    assert "Empresa registrada" in output
    assert "SUPER-SECRET-99" not in output
    assert "CLAVE-SOL-99" not in output

    company = Company.objects.get(ruc=EMPRESA_RUC)
    assert company.sunat_client_secret_enc != "SUPER-SECRET-99"
    creds = company.get_sunat_credentials()
    assert creds.oauth_username == f"{EMPRESA_RUC}MODDATOS"
    assert creds.clave_sol == "CLAVE-SOL-99"

    # Re-ejecución actualiza sin duplicar
    call_command(
        "register_company",
        ruc=EMPRESA_RUC,
        razon_social="JYT ESTUDIO ACTUALIZADO S.A.C.",
        client_id="cid-02",
        client_secret="SECRET-02",
        usuario_sol="ADMIN01",
        clave_sol="CLAVE-02",
        stdout=io.StringIO(),
    )
    assert Company.objects.count() == 1
    company.refresh_from_db()
    assert company.get_sunat_credentials().clave_sol == "CLAVE-02"


@pytest.mark.django_db
def test_soft_cancel_allocations_review_reopen_and_locks() -> None:
    company = Company(ruc=EMPRESA_RUC, razon_social="DEMO SAC")
    company.set_sunat_credentials(client_id="c", client_secret="s", usuario_sol="u", clave_sol="p")
    company.save()

    comp = ComprobanteSunat.objects.create(
        company=company,
        registro=TipoRegistro.VENTA,
        periodo="202611",
        tipo_comprobante="01",
        serie="F001",
        numero="10",
        fecha_emision=date(2026, 11, 10),
        ruc_contraparte=CLIENTE_RUC,
        importe_total=Decimal("1180.00"),
        monto_detraccion=Decimal("142.00"),
    )
    vf = VoucherFile.objects.create(
        company=company,
        file_sha256="a" * 64,
        nombre="lote.pdf",
        storage_uri="archive/lote.pdf",
        mime_type="application/pdf",
        tamano_bytes=1024,
    )
    v1 = VoucherPago.objects.create(
        company=company,
        voucher_file=vf,
        file_sha256=vf.file_sha256,
        direccion=DireccionVoucher.INGRESO,
        entidad=EntidadFinanciera.BCP,
        numero_operacion="111111",
        fecha_pago=date(2026, 11, 12),
        moneda="PEN",
        monto=Decimal("500.00"),
        archivo_ruta=vf.storage_uri,
        validacion_ok=True,
    )

    alloc = PaymentAllocation.objects.create(
        company=company,
        comprobante=comp,
        voucher=v1,
        moneda_comprobante="PEN",
        moneda_voucher="PEN",
        monto_aplicado=Decimal("500.00"),
        monto_voucher_aplicado=Decimal("500.00"),
        score=Decimal("95.00"),
        metodo=MetodoConciliacion.AUTOMATICO,
    )
    alloc.anular(motivo="Reclasificación")
    # Permite re-conciliar el mismo par tras soft-cancel
    PaymentAllocation.objects.create(
        company=company,
        comprobante=comp,
        voucher=v1,
        moneda_comprobante="PEN",
        moneda_voucher="PEN",
        monto_aplicado=Decimal("500.00"),
        monto_voucher_aplicado=Decimal("500.00"),
        metodo=MetodoConciliacion.MANUAL,
    )
    assert PaymentAllocation.objects.count() == 2

    rev = ReviewQueueItem.enqueue(
        company=company,
        entidad_tipo=TipoEntidadRevision.VOUCHER,
        entidad_id=v1.pk,
        motivo="Ambiguo",
    )
    rev.resolve()
    ReviewQueueItem.enqueue(
        company=company,
        entidad_tipo=TipoEntidadRevision.VOUCHER,
        entidad_id=v1.pk,
        motivo="Reabierto",
    )
    assert ReviewQueueItem.objects.count() == 2

    with pytest.raises(IntegrityError):
        VoucherFile.objects.create(
            company=company,
            file_sha256="a" * 64,
            nombre="dup.pdf",
            storage_uri="archive/dup.pdf",
            mime_type="application/pdf",
        )

    with mysql_advisory_lock("job_test") as got:
        assert got is True


# --- FASE 2: SUNAT SIRE (OAuth2 + Tickets + Parsers + Upsert) ---


@pytest.mark.django_db
def test_sire_full_flow_with_respx_and_django_orm() -> None:
    company = Company(ruc=EMPRESA_RUC, razon_social="JYT ESTUDIO CONTABLE SAC")
    company.set_sunat_credentials(
        client_id="client-empresa-1", client_secret="secret-1", usuario_sol="USER01", clave_sol="clave-1"
    )
    company.save()
    creds = company.get_sunat_credentials()
    clock = FakeClock()

    with respx.mock(assert_all_called=True) as router:
        router.post(f"{AUTH_URL}/client-empresa-1/oauth2/token/").mock(
            return_value=httpx.Response(200, json=_load_json("sunat_token_ok.json"))
        )
        router.get(f"{SIRE_URL}/rvie/propuesta/web/propuesta/202611/exportapropuesta").mock(
            return_value=httpx.Response(200, json=_load_json("sire_ticket_created.json"))
        )
        router.get(f"{SIRE_URL}/rvierce/gestionprocesosmasivos/web/masivo/consultaestadotickets").mock(
            side_effect=[
                httpx.Response(200, json=_load_json("sire_ticket_processing.json")),
                httpx.Response(200, json=_load_json("sire_ticket_finished.json")),
            ]
        )
        router.get(f"{SIRE_URL}/rvierce/gestionprocesosmasivos/web/masivo/archivoreporte").mock(
            return_value=httpx.Response(200, content=_zip_fixture("sire_rvie_sample.txt"))
        )

        with httpx.Client() as http:
            auth = SunatAuthClient(http, AUTH_URL, clock=clock, retry_wait=wait_none())
            sire = SireClient(
                http,
                auth,
                SIRE_URL,
                poll_seconds=5.0,
                max_wait_seconds=60.0,
                sleep=clock.advance,
                clock=clock,
                retry_wait=wait_none(),
            )
            parsed = sire.obtener_propuesta(company, creds, TipoRegistro.VENTA, "202611")
            assert upsert_comprobantes(company, parsed.comprobantes) == 3
            assert upsert_comprobantes(company, parsed.comprobantes) == 3

    ticket = SireTicket.objects.get(company=company, ticket_id="20261100000123")
    assert ticket.estado == EstadoTicketSire.TERMINADO
    assert ticket.intentos == 2

    assert ComprobanteSunat.objects.filter(company=company).count() == 3
    nc = ComprobanteSunat.objects.get(company=company, tipo_comprobante="07")
    assert (nc.doc_modificado_tipo, nc.doc_modificado_serie, nc.doc_modificado_numero) == (
        "01",
        "F001",
        "100",
    )
    anulado = ComprobanteSunat.objects.get(company=company, numero="101")
    assert anulado.estado_sunat == EstadoSunatComprobante.ANULADO
    assert anulado.estado_pago == EstadoPagoComprobante.ANULADO


@pytest.mark.django_db
def test_sire_401_refresh_and_timeout_persists_error() -> None:
    company = Company(ruc=EMPRESA_RUC, razon_social="DEMO SAC")
    company.set_sunat_credentials(
        client_id="client-1", client_secret="sec-1", usuario_sol="U1", clave_sol="P1"
    )
    company.save()
    creds: SunatCompanyCredentials = company.get_sunat_credentials()
    clock = FakeClock()

    with respx.mock() as router:
        tok_route = router.post(f"{AUTH_URL}/client-1/oauth2/token/").mock(
            side_effect=[
                httpx.Response(200, json={"access_token": "old", "expires_in": 3600}),
                httpx.Response(200, json={"access_token": "new", "expires_in": 3600}),
                httpx.Response(401, json={"error_description": "Clave inválida"}),
            ]
        )
        router.get(f"{SIRE_URL}/rce/propuesta/web/propuesta/202611/exportacioncomprobantepropuesta").mock(
            side_effect=[
                httpx.Response(401),
                httpx.Response(200, json={"numTicket": "T-TO"}),
            ]
        )
        router.get(f"{SIRE_URL}/rvierce/gestionprocesosmasivos/web/masivo/consultaestadotickets").mock(
            return_value=httpx.Response(
                200,
                json={
                    "registros": [
                        {"numTicket": "T-TO", "codEstadoProceso": "02", "desEstadoProceso": "En proceso"}
                    ]
                },
            )
        )

        with httpx.Client() as http:
            auth = SunatAuthClient(http, AUTH_URL, clock=clock, retry_wait=wait_none())
            sire = SireClient(
                http,
                auth,
                SIRE_URL,
                poll_seconds=5.0,
                max_wait_seconds=10.0,
                sleep=clock.advance,
                clock=clock,
                retry_wait=wait_none(),
            )
            with pytest.raises(SireTicketTimeoutError):
                sire.obtener_propuesta(company, creds, TipoRegistro.COMPRA, "202611")

            auth.invalidate(company.pk)
            with pytest.raises(SunatAuthError, match="Clave inválida"):
                auth.get_token(company.pk, creds)

        assert tok_route.call_count == 3

    ticket = SireTicket.objects.get(company=company, ticket_id="T-TO")
    assert ticket.estado == EstadoTicketSire.ERROR


def test_parsers_rce_usd_and_errors() -> None:
    res = parse_sire_archive(_zip_fixture("sire_rce_sample.txt"), TipoRegistro.COMPRA, "202611")
    assert len(res.comprobantes) == 1
    assert res.comprobantes[0].tipo_cambio == Decimal("3.7540")
    with pytest.raises(SireParseError):
        parse_sire_text("Periodo|Ruc\n202611|20131312955\n", TipoRegistro.VENTA, "202611")


# --- FASE 3: Ingesta, Validators, Gemini Extractor y Persistencia ---


def test_validators_and_folder_watcher(tmp_path: Path) -> None:
    assert validate_ruc_mod11(EMPRESA_RUC) is True
    assert validate_ruc_mod11("20131312954") is False
    assert mask_account("191-12345678-0-99") == "****8099"

    v = normalize_extraction_item(_make_item())
    assert v.monto == Decimal("1250.50")
    assert v.hora_pago == time(15, 45)
    assert validate_voucher(v, today=TODAY).ok is True

    bad = normalize_extraction_item(_make_item(fecha_pago="2026-12-10", numero_operacion="BAD"))
    res = validate_voucher(bad, today=TODAY)
    assert res.ok is False

    inbox, archive = tmp_path / "inbox", tmp_path / "archive"
    inbox.mkdir()
    (inbox / "pago.png").write_bytes(b"\x89PNG-1")
    watcher = FolderWatcher(inbox, archive)
    [cand] = watcher.scan()
    assert cand.sha256 == compute_file_sha256(inbox / "pago.png")
    backup = watcher.backup_original(cand, company_ruc=EMPRESA_RUC, ref_date=TODAY)
    assert backup.exists()


def test_gemini_extractor_protocol_and_batch() -> None:
    batch = VoucherExtractionBatch(
        es_documento_valido=True,
        vouchers=[
            _make_item(numero_operacion="111111"),
            _make_item(numero_operacion="222222", monto="80.00"),
        ],
    )
    models = SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(parsed=batch, text=None))
    extractor = GeminiVoucherExtractor(
        SimpleNamespace(models=models), "gemini-2.5-flash", max_file_bytes=4096, retry_wait=wait_none()
    )
    assert isinstance(extractor, VoucherExtractor)
    doc = VoucherDocument("lote.pdf", b"%PDF", "application/pdf", "b" * 64)
    out = extractor.extract(doc, company_ruc=EMPRESA_RUC)
    assert len(out.vouchers) == 2

    extractor_small = GeminiVoucherExtractor(
        SimpleNamespace(models=models), "gemini-2.5-flash", max_file_bytes=2, retry_wait=wait_none()
    )
    with pytest.raises(VoucherExtractionError, match="excede"):
        extractor_small.extract(doc)


@pytest.mark.django_db
def test_save_extracted_voucher_handles_invalid_and_duplicate_conflict() -> None:
    company = Company(ruc=EMPRESA_RUC, razon_social="JYT SAC")
    company.set_sunat_credentials(client_id="c", client_secret="s", usuario_sol="u", clave_sol="p")
    company.save()

    vf1 = VoucherFile.objects.create(
        company=company,
        file_sha256="1" * 64,
        nombre="v1.png",
        storage_uri="archive/v1.png",
        mime_type="image/png",
    )
    v_ok = normalize_extraction_item(_make_item())
    row1, is_new = save_extracted_voucher(
        company=company, voucher_file=vf1, voucher=v_ok, validation=validate_voucher(v_ok, today=TODAY)
    )
    assert is_new is True
    assert row1.estado_conciliacion == EstadoConciliacionVoucher.PENDIENTE

    # Conflicto de operación desde otro archivo -> review_queue
    vf2 = VoucherFile.objects.create(
        company=company,
        file_sha256="2" * 64,
        nombre="v1_copia.jpg",
        storage_uri="archive/v1_copia.jpg",
        mime_type="image/jpeg",
    )
    row_dup, is_new_dup = save_extracted_voucher(
        company=company, voucher_file=vf2, voucher=v_ok, validation=validate_voucher(v_ok, today=TODAY)
    )
    assert is_new_dup is False
    assert row_dup.pk == row1.pk

    # Validación fallida -> REVISION_MANUAL + review_queue
    vf3 = VoucherFile.objects.create(
        company=company,
        file_sha256="3" * 64,
        nombre="v3.png",
        storage_uri="archive/v3.png",
        mime_type="image/png",
    )
    v_bad = normalize_extraction_item(_make_item(numero_operacion=None, monto="25.00"))
    row3, _ = save_extracted_voucher(
        company=company, voucher_file=vf3, voucher=v_bad, validation=validate_voucher(v_bad, today=TODAY)
    )
    assert row3.validacion_ok is False
    assert row3.estado_conciliacion == EstadoConciliacionVoucher.REVISION_MANUAL
    assert ReviewQueueItem.objects.filter(company=company, resuelto=False).count() == 2
