from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from apps.vouchers.models import DireccionVoucher, EntidadFinanciera

MonedaLiteral = Literal["PEN", "USD"]


class VoucherExtractionItem(BaseModel):
    entidad: EntidadFinanciera = Field(description="Entidad bancaria o billetera emisora de la constancia")
    direccion: DireccionVoucher | None = Field(
        default=None,
        description="EGRESO si la empresa paga; INGRESO si cobra; null si no es claro",
    )
    monto: str = Field(
        description="Importe exacto de la operación como texto decimal sin símbolo (ej. '1250.50')"
    )
    moneda: MonedaLiteral = Field(description="PEN para S/ o soles; USD para US$, $ o dólares")
    fecha_pago: str = Field(description="Fecha de la operación en formato YYYY-MM-DD")
    hora_pago: str | None = Field(default=None, description="Hora de la operación en formato HH:MM (24h)")
    numero_operacion: str | None = Field(
        default=None,
        description="Número o código de operación, transacción o constancia tal como aparece",
    )
    titular_origen: str | None = Field(default=None, description="Nombre o razón social de quien envía")
    documento_origen: str | None = Field(default=None, description="RUC (11) o DNI (8) de quien envía")
    titular_destino: str | None = Field(default=None, description="Nombre o razón social del beneficiario")
    documento_destino: str | None = Field(default=None, description="RUC (11) o DNI (8) del beneficiario")
    cuenta_destino: str | None = Field(default=None, description="Número de cuenta, CCI o celular destino")
    observaciones: str | None = Field(default=None, description="Notas sobre legibilidad o ambigüedad")


class VoucherExtractionBatch(BaseModel):
    es_documento_valido: bool = Field(
        description="true solo si el archivo contiene al menos una constancia de pago o transferencia"
    )
    motivo_invalido: str | None = Field(default=None, description="Razón breve si es_documento_valido=false")
    vouchers: list[VoucherExtractionItem] = Field(default_factory=list)


class NormalizedVoucher(BaseModel):
    model_config = ConfigDict(frozen=True)

    entidad: EntidadFinanciera
    direccion: DireccionVoucher | None = None
    monto: Decimal
    moneda: MonedaLiteral
    fecha_pago: date
    hora_pago: time | None = None
    numero_operacion: str | None = None
    titular_origen: str | None = None
    documento_origen: str | None = None
    titular_destino: str | None = None
    documento_destino: str | None = None
    cuenta_destino_masked: str | None = None
    raw_item: dict[str, Any] = Field(default_factory=dict)

    @property
    def titular_origen_destino(self) -> str | None:
        if self.direccion == DireccionVoucher.EGRESO:
            return self.titular_destino or self.titular_origen
        if self.direccion == DireccionVoucher.INGRESO:
            return self.titular_origen or self.titular_destino
        return self.titular_destino or self.titular_origen


@dataclass(frozen=True, slots=True)
class ValidationResult:
    ok: bool
    errors: tuple[str, ...] = field(default_factory=tuple)

    @property
    def summary(self) -> str:
        return "; ".join(self.errors)
