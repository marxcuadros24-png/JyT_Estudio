# Guía de Contribución y Convenciones Git

Este repositorio sigue **Git Flow**, **Conventional Commits** y **Semantic Versioning (SemVer)**.

## Estrategia de ramas

```text
main ──────────────────────────────────── producción (siempre desplegable)
  └─ develop ─────────────────────────── integración continua
       ├─ feat/<descripcion> ─────────── nuevas funcionalidades
       ├─ fix/<descripcion> ──────────── correcciones de bugs
       ├─ chore/<descripcion> ────────── mantenimiento, tooling, CI
       └─ release/<x.y.z> ────────────── preparación de versión
            └─ hotfix/<descripcion> ──── parche urgente → main + develop
```

- Crea siempre tus ramas de trabajo desde `develop` (excepto `hotfix/*`, que parte de `main`).
- Integra cambios hacia `develop` y `main` mediante Pull Request con el checklist completo.

## Formato de commits (Conventional Commits)

```text
<type>(<scope>): <descripción corta en imperativo, minúsculas, sin punto final>
```

| Tipo | Uso |
| :--- | :--- |
| `feat` | Nueva funcionalidad |
| `fix` | Corrección de bug |
| `refactor` | Refactorización sin cambiar comportamiento |
| `perf` | Mejora de rendimiento |
| `test` | Pruebas unitarias, integración o E2E |
| `docs` | Solo documentación |
| `style` | Formato sin cambio de lógica |
| `chore` | Configuración, dependencias, mantenimiento |
| `ci` | Workflows de CI/CD |

Reglas:
- Máximo 72 caracteres en el asunto.
- Commits atómicos: un cambio lógico por commit.
- Nunca commitear `.env`, bases de datos locales (`db.sqlite3`), `node_modules/` ni artefactos de build (`dist/`).

## Verificación local antes de abrir un PR

```bash
# Backend
ruff check config apps tests --exclude "*/migrations/*"
python manage.py check
pytest -v

# Frontend
cd frontend
npm run test
npm run build
```

## Versionado (SemVer)

Etiquetas en `main` con formato `vMAJOR.MINOR.PATCH` (ejemplo: `v1.0.0`).
