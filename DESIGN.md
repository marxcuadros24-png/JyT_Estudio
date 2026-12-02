# DESIGN.md — SunatAuto V1

## 1. Contexto y Benchmark de Dominio (Fase 0)
- **Dominio / Tipo de sistema:** Consola operativa de automatización contable y conciliación bancaria multi-empresa (Perú — SUNAT SIRE RCE/RVIE + vouchers de pago + cola de revisión manual + exportación Excel).
- **Plataforma objetivo:** Web SPA (Vue 3 + TypeScript + Vite) consumiendo API RESTful en Django 5, responsiva para escritorio y consultas en móvil/tablet.
- **Usuario y contexto de uso:** Contadores y asistentes contables en jornadas largas de escritorio (alta densidad de cifras PEN/USD, cruce de facturas/NC contra vouchers, resolución de empates) más aprobaciones rápidas y descarga de reportes desde móvil.
- **Referentes analizados:**
  1. **Mercury (Accounting & Banking Workspace):** Superficies neutras limpias, bordes `1px` sin sombras pesadas, selector de empresa fijo en el sidebar, montos alineados a la derecha con `tabular-nums` y badges semánticos de alto contraste.
  2. **Stripe Dashboard (Payouts & Reconciliation):** Barra de filtros horizontales (periodo, registro, estado, búsqueda), tabla financiera densa con drawer lateral de detalle sin perder el contexto y exportación directa.
  3. **Xero (Bank Reconciliation Split-View):** Vista dividida izquierda/derecha para la **Cola de Revisión Manual**: voucher a la izquierda, comprobantes candidatos puntuados (score 0–100) a la derecha y acción directa "Conciliar" o "Descartar".
- **Antipatrones del nicho a evitar:** Gradientes morado/azul cliché, tarjetas anidadas con sombras pesadas, cifras sin `tabular-nums`, modales que ocultan el comprobante al conciliar, y datos dummy.

## 2. Dirección Visual y Densidad
- **Personalidad:** Utilitaria financiera, sobria y precisa (estética de estudio contable moderno).
- **Modo de color:** Light por defecto (óptimo para tablas financieras extensas), con tokens preparados para Dark.
- **Densidad:** Compacta en tablas financieras y KPIs; balanceada en la vista dividida de Revisión Manual y formularios de carga.
- **Superficies:** Contraste sutil entre canvas (`#F7F8FA`) y tarjetas/paneles (`#FFFFFF`) separados por bordes `1px` (`#E2E8F0`). Cero sombras pesadas.

## 3. Tokens de Color (Semánticos)
| Token | Valor (Light) | Valor (Dark) | Uso |
| :--- | :--- | :--- | :--- |
| `--bg-canvas` | `#F7F8FA` | `#0F1419` | Fondo principal de la aplicación |
| `--bg-surface` | `#FFFFFF` | `#161D24` | Tarjetas KPI, tablas, paneles laterales |
| `--bg-elevated` | `#FFFFFF` | `#1E2730` | Drawers, diálogos, barra superior fija |
| `--border-subtle` | `#E2E8F0` | `#27323F` | Divisores de tabla y contornos `1px` |
| `--text-primary` | `#0F172A` | `#F1F5F9` | Títulos, cifras principales, razones sociales |
| `--text-secondary` | `#475569` | `#94A3B8` | Etiquetas, periodos, metadatos, subtítulos |
| `--accent-primary` | `#0F4C81` | `#38BDF8` | CTA principal, navegación activa, foco |
| `--status-success` | `#15803D` | `#4ADE80` | Conciliado, validación OK, job OK |
| `--status-warning` | `#B45309` | `#FBBF24` | Pago parcial, revisión manual, advertencia |
| `--status-danger` | `#B91C1C` | `#F87171` | Error, comprobante anulado, acción de anulación |

## 4. Tipografía
- **Display / Títulos:** `Inter` — Pesos: `600, 700` (`font-display: swap`).
- **Cuerpo / UI:** `Inter` — Pesos: `400, 500, 600`.
- **Datos / Código / Dinero:** `JetBrains Mono` (RUC, serie-número, nro. operación) + `font-variant-numeric: tabular-nums` obligatorio en toda cifra monetaria, score, fecha y tabla.

## 5. Geometría e Iconografía
- **Escala de espaciado base:** `4px` (`4, 8, 12, 16, 24, 32, 48`).
- **Radios:** Botones/Inputs `6px` · Tarjetas/Tablas `8px` · Drawers/Diálogos `12px`.
- **Iconografía:** `lucide-vue-next` · `stroke-width: 1.75px` · **Cero emojis en UI.**

## 6. Navegación, Estados y Movimiento
- **Navegación:** Desktop `Sidebar fijo (240px) con selector de empresa activo arriba` + `Top bar` con selector de periodo y botón de descarga `.xlsx` · Móvil `Bottom Tab Bar` (`48px` touch targets, `100dvh`, `safe-area-inset`).
- **Vistas principales:**
  1. **Resumen (Dashboard):** 4 KPIs (`Conciliado`, `Saldo Pendiente`, `En Revisión`, `Último Sync SIRE`), acciones rápidas y últimas ejecuciones de jobs.
  2. **Comprobantes SIRE:** tabla filtrable (RCE/RVIE, periodo, estado, búsqueda) con saldo real descontando NC `07` y drawer de detalle.
  3. **Vouchers:** listado con dirección (`EGRESO`/`INGRESO`), estado y zona de subida (JPG/PNG/PDF → IA + validación).
  4. **Revisión Manual (Split-View):** voucher a la izquierda + candidatos puntuados a la derecha con acción "Conciliar manualmente" o "Marcar resuelto".
  5. **Conciliaciones:** historial con botón de anulación (`soft-cancel`) y auditoría.
  6. **Empresas:** listado y alta/actualización segura de credenciales SUNAT.
- **Estados obligatorios:** Skeletons con geometría real de tabla/KPI, *empty states* accionables, banners de error con botón "Reintentar", y tablas transformadas en tarjetas priorizadas en móvil (`< 768px`).
- **Movimiento:** Transiciones `150ms–200ms ease-out` únicamente en `transform` y `opacity`, respetando `prefers-reduced-motion`.
