"""Validación determinística de vouchers peruanos (sin confiar en el score del LLM)."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from apps.vouchers.models import DireccionVoucher, EntidadFinanciera
from apps.vouchers.schemas import NormalizedVoucher, ValidationResult, VoucherExtractionItem

_CENT = Decimal("0.01")
_MAX_PLAUSIBLE_AMOUNT = Decimal("10000000.00")
_MAX_AGE_DAYS = 365
_RUC_PREFIXES = frozenset({"10", "15", "16", "17", "20"})
_RUC_WEIGHTS = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y")
_TIME_FORMATS = ("%H:%M:%S", "%H:%M", "%I:%M %p", "%I:%M:%S %p")

OPERATION_NUMBER_PATTERNS: dict[EntidadFinanciera, re.Pattern[str]] = {
    EntidadFinanciera.BCP: re.compile(r"^\d{6,10}$"),
    EntidadFinanciera.BBVA: re.compile(r"^[A-Z0-9]{6,14}$"),
    EntidadFinanciera.INTERBANK: re.compile(r"^\d{7,12}$"),
    EntidadFinanciera.SCOTIABANK: re.compile(r"^[A-Z0-9]{6,14}$"),
    EntidadFinanciera.YAPE: re.compile(r"^\d{6,10}$"),
    EntidadFinanciera.PLIN: re.compile(r"^[A-Z0-9]{6,16}$"),
    EntidadFinanciera.BANBIF: re.compile(r"^[A-Z0-9]{6,14}$"),
    EntidadFinanciera.PICHINCHA: re.compile(r"^[A-Z0-9]{6,14}$"),
    EntidadFinanciera.BN: re.compile(r"^\d{6,12}$"),
    EntidadFinanciera.OTRO: re.compile(r"^[A-Z0-9]{4,24}$"),
}


_PDF_PAGE_RE = re.compile(rb"/Type\s*/Page\b")


def inspect_uploaded_file(content: bytes, *, max_pdf_pages: int = 10) -> tuple[str, int | None]:
    """Valida el tipo real del archivo por magic bytes (no solo extensión) y páginas en PDF.

    Devuelve (mime_type_real, pdf_pages_or_none). Lanza ValueError si no es un formato permitido.
    """
    if len(content) < 12:
        raise ValueError("Archivo corrupto o demasiado pequeño.")
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", None
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", None
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp", None
    if content.startswith(b"%PDF-"):
        pages = len(_PDF_PAGE_RE.findall(content))
        if pages == 0:
            pages = 1
        if pages > max_pdf_pages:
            raise ValueError(f"El PDF tiene {pages} páginas; el máximo permitido es {max_pdf_pages}.")
        return "application/pdf", pages
    raise ValueError("Tipo de archivo real no permitido. Solo se aceptan JPEG, PNG, WEBP o PDF válidos.")


def validate_ruc_mod11(ruc: str) -> bool:
    cleaned = ruc.strip()
    if len(cleaned) != 11 or not cleaned.isdigit() or cleaned[:2] not in _RUC_PREFIXES:
        return False
    total = sum(int(d) * w for d, w in zip(cleaned[:10], _RUC_WEIGHTS, strict=True))
    check = 11 - (total % 11)
    if check == 10:
        check = 0
    elif check == 11:
        check = 1
    return check == int(cleaned[10])


def validate_dni(dni: str) -> bool:
    cleaned = dni.strip()
    return len(cleaned) == 8 and cleaned.isdigit()


def validate_identity_document(doc: str) -> bool:
    cleaned = re.sub(r"\D", "", doc)
    if len(cleaned) == 11:
        return validate_ruc_mod11(cleaned)
    if len(cleaned) == 8:
        return validate_dni(cleaned)
    return False


def mask_account(account: str | None) -> str | None:
    if not account:
        return None
    digits = re.sub(r"\D", "", account)
    if len(digits) >= 4:
        return f"****{digits[-4:]}"
    cleaned = " ".join(account.split())
    return f"****{cleaned[-4:]}" if cleaned else None


def clean_operation_number(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"[^0-9A-Za-z]", "", raw).upper()
    return cleaned or None


def normalize_extraction_item(
    item: VoucherExtractionItem,
    *,
    company_ruc: str | None = None,
) -> NormalizedVoucher:
    monto = _parse_decimal(item.monto)
    fecha_pago = _parse_date(item.fecha_pago)
    hora_pago = _parse_optional_time(item.hora_pago)
    doc_origen = _extract_digits(item.documento_origen)
    doc_destino = _extract_digits(item.documento_destino)

    direccion = item.direccion
    if direccion is None and company_ruc:
        if doc_destino == company_ruc:
            direccion = DireccionVoucher.INGRESO
        elif doc_origen == company_ruc:
            direccion = DireccionVoucher.EGRESO

    return NormalizedVoucher(
        entidad=item.entidad,
        direccion=direccion,
        monto=monto,
        moneda=item.moneda,
        fecha_pago=fecha_pago,
        hora_pago=hora_pago,
        numero_operacion=clean_operation_number(item.numero_operacion),
        titular_origen=_clean_text(item.titular_origen),
        documento_origen=doc_origen,
        titular_destino=_clean_text(item.titular_destino),
        documento_destino=doc_destino,
        cuenta_destino_masked=mask_account(item.cuenta_destino),
        raw_item=item.model_dump(mode="json"),
    )


def validate_voucher(
    voucher: NormalizedVoucher,
    *,
    today: date | None = None,
    max_age_days: int = _MAX_AGE_DAYS,
) -> ValidationResult:
    ref_today = today or date.today()
    errors: list[str] = []

    if voucher.monto <= Decimal("0.00"):
        errors.append(f"Monto no positivo: {voucher.monto}")
    elif voucher.monto > _MAX_PLAUSIBLE_AMOUNT:
        errors.append(f"Monto excede máximo plausible: {voucher.monto}")

    if voucher.fecha_pago > ref_today + timedelta(days=1):
        errors.append(f"Fecha de pago futura: {voucher.fecha_pago.isoformat()}")
    elif voucher.fecha_pago < ref_today - timedelta(days=max_age_days):
        errors.append(
            f"Fecha de pago con antigüedad mayor a {max_age_days} días: {voucher.fecha_pago.isoformat()}"
        )

    if not voucher.numero_operacion:
        errors.append("Falta número de operación")
    else:
        pattern = OPERATION_NUMBER_PATTERNS[voucher.entidad]
        if not pattern.match(voucher.numero_operacion):
            errors.append(
                f"Formato de número de operación inválido para {voucher.entidad.value}: "
                f"'{voucher.numero_operacion}'"
            )

    if voucher.documento_origen and not validate_identity_document(voucher.documento_origen):
        errors.append(f"Documento origen inválido (RUC mod 11 / DNI): '{voucher.documento_origen}'")

    if voucher.documento_destino and not validate_identity_document(voucher.documento_destino):
        errors.append(f"Documento destino inválido (RUC mod 11 / DNI): '{voucher.documento_destino}'")

    if voucher.direccion is None:
        errors.append("Dirección del voucher no determinada (EGRESO/INGRESO)")

    return ValidationResult(ok=not errors, errors=tuple(errors))


def _parse_decimal(raw: str) -> Decimal:
    cleaned = raw.replace(",", "").replace("S/", "").replace("US$", "").replace("$", "").strip()
    try:
        return Decimal(cleaned).quantize(_CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f"Monto inválido: {raw!r}") from exc


def _parse_date(raw: str) -> date:
    text = raw.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Fecha de pago inválida: {raw!r}")


def _parse_optional_time(raw: str | None) -> time | None:
    if not raw:
        return None
    text = re.sub(r"\s*([ap])\.?\s*m\.?$", r" \1M", raw.strip(), flags=re.IGNORECASE).upper()
    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def _extract_digits(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    return digits or None


def _clean_text(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = " ".join(raw.split())
    return cleaned or None
