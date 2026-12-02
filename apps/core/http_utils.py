from __future__ import annotations

from collections.abc import Callable

import httpx
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential_jitter
from tenacity.wait import wait_base

DEFAULT_RETRY_WAIT: wait_base = wait_exponential_jitter(initial=1, max=30)


def is_transient_http_error(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status == 429 or status >= 500
    return False


def build_retrying(
    predicate: Callable[[BaseException], bool],
    attempts: int,
    wait: wait_base = DEFAULT_RETRY_WAIT,
) -> Retrying:
    return Retrying(
        retry=retry_if_exception(predicate),
        stop=stop_after_attempt(attempts),
        wait=wait,
        reraise=True,
    )
