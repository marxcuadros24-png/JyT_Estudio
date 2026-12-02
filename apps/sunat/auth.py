from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from tenacity.wait import wait_base

from apps.core.http_utils import DEFAULT_RETRY_WAIT, build_retrying, is_transient_http_error
from apps.core.models import SunatCompanyCredentials

logger = logging.getLogger(__name__)


class SunatAuthError(RuntimeError):
    """Credenciales rechazadas o respuesta inválida del servidor OAuth2 de SUNAT."""


@dataclass(frozen=True, slots=True)
class CachedToken:
    value: str
    expires_at: float


class SunatAuthClient:
    """Obtiene tokens OAuth2 SUNAT (grant_type=password) por empresa con caché en memoria."""

    def __init__(
        self,
        http: httpx.Client,
        auth_url: str,
        *,
        scope: str = "https://api-sire.sunat.gob.pe",
        refresh_margin_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        retry_attempts: int = 4,
        retry_wait: wait_base = DEFAULT_RETRY_WAIT,
    ) -> None:
        self._http = http
        self._auth_url = auth_url.rstrip("/")
        self._scope = scope
        self._margin = refresh_margin_seconds
        self._clock = clock
        self._retrying = build_retrying(is_transient_http_error, retry_attempts, retry_wait)
        self._lock = threading.Lock()
        self._cache: dict[int, CachedToken] = {}

    def get_token(self, company_id: int, credentials: SunatCompanyCredentials) -> str:
        with self._lock:
            cached = self._cache.get(company_id)
            if cached is None or self._clock() >= cached.expires_at - self._margin:
                cached = self._retrying.copy()(self._request_token, company_id, credentials)
                self._cache[company_id] = cached
            return cached.value

    def invalidate(self, company_id: int) -> None:
        with self._lock:
            self._cache.pop(company_id, None)

    def _request_token(
        self,
        company_id: int,
        credentials: SunatCompanyCredentials,
    ) -> CachedToken:
        token_url = f"{self._auth_url}/{credentials.client_id}/oauth2/token/"
        response = self._http.post(
            token_url,
            data={
                "grant_type": "password",
                "scope": self._scope,
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
                "username": credentials.oauth_username,
                "password": credentials.clave_sol,
            },
        )
        if response.status_code in (400, 401, 403):
            raise SunatAuthError(
                f"SUNAT rechazó autenticación para company_id={company_id} "
                f"(HTTP {response.status_code}): {_safe_error_description(response)}"
            )
        response.raise_for_status()
        try:
            payload = response.json()
            token_value = str(payload["access_token"])
            expires_in = float(payload.get("expires_in", 3600))
        except (ValueError, KeyError, TypeError) as exc:
            raise SunatAuthError(f"Respuesta OAuth2 SUNAT inválida para company_id={company_id}") from exc
        if not token_value:
            raise SunatAuthError(f"SUNAT devolvió access_token vacío para company_id={company_id}")
        logger.info("Token SUNAT obtenido para company_id=%s (expira en %.0f s)", company_id, expires_in)
        return CachedToken(value=token_value, expires_at=self._clock() + expires_in)


def _safe_error_description(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:200]
    if isinstance(payload, dict):
        return str(payload.get("error_description") or payload.get("error") or payload)[:200]
    return str(payload)[:200]
