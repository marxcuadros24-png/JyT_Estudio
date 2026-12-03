from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_INSECURE_DEFAULT_SECRET_KEY = "dev-only-insecure-secret-key-change-me"
DEBUG = os.getenv("DJANGO_DEBUG", "False").lower() in ("1", "true", "yes")
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", _INSECURE_DEFAULT_SECRET_KEY)
if not DEBUG and (
    not SECRET_KEY
    or SECRET_KEY == _INSECURE_DEFAULT_SECRET_KEY
    or "cambiar" in SECRET_KEY.lower()
):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY debe configurarse con una clave segura cuando DJANGO_DEBUG=False."
    )
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.sunat",
    "apps.vouchers",
    "apps.reconciliation",
    "apps.api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DB_ENGINE = os.getenv("DB_ENGINE", "sqlite").lower()
if DB_ENGINE == "mysql":
    DATABASES: dict[str, dict[str, Any]] = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.getenv("MYSQL_DATABASE", "sunat_auto"),
            "USER": os.getenv("MYSQL_USER", "sunat_app"),
            "PASSWORD": os.getenv("MYSQL_PASSWORD", ""),
            "HOST": os.getenv("MYSQL_HOST", "localhost"),
            "PORT": os.getenv("MYSQL_PORT", "3306"),
            "CONN_MAX_AGE": int(os.getenv("MYSQL_POOL_RECYCLE", "600")),
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES', time_zone='+00:00'",
            },
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(BASE_DIR / os.getenv("SQLITE_PATH", "db.sqlite3")),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-pe"
TIME_ZONE = "UTC"
DISPLAY_TIMEZONE = os.getenv("TIMEZONE", "America/Lima")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- API REST & CORS ---
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = list(CORS_ALLOWED_ORIGINS)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.getenv("API_THROTTLE_ANON", "60/min"),
        "user": os.getenv("API_THROTTLE_USER", "300/min"),
        "login": os.getenv("API_THROTTLE_LOGIN", "10/min"),
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "COERCE_DECIMAL_TO_STRING": True,
}

# --- Seguridad HTTP/Cookies en producción (detrás de Cloudflare / reverse proxy TLS) ---
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
if not DEBUG:
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "True").lower() in ("1", "true", "yes")
    CSRF_COOKIE_SECURE = os.getenv("CSRF_COOKIE_SECURE", "True").lower() in ("1", "true", "yes")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False

SPECTACULAR_SETTINGS = {
    "TITLE": "SunatAuto V1 API",
    "DESCRIPTION": (
        "API RESTful multi-empresa para automatización contable Perú "
        "(SUNAT SIRE + IA vouchers + conciliación)."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# --- Configuración de negocio SunatAuto ---
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "")

SUNAT_AUTH_URL = os.getenv("SUNAT_AUTH_URL", "https://api-seguridad.sunat.gob.pe/v1/clientessol")
SUNAT_SIRE_BASE_URL = os.getenv(
    "SUNAT_SIRE_BASE_URL", "https://api-sire.sunat.gob.pe/v1/contribuyente/migeigv/libros"
)
SUNAT_SCOPE = os.getenv("SUNAT_SCOPE", "https://api-sire.sunat.gob.pe")
SUNAT_TIMEOUT_SECONDS = int(os.getenv("SUNAT_TIMEOUT_SECONDS", "30"))
SIRE_TICKET_POLL_SECONDS = int(os.getenv("SIRE_TICKET_POLL_SECONDS", "10"))
SIRE_TICKET_MAX_WAIT_SECONDS = int(os.getenv("SIRE_TICKET_MAX_WAIT_SECONDS", "600"))
SIRE_PERIODOS_ATRAS = int(os.getenv("SIRE_PERIODOS_ATRAS", "1"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

VOUCHERS_INBOX_DIR = Path(os.getenv("VOUCHERS_INBOX_DIR", str(BASE_DIR / "data/vouchers/inbox")))
VOUCHERS_ARCHIVE_DIR = Path(os.getenv("VOUCHERS_ARCHIVE_DIR", str(BASE_DIR / "data/vouchers/archive")))
REPORTS_OUTPUT_DIR = Path(os.getenv("REPORTS_OUTPUT_DIR", str(BASE_DIR / "data/reports")))
VOUCHER_MAX_FILE_MB = int(os.getenv("VOUCHER_MAX_FILE_MB", "15"))

MATCH_AUTO_SCORE_THRESHOLD = Decimal(os.getenv("MATCH_AUTO_SCORE_THRESHOLD", "85.00"))
MATCH_AMOUNT_TOLERANCE = Decimal(os.getenv("MATCH_AMOUNT_TOLERANCE", "0.05"))
MATCH_DAYS_BEFORE = int(os.getenv("MATCH_DAYS_BEFORE", "5"))
MATCH_DAYS_AFTER = int(os.getenv("MATCH_DAYS_AFTER", "60"))

ALERT_CHANNELS: list[str] = json.loads(os.getenv("ALERT_CHANNELS", "[]"))
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls")
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "")
SMTP_TO: list[str] = json.loads(os.getenv("SMTP_TO", "[]"))

SIRE_SYNC_CRON = os.getenv("SIRE_SYNC_CRON", "0 6 * * *")
VOUCHER_INGEST_MINUTES = int(os.getenv("VOUCHER_INGEST_MINUTES", "15"))
RECONCILE_MINUTES = int(os.getenv("RECONCILE_MINUTES", "30"))
LOCK_TIMEOUT_SECONDS = int(os.getenv("LOCK_TIMEOUT_SECONDS", "5"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s [%(name)s] %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
    },
    "root": {
        "handlers": ["console"],
        "level": os.getenv("LOG_LEVEL", "INFO"),
    },
    "loggers": {
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
        "apscheduler": {"level": "WARNING"},
    },
}
