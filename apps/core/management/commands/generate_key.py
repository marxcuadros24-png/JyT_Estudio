from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand

from apps.core.crypto import CredentialCipher


class Command(BaseCommand):
    help = "Genera una clave Fernet válida para ENCRYPTION_KEY en .env."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(CredentialCipher.generate_key())
