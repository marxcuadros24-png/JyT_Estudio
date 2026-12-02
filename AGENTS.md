# AGENTS.md — SunatAuto V1 (Django 5)

Guía de contexto, arquitectura y reglas obligatorias para trabajar en **SunatAuto V1** (sistema multi-empresa de automatización contable Perú — SUNAT SIRE + IA vouchers + conciliación + reportes Excel).

## Stack Tecnológico

- **Framework:** Django 5.2 LTS (`config/` + `apps/`) con Django Admin como panel contable.
- **Python:** 3.11+ (entorno local `.venv` en Python 3.13), type hints estrictos y `Decimal` para **todo** valor monetario y puntaje (prohibido `float`).
- **Base de datos:** MySQL 8 (`PyMySQL` registrado vía `config/__init__.py`) en UTC (`TIME_ZONE="UTC"`, `USE_TZ=True`, `init_command="SET sql_mode='STRICT_TRANS_TABLES', time_zone='+00:00'"`); SQLite para dev/tests rápidos.
- **Seguridad:** `cryptography.fernet.Fernet` (`apps/core/crypto.py`) para cifrar credenciales SUNAT (`client_id`, `client_secret`, `usuario_sol`, `clave_sol`) usando `ENCRYPTION_KEY`. Nunca loguear ni exponer tokens o claves.
- **HTTP / SUNAT:** `httpx` + `tenacity` (backoff exponencial + refresh automático de token en `401`).
- **IA / OCR:** `google-genai` (Gemini) con Structured Outputs (Pydantic v2), desacoplado detrás de `Protocol VoucherExtractor`.
- **Reportes:** `openpyxl` (.xlsx con 3 hojas formateadas).
- **Testing & Lint:** `pytest` + `pytest-django` + `respx` + `ruff`.

## Arquitectura de Carpetas

```text
sunat-auto/
├── manage.py
├── pyproject.toml
├── pytest.ini
├── .env.example
├── config/
│   ├── __init__.py               # PyMySQL shim para Django 5
│   ├── settings.py               # Configuración desde .env (MySQL UTC / SQLite)
│   ├── urls.py                   # /admin/
│   └── wsgi.py
├── apps/
│   ├── core/                     # Company (Fernet), ExchangeRate, JobRun, locks.py (GET_LOCK),
│   │                             # crypto.py, http_utils.py, admin.py (form seguro + descarga Excel),
│   │                             # commands: generate_key, register_company
│   ├── sunat/                    # SireTicket, ComprobanteSunat, auth.py (OAuth2 multi-empresa),
│   │                             # parsers.py (ZIP/TXT/CSV RCE & RVIE), sire_client.py (máquina de estados)
│   ├── vouchers/                 # VoucherFile (1:N), VoucherPago, folder_watcher.py (SHA-256 + backup),
│   │                             # schemas.py, validators.py (RUC mod 11 + regex por banco),
│   │                             # base.py (Protocol), gemini_extractor.py, services.py
│   └── reconciliation/           # PaymentAllocation (multimoneda + soft-cancel), ReviewQueueItem (1 abierta),
│                                 # scoring.py, allocations.py (saldos + NC 07 + select_for_update),
│                                 # matcher.py (score >= 85 sin empate), excel_report.py,
│                                 # command: export_report
└── tests/
    ├── fixtures/                 # Respuestas JSON/TXT mock de SUNAT SIRE
    ├── conftest.py
    ├── test_django_phases_1_to_3.py
    ├── test_phase4_reconciliation.py
    └── test_phase5_export.py
```

## Reglas Críticas (No Negociables)

1. **Aislamiento multi-empresa:** Todas las tablas de negocio llevan `company` (`FK -> Company`, `on_delete=RESTRICT`). Nunca cruzar vouchers de una empresa con comprobantes de otra (`apply_allocations` lo valida explícitamente).
2. **Dinero y puntajes en `Decimal`:** Prohibido usar `float` para importes, saldos, tipos de cambio o scores.
3. **Validación determinística obligatoria:** No confiar en el score del LLM. Validar siempre RUC módulo 11 (`validate_ruc_mod11`), DNI (8 dígitos), monto `> 0`, fecha no futura ni mayor a 365 días, regex de `numero_operacion` por entidad, y deduplicar por `file_sha256` en `VoucherFile` **antes** de invocar a la IA.
4. **Cuentas enmascaradas (Ley 29733):** Guardar únicamente `cuenta_destino_masked` (`****1234`), nunca cuentas completas en claro.
5. **Notas de Crédito (`07`) y comprobantes anulados:** Al calcular el saldo real (`compute_comprobante_balance`), descontar siempre las NC `07` que referencien `doc_modificado_*` y las detracciones/retenciones. Nunca conciliar un comprobante con `estado_sunat = ANULADO`.
6. **Invariantes transaccionales:** Toda imputación en `apply_allocations` y anulación en `cancel_allocation` corre dentro de `transaction.atomic()` con `select_for_update()` ordenado por `pk` (voucher → comprobantes).
7. **Umbral de conciliación:** Auto-conciliar solo si `score >= 85.00` y sin empate (`margen >= 5.00`), o en pagos parciales/FIFO con contraparte fuertemente identificada. Todo caso ambiguo, empate o fallo de validación se registra en `ReviewQueueItem` con el motivo exacto y `candidatos_json`.
8. **Soft-cancel y reapertura:** `PaymentAllocation` usa `activa=True` / `activa=None` y `ReviewQueueItem` usa `abierta_flag=True` / `abierta_flag=None` para garantizar unicidad activa sin bloquear anulaciones ni reaperturas históricas.

## Comandos Frecuentes

```powershell
cd sunat-auto

# Verificación de Django, lint y tests
.\.venv\Scripts\python manage.py check
.\.venv\Scripts\ruff check config apps tests --exclude "*/migrations/*"
.\.venv\Scripts\pytest -v

# Migraciones y panel Admin local
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py createsuperuser
.\.venv\Scripts\python manage.py runserver

# Comandos de operación
.\.venv\Scripts\python manage.py generate_key
.\.venv\Scripts\python manage.py register_company --ruc 20131312955 --razon-social "MI EMPRESA S.A.C."
.\.venv\Scripts\python manage.py export_report --ruc 20131312955 --periodo 202611
```

## Estado de Fases

- [x] **Fase 1 (Base y BD):** Modelos Django 5, migraciones, cifrado Fernet, `GET_LOCK`, Django Admin y `register_company`.
- [x] **Fase 2 (SUNAT SIRE):** `auth.py`, `parsers.py`, `sire_client.py` (persistencia en `SireTicket`), `upsert_comprobantes` y tests con `respx`.
- [x] **Fase 3 (Ingesta y Vouchers IA):** `folder_watcher.py`, `VoucherExtractor` Protocol, `gemini_extractor.py`, `validators.py` y `services.py`.
- [x] **Fase 4 (Conciliación):** `scoring.py`, `allocations.py` (NC `07`, multimoneda, soft-cancel), `matcher.py` (`score >= 85` sin empate → `ReviewQueueItem`).
- [x] **Fase 5 (Exportación Excel):** `excel_report.py` (3 hojas formateadas), comando `export_report` y acción de descarga en `CompanyAdmin`.
- [x] **Fase 6 (Jobs, Alertas y Docker):** `apps/core/jobs/` (`runner.py`, `sire_job.py`, `voucher_job.py`, `reconcile_job.py`), `apps/core/alerts.py` (agrupadas por `error_fingerprint`), comandos `run_scheduler` (APScheduler + `GET_LOCK`) y `run_jobs`, `Dockerfile` multi-stage (Gunicorn + WhiteNoise) y `docker-compose.yml` (MySQL 8.4 UTC + `app-scheduler` + `web`).
- [x] **API RESTful + Frontend Vue 3:** `apps/api/` (DRF + `django-cors-headers`, adaptadores delgados bajo Clean Architecture en `/api/v1/`) y `frontend/` (Vue 3 + TypeScript + Vite + Tailwind CSS + `lucide-vue-next`, siguiendo `DESIGN.md`).
