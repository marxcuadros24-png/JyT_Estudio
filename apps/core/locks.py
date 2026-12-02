from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from django.db import connection

logger = logging.getLogger(__name__)


class AdvisoryLockError(RuntimeError):
    """Error al adquirir un lock distribuido en MySQL."""


@contextmanager
def mysql_advisory_lock(lock_name: str, *, timeout_seconds: int = 0) -> Iterator[bool]:
    """Adquiere un MySQL GET_LOCK sobre la conexión actual y lo libera al salir.

    En motores no-MySQL (p. ej. SQLite en pruebas) cede True sin ejecutar GET_LOCK.
    """
    if connection.vendor != "mysql":
        yield True
        return

    safe_name = lock_name[:64]
    with connection.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(%s, %s)", [safe_name, timeout_seconds])
        row = cursor.fetchone()
        if row is None or row[0] is None:
            raise AdvisoryLockError(f"MySQL GET_LOCK devolvió NULL para '{safe_name}'")
        got_lock = int(row[0]) == 1

    try:
        yield got_lock
    finally:
        if got_lock:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT RELEASE_LOCK(%s)", [safe_name])
            except Exception:
                logger.exception("No se pudo liberar MySQL lock '%s'", safe_name)
