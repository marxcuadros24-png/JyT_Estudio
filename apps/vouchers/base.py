from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from apps.vouchers.schemas import NormalizedVoucher


class VoucherExtractionError(Exception):
    def __init__(self, message: str, raw: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.raw = raw


@dataclass(frozen=True, slots=True)
class VoucherDocument:
    nombre: str
    contenido: bytes
    mime_type: str
    sha256: str


@dataclass(frozen=True, slots=True)
class ExtractionOutput:
    vouchers: tuple[NormalizedVoucher, ...]
    raw_batch: dict[str, Any]


@runtime_checkable
class VoucherExtractor(Protocol):
    def extract(
        self,
        document: VoucherDocument,
        *,
        company_ruc: str | None = None,
        company_name: str | None = None,
    ) -> ExtractionOutput: ...
