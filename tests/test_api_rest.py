from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.core.models import Company, CompanyMembership, RolEmpresa
from apps.reconciliation.models import ReviewQueueItem, TipoEntidadRevision
from apps.sunat.models import ComprobanteSunat, EstadoPagoComprobante, TipoRegistro
from apps.vouchers.models import DireccionVoucher, EntidadFinanciera, VoucherPago

EMPRESA_RUC = "20131312955"
CLIENTE_RUC = "20509876543"


@pytest.mark.django_db
def test_api_rbac_optimistic_lock_excel_injection_and_magic_bytes() -> None:
    user_model = get_user_model()
    admin_user = user_model.objects.create_user(username="admin_jyt", password="Password123!", is_staff=True)
    readonly_user = user_model.objects.create_user(username="lector", password="Password123!")
    outsider_user = user_model.objects.create_user(username="otro_contador", password="Password123!")

    client = APIClient()
    assert client.get("/api/v1/companies/").status_code == 403

    # Login admin
    assert (
        client.post(
            "/api/v1/auth/login/", {"username": "admin_jyt", "password": "Password123!"}, format="json"
        ).status_code
        == 200
    )

    # Crear empresa -> asigna automáticamente membresía ADMIN al creador y nunca devuelve secretos
    resp_create = client.post(
        "/api/v1/companies/",
        {
            "ruc": EMPRESA_RUC,
            "razon_social": "JYT ESTUDIO CONTABLE S.A.C.",
            "client_id": "cid-1",
            "client_secret": "SECRET-1",
            "usuario_sol": "MODDATOS",
            "clave_sol": "CLAVE-1",
        },
        format="json",
    )
    assert resp_create.status_code == 201
    body = resp_create.json()
    company_id = body["id"]
    assert body["credenciales_configuradas"] is True
    assert body["rol_usuario"] == RolEmpresa.ADMIN
    assert "SECRET-1" not in str(body)

    company = Company.objects.get(pk=company_id)
    CompanyMembership.objects.create(user=readonly_user, company=company, rol=RolEmpresa.LECTURA)

    # Comprobante con intento de formula injection en razón social
    comp = ComprobanteSunat.objects.create(
        company=company,
        registro=TipoRegistro.VENTA,
        periodo="202611",
        tipo_comprobante="01",
        serie="F001",
        numero="100",
        fecha_emision=date(2026, 11, 10),
        ruc_contraparte=CLIENTE_RUC,
        razon_social_contraparte='=HYPERLINK("http://evil.example")',
        moneda="PEN",
        importe_total=Decimal("1000.00"),
    )
    voucher = VoucherPago.objects.create(
        company=company,
        file_sha256="1" * 64,
        direccion=DireccionVoucher.INGRESO,
        entidad=EntidadFinanciera.BCP,
        numero_operacion="112233",
        fecha_pago=date(2026, 11, 12),
        moneda="PEN",
        monto=Decimal("1000.00"),
        titular_origen_destino="CLIENTE ALFA SAC",
        archivo_ruta="archive/v1.png",
        json_crudo={"documento_origen": CLIENTE_RUC},
        validacion_ok=True,
    )
    review = ReviewQueueItem.enqueue(
        company=company,
        entidad_tipo=TipoEntidadRevision.VOUCHER,
        entidad_id=voucher.pk,
        motivo="Empate simulado",
        candidatos=[
            {
                "comprobante_id": comp.pk,
                "referencia": "F001-100",
                "score": "80.00",
                "saldo_pendiente": "1000.00",
            }
        ],
    )

    # 1) Aislamiento: outsider_user NO puede ver empresas ni acceder por company_id manipulado
    outsider_client = APIClient()
    outsider_client.force_authenticate(user=outsider_user)
    assert outsider_client.get("/api/v1/companies/").json() == []
    assert outsider_client.get(f"/api/v1/companies/{company_id}/dashboard/").status_code == 403
    assert outsider_client.get(f"/api/v1/companies/{company_id}/reports/excel/").status_code == 403

    # 2) Rol LECTURA puede leer pero NO puede disparar jobs ni conciliar
    ro_client = APIClient()
    ro_client.force_authenticate(user=readonly_user)
    assert ro_client.get(f"/api/v1/companies/{company_id}/dashboard/").status_code == 200
    assert (
        ro_client.post(
            f"/api/v1/companies/{company_id}/jobs/trigger/", {"job": "reconcile"}, format="json"
        ).status_code
        == 403
    )

    # 3) Paginación en comprobantes
    comp_page = client.get(f"/api/v1/companies/{company_id}/comprobantes/?page=1&page_size=10").json()
    assert comp_page["count"] == 1
    assert len(comp_page["results"]) == 1

    # 4) Magic bytes: archivo .png falso rechazado con 400
    fake_png = SimpleUploadedFile("fake.png", b"esto no es un png real", content_type="image/png")
    upload_resp = client.post(
        f"/api/v1/companies/{company_id}/vouchers/upload/", {"file": fake_png}, format="multipart"
    )
    assert upload_resp.status_code == 400

    # 5) Control optimista en ReviewQueue: primera conciliación OK, segunda con misma version -> 409
    review_list = client.get(f"/api/v1/companies/{company_id}/review-queue/").json()
    assert review_list[0]["version"] == 1
    assert review_list[0]["candidatos_json"][0]["monto_sugerido"] == "1000.00"

    rec1 = client.post(
        f"/api/v1/companies/{company_id}/review-queue/{review.pk}/reconcile/",
        {"comprobante_id": comp.pk, "monto_aplicado": "1000.00", "version": 1},
        format="json",
    )
    assert rec1.status_code == 201
    alloc_id = rec1.json()["id"]

    rec2_conflict = client.post(
        f"/api/v1/companies/{company_id}/review-queue/{review.pk}/reconcile/",
        {"comprobante_id": comp.pk, "monto_aplicado": "1000.00", "version": 1},
        format="json",
    )
    assert rec2_conflict.status_code == 409
    assert admin_user.username in rec2_conflict.json()["detail"]

    # 6) Excel formula injection neutralizada
    xlsx_resp = client.get(f"/api/v1/companies/{company_id}/reports/excel/?periodo=202611")
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    ws_conc = wb["Conciliados"]
    razon_cell = str(ws_conc.cell(row=2, column=7).value)
    assert razon_cell.startswith("'=HYPERLINK")

    # 7) Soft-cancel
    cancel = client.post(
        f"/api/v1/companies/{company_id}/allocations/{alloc_id}/cancel/",
        {"motivo": "Reversión"},
        format="json",
    )
    assert cancel.status_code == 200
    comp.refresh_from_db()
    assert comp.estado_pago == EstadoPagoComprobante.PENDIENTE


@pytest.mark.django_db
def test_api_security_hardening_regressions() -> None:
    user_model = get_user_model()
    admin_user = user_model.objects.create_user(username="sec_admin", password="Password123!", is_staff=True)
    contador_user = user_model.objects.create_user(username="sec_contador", password="Password123!")
    outsider_user = user_model.objects.create_user(username="sec_outsider", password="Password123!")

    company = Company(ruc="20131312955", razon_social="EMPRESA SEGURA S.A.C.")
    company.set_sunat_credentials(
        client_id="cid-sec",
        client_secret="secret-sec",
        usuario_sol="MODDATOS",
        clave_sol="clave-sec",
    )
    company.save()
    CompanyMembership.objects.create(user=admin_user, company=company, rol=RolEmpresa.ADMIN)
    CompanyMembership.objects.create(user=contador_user, company=company, rol=RolEmpresa.CONTADOR)

    # 1) CONTADOR no puede rotar credenciales ni desactivar la empresa (solo ADMIN)
    contador_client = APIClient()
    contador_client.force_authenticate(user=contador_user)
    patch_denied = contador_client.patch(
        f"/api/v1/companies/{company.pk}/", {"activo": False}, format="json"
    )
    assert patch_denied.status_code == 403

    admin_client = APIClient()
    admin_client.force_authenticate(user=admin_user)
    patch_ok = admin_client.patch(
        f"/api/v1/companies/{company.pk}/", {"razon_social": "EMPRESA ACTUALIZADA S.A.C."}, format="json"
    )
    assert patch_ok.status_code == 200

    # 2) Sin enumeración de company_id: misma respuesta 403 exista o no el ID
    outsider_client = APIClient()
    outsider_client.force_authenticate(user=outsider_user)
    assert outsider_client.get(f"/api/v1/companies/{company.pk}/dashboard/").status_code == 403
    assert outsider_client.get("/api/v1/companies/999999/dashboard/").status_code == 403

    # 3) Periodo inválido en exportación Excel rechazado con 400 (evita inyección en Content-Disposition)
    bad_excel = admin_client.get(
        f'/api/v1/companies/{company.pk}/reports/excel/?periodo=202611";filename="evil.xlsx'
    )
    assert bad_excel.status_code == 400
