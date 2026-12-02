from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


class CryptoError(RuntimeError):
    """Error de cifrado o descifrado de credenciales."""


class CredentialCipher:
    """Cifrado simétrico autenticado (Fernet) para credenciales SUNAT almacenadas en BD."""

    def __init__(self, key: str | bytes) -> None:
        raw_key = key.encode("utf-8") if isinstance(key, str) else key
        try:
            self._fernet = Fernet(raw_key)
        except (ValueError, TypeError) as exc:
            raise CryptoError(
                "ENCRYPTION_KEY inválida: debe ser una clave Fernet base64 url-safe de 32 bytes"
            ) from exc

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode("utf-8")

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            raise CryptoError("No se puede cifrar un valor vacío")
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext:
            raise CryptoError("No se puede descifrar un token vacío")
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise CryptoError("No se pudo descifrar la credencial: clave incorrecta o dato corrupto") from exc


def get_cipher() -> CredentialCipher:
    return CredentialCipher(settings.ENCRYPTION_KEY)
