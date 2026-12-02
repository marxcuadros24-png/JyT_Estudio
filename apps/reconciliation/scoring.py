"""Motor puro de puntaje (scoring) para conciliación voucher -> comprobante.

Puntaje (Decimal 0.00 a 100.00):
  - Monto (0 - 45): exacto 45, neto de detracción 40, parcial 15, excede 0.
  - Identidad contraparte (0 - 35): RUC/DNI exacto 35, nombre >= 0.90 -> 30, >= 0.75 -> 18.
  - Cercanía de fecha (5 - 15): dentro de ventana [emisión - days_before, emisión + days_after].
  - Referencia explícita (+5 bonus, tope 100): serie-número del comprobante en glosa/observaciones.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher
from enum import StrEnum

_CENT = Decimal("0.01")
_UNIDAD = Decimal("1")
_MAX_SCORE = Decimal("100.00")
DETRACCION_MONTO_MINIMO = Decimal("700.00")

_LEGAL_TOKENS = frozenset(
    {
        "sac",
        "saa",
        "sa",
        "srl",
        "eirl",
        "sociedad",
        "anonima",
        "cerrada",
        "abierta",
        "empresa",
        "individual",
        "responsabilidad",
        "limitada",
        "comercial",
        "de",
        "del",
        "la",
        "los",
        "y",
    }
)


class AmountMatch(StrEnum):
    EXACT = "EXACT"
    NET_DETRACCION = "NET_DETRACCION"
    PARTIAL = "PARTIAL"
    EXCEEDS = "EXCEEDS"


_AMOUNT_POINTS: dict[AmountMatch, Decimal] = {
    AmountMatch.EXACT: Decimal("45.00"),
    AmountMatch.NET_DETRACCION: Decimal("40.00"),
    AmountMatch.PARTIAL: Decimal("15.00"),
    AmountMatch.EXCEEDS: Decimal("0.00"),
}

_AMOUNT_REASONS: dict[AmountMatch, str] = {
    AmountMatch.EXACT: "Monto coincide con el saldo",
    AmountMatch.NET_DETRACCION: "Monto coincide con el neto de detracción",
    AmountMatch.PARTIAL: "Pago parcial menor al saldo",
    AmountMatch.EXCEEDS: "Monto excede el saldo pendiente",
}


@dataclass(frozen=True, slots=True)
class ScoringConfig:
    auto_threshold: Decimal = Decimal("85.00")
    amount_tolerance: Decimal = Decimal("0.05")
    days_before: int = 5
    days_after: int = 60
    min_tie_margin: Decimal = Decimal("5.00")
    detraccion_rates: tuple[Decimal, ...] = (Decimal("0.04"), Decimal("0.10"), Decimal("0.12"))


@dataclass(frozen=True, slots=True)
class VoucherSummary:
    id: int
    fecha_pago: date
    moneda: str
    saldo_disponible: Decimal
    titular_contraparte: str | None = None
    documento_contraparte: str | None = None
    referencia_texto: str | None = None


@dataclass(frozen=True, slots=True)
class ComprobanteSummary:
    id: int
    serie: str
    numero: str
    fecha_emision: date
    fecha_vencimiento: date | None
    ruc_contraparte: str
    razon_social_contraparte: str | None
    moneda: str
    importe_total: Decimal
    saldo_pendiente: Decimal
    tiene_pagos_previos: bool = False
    monto_detraccion: Decimal = Decimal("0.00")

    @property
    def referencia(self) -> str:
        return f"{self.serie}-{self.numero}"


@dataclass(frozen=True, slots=True)
class ScoredCandidate:
    comprobante: ComprobanteSummary
    score: Decimal
    amount_match: AmountMatch
    identity_strong: bool
    razones: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        c = self.comprobante
        return {
            "comprobante_id": c.id,
            "referencia": c.referencia,
            "ruc_contraparte": c.ruc_contraparte,
            "razon_social": c.razon_social_contraparte,
            "fecha_emision": c.fecha_emision.isoformat(),
            "saldo_pendiente": str(c.saldo_pendiente),
            "score": str(self.score),
            "amount_match": self.amount_match.value,
            "razones": list(self.razones),
        }


def normalize_name(value: str | None) -> str:
    if not value:
        return ""
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii").lower()
    tokens = [t for t in re.split(r"[^a-z0-9]+", ascii_text) if len(t) > 1 and t not in _LEGAL_TOKENS]
    return " ".join(tokens)


def name_similarity(a: str | None, b: str | None) -> Decimal:
    """Similitud 0.00 a 1.00 tolerante a orden de nombres/apellidos e iniciales."""
    tokens_a, tokens_b = normalize_name(a).split(), normalize_name(b).split()
    if not tokens_a or not tokens_b:
        return Decimal("0.00")
    ratio = SequenceMatcher(None, " ".join(sorted(tokens_a)), " ".join(sorted(tokens_b))).ratio()
    shared = set(tokens_a) & set(tokens_b)
    containment = len(shared) / min(len(set(tokens_a)), len(set(tokens_b))) if len(shared) >= 2 else 0.0
    best = max(ratio, containment)
    return Decimal(str(best)).quantize(_CENT, rounding=ROUND_HALF_UP)


def score_candidate(
    voucher: VoucherSummary,
    comprobante: ComprobanteSummary,
    config: ScoringConfig,
    *,
    monto_en_moneda_comprobante: Decimal | None = None,
) -> ScoredCandidate | None:
    """Evalúa un par (voucher, comprobante). Devuelve None si está fuera de ventana o sin saldo."""
    if comprobante.saldo_pendiente <= Decimal("0.00"):
        return None

    date_points = _date_points(voucher.fecha_pago, comprobante, config)
    if date_points is None:
        return None

    monto_comparar = (
        monto_en_moneda_comprobante if monto_en_moneda_comprobante is not None else voucher.saldo_disponible
    )
    amount_match = _classify_amount(monto_comparar, comprobante, config)
    identity_points, identity_strong, identity_reason = _identity_points(voucher, comprobante)
    ref_points, ref_reason = _reference_points(voucher.referencia_texto, comprobante)

    raw_score = _AMOUNT_POINTS[amount_match] + identity_points + date_points + ref_points
    total_score = min(_MAX_SCORE, raw_score).quantize(_CENT, rounding=ROUND_HALF_UP)

    razones = tuple(r for r in (identity_reason, _AMOUNT_REASONS[amount_match], ref_reason) if r)
    return ScoredCandidate(
        comprobante=comprobante,
        score=total_score,
        amount_match=amount_match,
        identity_strong=identity_strong,
        razones=razones,
    )


def _identity_points(
    voucher: VoucherSummary, comprobante: ComprobanteSummary
) -> tuple[Decimal, bool, str | None]:
    if (
        voucher.documento_contraparte
        and comprobante.ruc_contraparte
        and voucher.documento_contraparte == comprobante.ruc_contraparte
    ):
        return Decimal("35.00"), True, "RUC/DNI de contraparte coincide"

    sim = name_similarity(voucher.titular_contraparte, comprobante.razon_social_contraparte)
    if sim >= Decimal("0.90"):
        return Decimal("30.00"), True, f"Nombre coincide ({sim})"
    if sim >= Decimal("0.75"):
        return Decimal("18.00"), False, f"Nombre similar ({sim})"
    return Decimal("0.00"), False, None


def _classify_amount(monto: Decimal, comprobante: ComprobanteSummary, config: ScoringConfig) -> AmountMatch:
    if abs(monto - comprobante.saldo_pendiente) <= config.amount_tolerance:
        return AmountMatch.EXACT
    if _is_net_of_detraccion(monto, comprobante, config):
        return AmountMatch.NET_DETRACCION
    if monto < comprobante.saldo_pendiente:
        return AmountMatch.PARTIAL
    return AmountMatch.EXCEEDS


def _is_net_of_detraccion(monto: Decimal, comprobante: ComprobanteSummary, config: ScoringConfig) -> bool:
    if (
        comprobante.tiene_pagos_previos
        or comprobante.monto_detraccion > Decimal("0.00")
        or comprobante.moneda != "PEN"
        or comprobante.importe_total <= DETRACCION_MONTO_MINIMO
    ):
        return False
    for rate in config.detraccion_rates:
        detraccion = (comprobante.importe_total * rate).quantize(_UNIDAD, rounding=ROUND_HALF_UP)
        esperado = comprobante.saldo_pendiente - detraccion
        if abs(monto - esperado) <= config.amount_tolerance:
            return True
    return False


def _date_points(fecha_pago: date, comprobante: ComprobanteSummary, config: ScoringConfig) -> Decimal | None:
    delta = (fecha_pago - comprobante.fecha_emision).days
    if delta < -config.days_before or delta > config.days_after:
        return None
    refs = [comprobante.fecha_emision]
    if comprobante.fecha_vencimiento is not None:
        refs.append(comprobante.fecha_vencimiento)
    distance = min(abs((fecha_pago - ref).days) for ref in refs)
    ratio = Decimal(1) - (Decimal(distance) / Decimal(config.days_after))
    points = max(Decimal("5.00"), Decimal("15.00") * ratio)
    return points.quantize(_CENT, rounding=ROUND_HALF_UP)


def _reference_points(
    referencia_texto: str | None, comprobante: ComprobanteSummary
) -> tuple[Decimal, str | None]:
    if not referencia_texto:
        return Decimal("0.00"), None
    upper = referencia_texto.upper()
    pattern = re.compile(
        rf"\b{re.escape(comprobante.serie.upper())}[-\s]*0*{re.escape(comprobante.numero)}\b"
    )
    if pattern.search(upper):
        return Decimal("5.00"), f"Referencia {comprobante.referencia} mencionada"
    return Decimal("0.00"), None
