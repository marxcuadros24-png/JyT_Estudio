"""Alertas agrupadas por error_fingerprint (Telegram y SMTP) para evitar spam."""

from __future__ import annotations

import hashlib
import logging
import re
import smtplib
import ssl
from collections import defaultdict
from collections.abc import Sequence
from datetime import timedelta
from email.message import EmailMessage
from typing import Literal, Protocol

import httpx
from django.conf import settings
from django.utils import timezone

from apps.core.models import EstadoJobRun, JobRun

logger = logging.getLogger(__name__)


class AlertDeliveryError(RuntimeError):
    """Fallo al entregar una alerta. Nunca incluye tokens ni contraseñas."""


class AlertChannel(Protocol):
    name: str

    def send(self, subject: str, body: str) -> None: ...


class TelegramChannel:
    name = "telegram"
    _MAX_LENGTH = 4000

    def __init__(
        self,
        http: httpx.Client,
        bot_token: str,
        chat_id: str,
        api_base: str = "https://api.telegram.org",
    ) -> None:
        self._http = http
        self._url = f"{api_base.rstrip('/')}/bot{bot_token}/sendMessage"
        self._chat_id = chat_id

    def send(self, subject: str, body: str) -> None:
        text = f"{subject}\n\n{body}"[: self._MAX_LENGTH]
        try:
            response = self._http.post(
                self._url,
                json={"chat_id": self._chat_id, "text": text, "disable_web_page_preview": True},
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AlertDeliveryError(f"Telegram respondió HTTP {exc.response.status_code}") from None
        except httpx.HTTPError as exc:
            raise AlertDeliveryError(f"Telegram no disponible: {type(exc).__name__}") from None


class SmtpChannel:
    name = "smtp"

    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        recipients: Sequence[str],
        *,
        security: Literal["starttls", "ssl", "none"] = "starttls",
        username: str | None = None,
        password: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._recipients = tuple(recipients)
        self._security = security
        self._username = username
        self._password = password
        self._timeout = timeout

    def send(self, subject: str, body: str) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self._sender
        message["To"] = ", ".join(self._recipients)
        message.set_content(body)
        context = ssl.create_default_context()
        try:
            smtp: smtplib.SMTP
            if self._security == "ssl":
                smtp = smtplib.SMTP_SSL(self._host, self._port, timeout=self._timeout, context=context)
            else:
                smtp = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
            with smtp:
                if self._security == "starttls":
                    smtp.starttls(context=context)
                if self._username and self._password:
                    smtp.login(self._username, self._password)
                smtp.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            raise AlertDeliveryError(f"SMTP falló: {type(exc).__name__}") from exc


class AlertDispatcher:
    def __init__(self, channels: Sequence[AlertChannel]) -> None:
        self._channels = tuple(channels)

    @property
    def enabled(self) -> bool:
        return bool(self._channels)

    def notify(self, subject: str, body: str) -> bool:
        if not self._channels:
            logger.warning("Alerta no enviada (sin canales configurados): %s", subject)
            return False
        delivered = False
        for channel in self._channels:
            try:
                channel.send(subject, body)
                delivered = True
            except AlertDeliveryError as exc:
                logger.error("Canal de alertas %s falló: %s", channel.name, exc)
        return delivered


def build_dispatcher_from_settings(http: httpx.Client) -> AlertDispatcher:
    channels: list[AlertChannel] = []
    configured = set(getattr(settings, "ALERT_CHANNELS", []))
    if "telegram" in configured and settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
        channels.append(TelegramChannel(http, settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_CHAT_ID))
    if "smtp" in configured and settings.SMTP_HOST and settings.SMTP_FROM and settings.SMTP_TO:
        channels.append(
            SmtpChannel(
                settings.SMTP_HOST,
                settings.SMTP_PORT,
                settings.SMTP_FROM,
                settings.SMTP_TO,
                security=settings.SMTP_SECURITY,
                username=settings.SMTP_USER or None,
                password=settings.SMTP_PASSWORD or None,
            )
        )
    return AlertDispatcher(channels)


def compute_error_fingerprint(job_name: str, error_text: str) -> str:
    """Genera un hash estable normalizando números variables (IDs, timestamps) para agrupar errores."""
    first_line = (error_text or "").strip().splitlines()[0] if error_text else "unknown"
    normalized = re.sub(r"\d+", "#", first_line.lower())
    return hashlib.sha256(f"{job_name}:{normalized}".encode()).hexdigest()


def dispatch_grouped_error_alerts(
    dispatcher: AlertDispatcher,
    *,
    lookback_hours: int = 24,
) -> int:
    """Agrupa JobRun con estado=ERROR y alerta_enviada=False por fingerprint y envía 1 alerta por grupo."""
    if not dispatcher.enabled:
        return 0

    since = timezone.now() - timedelta(hours=lookback_hours)
    pending = list(
        JobRun.objects.filter(
            estado=EstadoJobRun.ERROR,
            alerta_enviada=False,
            iniciado_en__gte=since,
        )
        .select_related("company")
        .order_by("iniciado_en")
    )
    if not pending:
        return 0

    groups: dict[tuple[str, str], list[JobRun]] = defaultdict(list)
    for run in pending:
        fp = run.error_fingerprint or compute_error_fingerprint(run.job_name, run.detalle or "")
        groups[(run.job_name, fp)].append(run)

    sent_groups = 0
    for (job_name, _fp), runs in groups.items():
        latest = runs[-1]
        companies = sorted({r.company.ruc for r in runs if r.company is not None})
        subject = f"[SunatAuto] ERROR en {job_name} ({len(runs)} ocurrencia(s))"
        body = (
            f"Job: {job_name}\n"
            f"Ocurrencias agrupadas: {len(runs)}\n"
            f"Empresas afectadas: {', '.join(companies) if companies else 'Global'}\n"
            f"Última ejecución (UTC): {latest.iniciado_en:%Y-%m-%d %H:%M:%S}\n"
            f"Detalle:\n{(latest.detalle or 'Sin detalle')[:1500]}"
        )
        if dispatcher.notify(subject, body):
            JobRun.objects.filter(pk__in=[r.pk for r in runs]).update(alerta_enviada=True)
            sent_groups += 1

    return sent_groups
