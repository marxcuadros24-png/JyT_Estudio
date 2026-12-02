# JyT Estudio Contable — SunatAuto V1

[![CI](https://github.com/marxcuadros24-png/JyT_Estudio/actions/workflows/ci.yml/badge.svg)](https://github.com/marxcuadros24-png/JyT_Estudio/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2%20LTS-092E20?logo=django&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3-4FC08D?logo=vuedotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-Strict-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-v4-06B6D4?logo=tailwindcss&logoColor=white)

Plataforma full-stack multi-empresa de automatización contable para **JyT Estudio Contable (Perú)**. Conecta el **SUNAT SIRE (RCE y RVIE)**, extrae y valida vouchers bancarios con **Gemini Structured Outputs**, ejecuta conciliación financiera exacta con `Decimal` y ofrece una **Landing Page corporativa** + **Consola Web Vue 3** con exportación auditable a Excel.

---

## Arquitectura del sistema

```mermaid
flowchart LR
    U["Usuario / Contador"] --> FE["Frontend Vue 3 + Tailwind v4\n/ (Landing) · /login · /app/*"]
    FE -- "HTTPS + CSRF + TanStack Query\n(OpenAPI Typed Client)" --> API["Django 5.2 + DRF API\n/api/v1/ · RBAC por Empresa"]
    API --> CORE["apps.core\nCompany · RBAC · Fernet · JobRun"]
    API --> SIRE["apps.sunat\nOAuth2 · SireTicket · RCE/RVIE"]
    API --> VCH["apps.vouchers\nSHA-256 · Validación · Gemini"]
    API --> REC["apps.reconciliation\nDecimal Matching · ReviewQueue · Excel"]
    CORE & SIRE & VCH & REC --> DB[("MySQL 8 (UTC) / SQLite Dev")]
    SIRE --> SUNAT["API SUNAT SIRE"]
    VCH --> GEMINI["Google Gemini API"]
```

---

## Funcionalidades principales

### Backend (`Django 5.2 + DRF + MySQL 8`)
- **Multi-empresa y RBAC estricto:** aislamiento por `CompanyMembership` (`ADMIN`, `CONTADOR`, `LECTURA`). Credenciales SUNAT (`client_id`, `client_secret`, `usuario_sol`, `clave_sol`) cifradas en reposo con **Fernet** (`ENCRYPTION_KEY`) y de solo escritura en la API (nunca se exponen en respuestas).
- **SUNAT SIRE (RCE y RVIE):** autenticación OAuth2 por empresa con refresh automático en `401`, máquina de estados persistida (`SireTicket`), descarga de ZIP y parseo tolerante de TXT/CSV con soporte para Notas de Crédito/Débito (`doc_modificado_*`) y comprobantes anulados.
- **Ingesta y validación de vouchers:** deduplicado por **SHA-256** antes de invocar IA, inspección de *magic bytes*, tamaño y límite de páginas PDF, soporte 1 PDF → N vouchers (pagos masivos) con **Gemini Structured Outputs** y validación determinística (RUC módulo 11, DNI, regex por banco y enmascaramiento de cuentas Ley 29733).
- **Motor de conciliación exacto (`Decimal`):** scoring `0–100`, descuento automático de Notas de Crédito (`07`), detracciones y retenciones, pagos parciales/FIFO, soporte multimoneda (`ExchangeRate`), transacciones `select_for_update()`, bloqueo optimista (`version` + HTTP `409`) en `ReviewQueueItem` y *soft-cancel* auditable por usuario.
- **Reportes Excel seguros:** exportación `.xlsx` de 3 hojas (`Conciliados`, `Pendientes`, `Revisión Manual`) generada en servidor con sanitización contra inyección de fórmulas (`=`, `+`, `-`, `@`).
- **Jobs asíncronos y alertas:** ejecución vía **APScheduler** + `MySQL GET_LOCK`, endpoints HTTP `202` con `job_run_id`, seguimiento en `JobRun` y alertas agrupadas por `error_fingerprint` (Telegram / SMTP).

### Frontend (`Vue 3 + TypeScript + Tailwind CSS v4 + TanStack Query`)
- **Landing Page pública (`/`):** presentación corporativa de JyT Estudio Contable, vista previa del motor SIRE, flujo interactivo de trabajo, formulario de diagnóstico con validación por campo y footer completo (Libro de Reclamaciones, medios de pago peruanos, redes y derechos reservados).
- **Consola contable (`/app/*`):**
  - `/app` — Resumen operativo, KPIs en servidor, disparo asíncrono de *Sync SIRE* y *Conciliación*, historial de jobs.
  - `/app/comprobantes` — Tabla paginada con filtros en servidor y drawer de detalle (detracciones, retenciones, percepciones y saldo real).
  - `/app/vouchers` — Subida guiada con confirmación de empresa destino, aviso de envío a IA externa y estado de procesamiento.
  - `/app/revision` — Cola de revisión manual con vista *master-detail* responsiva, edición de monto validada en servidor y manejo de conflictos `409`.
  - `/app/conciliaciones` — Historial auditable con anulación lógica (*soft-cancel*) y *bottom sheet* móvil.
  - `/app/alertas` y `/app/empresas` — Alertas operativas por cliente y estado de credenciales SOL.
- **Contratos tipados:** tipos TypeScript generados desde `openapi.yaml` con `openapi-typescript`; todos los montos monetarios se manejan como `string` sin aritmética flotante en cliente.

---

## Estructura del repositorio

```text
.
├── .github/
│   ├── pull_request_template.md   # Checklist obligatorio para PRs
│   └── workflows/ci.yml           # GitHub Actions (Backend + Frontend)
├── config/                        # Settings Django, URLs, WSGI, PyMySQL shim
├── apps/
│   ├── core/                      # Company, RBAC, Fernet, locks, jobs, alertas
│   ├── sunat/                     # Cliente SIRE OAuth2, tickets, parsers RCE/RVIE
│   ├── vouchers/                  # Validación, SHA-256, Gemini extractor, watcher
│   ├── reconciliation/            # Motor Decimal, ReviewQueue, Excel report
│   └── api/                       # Endpoints DRF /api/v1/, permisos, serializers
├── tests/                         # Suite Pytest + fixtures SIRE
├── frontend/                      # Aplicación Vue 3 + Vite + Tailwind v4
│   ├── public/                    # Logo JyT, favicon y fotografías editoriales
│   ├── src/                       # Vistas, componentes, store, TanStack Query, tipos OpenAPI
│   └── e2e/                       # Flujo crítico Playwright
├── openapi.yaml                   # Esquema OpenAPI 3 generado por drf-spectacular
├── Dockerfile                     # Build multi-stage no-root (Gunicorn + Whitenoise)
├── docker-compose.yml             # MySQL 8.4 (UTC) + scheduler + web
├── docker-compose.dev.yml         # Overrides para desarrollo
├── AGENTS.md                      # Reglas e invariantes de ingeniería
├── DESIGN.md                      # Sistema de diseño y tokens
└── CONTRIBUTING.md                # Git Flow, Conventional Commits y SemVer
```

---

## Puesta en marcha local

### 1. Backend (Django 5)

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"

copy .env.example .env
.\.venv\Scripts\python manage.py generate_key
# Pegar la clave generada en ENCRYPTION_KEY dentro de .env

.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py createsuperuser
.\.venv\Scripts\python manage.py runserver
```

- Django Admin: `http://127.0.0.1:8000/admin/`
- Swagger UI (OpenAPI 3): `http://127.0.0.1:8000/api/v1/docs/`
- Esquema OpenAPI: `http://127.0.0.1:8000/api/v1/schema/`

### 2. Frontend (Vue 3 + Vite)

```powershell
cd frontend
npm install --legacy-peer-deps
npm run dev
```

- Landing Page: `http://localhost:5173/`
- Login: `http://localhost:5173/login`
- Dashboard contable: `http://localhost:5173/app`

---

## Puesta en marcha con Docker

```bash
cp .env.example .env
# 1) Generar ENCRYPTION_KEY y colocarla en .env:
docker compose run --rm app-scheduler generate_key

# 2) Levantar MySQL 8.4 + scheduler + web (puerto 8000):
docker compose up -d --build

# 3) Migraciones y superusuario:
docker compose run --rm web migrate
docker compose run --rm web createsuperuser

# 4) Registrar una empresa con credenciales SUNAT cifradas:
docker compose run --rm web register_company --ruc 20131312955 --razon-social "MI EMPRESA S.A.C."
```

---

## Comandos útiles, calidad y pruebas

```powershell
# Backend — lint, chequeo y tests (23 pruebas)
.\.venv\Scripts\ruff check config apps tests --exclude "*/migrations/*"
.\.venv\Scripts\python manage.py check
.\.venv\Scripts\pytest -v

# Regenerar esquema OpenAPI y tipos TypeScript del frontend
.\.venv\Scripts\python manage.py spectacular --file openapi.yaml
cd frontend
npm run gen:types

# Frontend — tests unitarios (Vitest + MSW) y build de producción
npm run test
npm run build

# Frontend — prueba E2E (requiere Chromium: npx playwright install chromium)
npm run test:e2e
```

---

## Contribución y flujo Git

Este repositorio utiliza **Git Flow** (`main`, `develop`, `feat/*`, `fix/*`, `chore/*`), **Conventional Commits** y CI automático en GitHub Actions. Consulta [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir un Pull Request.
