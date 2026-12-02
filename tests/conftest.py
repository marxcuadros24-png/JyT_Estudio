from __future__ import annotations

import pytest
from django.conf import LazySettings

from apps.core.crypto import CredentialCipher

EMPRESA_RUC = "20131312955"
CLIENTE_RUC = "20100047218"


@pytest.fixture(autouse=True)
def _fernet_key(settings: LazySettings) -> str:
    key = CredentialCipher.generate_key()
    settings.ENCRYPTION_KEY = key
    return key
