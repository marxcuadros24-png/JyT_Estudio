# SunatAuto V1 (Django 5)

Sistema multi-empresa de automatización contable para Perú construido en **Django 5.2 + MySQL 8 + Docker**:

1. **Multi-empresa seguro:** gestiona múltiples contribuyentes en `Company` con credenciales SUNAT (`client_id`, `client_secret`, `usuario_sol`, `clave_sol`) cifradas con Fernet (`ENCRYPTION_KEY`) y formulario seguro en Django Admin.
2. **SUNAT SIRE (RCE y RVIE):** OAuth2 con caché por empresa y refresh automático en `401`, máquina de estados persistida en `SireTicket`, polling, descarga de ZIP y parseo tolerante de TXT/CSV (incluye Notas de Crédito/Débito `doc_modificado_*` y detección de anulados).
3. **Ingesta de vouchers con IA:** escaneo de carpeta local con SHA-256 en streaming (deduplicado **antes** de llamar a la IA), respaldo inmutable de originales, soporte 1 PDF → N vouchers (pagos masivos) con Gemini Structured Outputs (`Protocol VoucherExtractor`) y validación determinística (RUC módulo 11, DNI, montos `Decimal`, fechas plausibles, regex por banco y enmascaramiento de cuentas Ley 29733).
4. **Motor de conciliación:** scoring `Decimal` (0–100), descuento automático de Notas de Crédito `07` y detracciones/retenciones, pagos parciales y FIFO, soporte multimoneda (`ExchangeRate`), transacciones `select_for_update()` y derivación a `ReviewQueueItem` si `score < 85` o hay empate. Soft-cancel con auditoría de usuario real en Django Admin.
5. **Reportes Excel:** `.xlsx` con 3 hojas formateadas (`Conciliados`, `Pendientes`, `Revisión Manual`), generable por CLI (`export_report`) o descargable desde `CompanyAdmin`.
6. **Automatización y alertas:** APScheduler (`max_instances=1`) + `MySQL GET_LOCK`, historial `JobRun` (`RUNNING` → `OK`/`ADVERTENCIA`/`ERROR`) y alertas agrupadas por `error_fingerprint` (Telegram / SMTP).

## Puesta en marcha con Docker

```bash
cp .env.example .env
# 1) Generar ENCRYPTION_KEY y colocarla en .env:
docker compose run --rm app-scheduler generate_key

# 2) Levantar MySQL + scheduler + Django Admin (puerto 8000):
docker compose up -d --build

# 3) Aplicar migraciones y crear superusuario para el panel contable:
docker compose run --rm web migrate
docker compose run --rm web createsuperuser

# 4) Registrar una empresa con credenciales SUNAT cifradas:
docker compose run --rm web register_company --ruc 20131312955 --razon-social "MI EMPRESA S.A.C."
```

Panel web contable: `http://localhost:8000/admin/`

## Desarrollo local

```powershell
cd sunat-auto
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"

.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py createsuperuser
.\.venv\Scripts\python manage.py runserver

# Comandos manuales
.\.venv\Scripts\python manage.py run_jobs --job all --ruc 20131312955
.\.venv\Scripts\python manage.py export_report --ruc 20131312955 --periodo 202611

# Calidad y pruebas
.\.venv\Scripts\ruff check config apps tests --exclude "*/migrations/*"
.\.venv\Scripts\pytest -v
```
