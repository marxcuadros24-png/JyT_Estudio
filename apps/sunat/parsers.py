"""Parseo de propuestas SIRE (RCE Compras y RVIE Ventas) desde archivos ZIP o TXT/CSV."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict, Field

from apps.sunat.models import EstadoSunatComprobante, TipoRegistro

_CENT = Decimal("0.01")
_RATE_SCALE = Decimal("0.0001")

FIELD_ALIASES: Mapping[str, tuple[str, ...]] = {
    "periodo": ("periodo",),
    "fecha_emision": ("fechadeemision", "fechaemision"),
    "fecha_vencimiento": ("fechavctopago", "fechavencimiento"),
    "tipo_comprobante": ("tipocpdoc", "tipocp", "tipocomprobante"),
    "serie": ("seriedelcdp", "serie"),
    "numero": ("nrocpodocnroinicialrango", "nrocpodoc", "numero"),
    "ruc_contraparte": ("nrodocidentidad", "ruccontraparte", "nrodoc"),
    "razon_social_contraparte": ("apellidosnombresrazonsocial", "razonsocialcontraparte"),
    "base_imponible": ("bigravada", "bigravadodg", "baseimponible"),
    "igv": ("igvipm", "igvipmdg", "igv"),
    "importe_total": ("totalcp", "importetotal"),
    "moneda": ("moneda", "codmoneda"),
    "tipo_cambio": ("tipocambio", "tipodecambio"),
    "doc_modificado_tipo": ("tipocpmodificado", "tipodocmodificado", "docmodificadotipo"),
    "doc_modificado_serie": ("seriecpmodificado", "seriedocmodificado", "docmodificadoserie"),
    "doc_modificado_numero": ("nrocpmodificado", "nrodocmodificado", "docmodificadonumero"),
    "estado_sunat": ("estadocomprobante", "estcomp", "estado", "indestado"),
}
REQUIRED_FIELDS = frozenset({"fecha_emision", "tipo_comprobante", "serie", "numero", "importe_total"})


class SireParseError(RuntimeError):
    """Error estructural al leer un archivo SIRE."""


class ParsedComprobante(BaseModel):
    model_config = ConfigDict(frozen=True)

    registro: TipoRegistro
    periodo: str = Field(pattern=r"^\d{6}$")
    tipo_comprobante: str = Field(min_length=1, max_length=2)
    serie: str = Field(min_length=1, max_length=20)
    numero: str = Field(min_length=1, max_length=20)
    fecha_emision: date
    fecha_vencimiento: date | None = None
    ruc_contraparte: str = ""
    razon_social_contraparte: str | None = None
    moneda: str = Field(default="PEN", pattern=r"^(PEN|USD)$")
    tipo_cambio: Decimal | None = None
    base_imponible: Decimal = Decimal("0.00")
    igv: Decimal = Decimal("0.00")
    importe_total: Decimal
    doc_modificado_tipo: str | None = None
    doc_modificado_serie: str | None = None
    doc_modificado_numero: str | None = None
    estado_sunat: EstadoSunatComprobante = EstadoSunatComprobante.VIGENTE
    raw_data: dict[str, str] = Field(default_factory=dict)


@dataclass(slots=True)
class SireParseResult:
    comprobantes: list[ParsedComprobante] = field(default_factory=list)
    errores: list[str] = field(default_factory=list)

    def extend(self, other: SireParseResult) -> None:
        self.comprobantes.extend(other.comprobantes)
        self.errores.extend(other.errores)


def parse_sire_archive(
    content: bytes,
    registro: TipoRegistro,
    periodo: str,
) -> SireParseResult:
    result = SireParseResult()
    if not content:
        return result

    if zipfile.is_zipfile(io.BytesIO(content)):
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            data_files = [name for name in archive.namelist() if name.lower().endswith((".txt", ".csv"))]
            for name in data_files:
                decoded = _decode_text(archive.read(name))
                result.extend(parse_sire_text(decoded, registro, periodo))
        return result

    result.extend(parse_sire_text(_decode_text(content), registro, periodo))
    return result


def parse_sire_text(
    content: str,
    registro: TipoRegistro,
    periodo: str,
) -> SireParseResult:
    lines = [line for line in content.splitlines() if line.strip()]
    result = SireParseResult()
    if not lines:
        return result

    delimiter = _detect_delimiter(lines[0])
    reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    headers = [cell.strip() for cell in next(reader)]
    column_map = _map_headers(headers)

    missing = REQUIRED_FIELDS - column_map.keys()
    if missing:
        raise SireParseError(
            f"Columnas requeridas ausentes {sorted(missing)} en archivo SIRE; encabezados: {headers}"
        )

    for line_number, raw_row in enumerate(reader, start=2):
        values = [cell.strip() for cell in raw_row]
        if len(values) < len(headers):
            values.extend([""] * (len(headers) - len(values)))

        def get(field_name: str, row: list[str] = values) -> str:
            pos = column_map.get(field_name)
            return row[pos] if pos is not None else ""

        try:
            doc_mod_tipo = get("doc_modificado_tipo")
            doc_mod_num = get("doc_modificado_numero")
            result.comprobantes.append(
                ParsedComprobante(
                    registro=registro,
                    periodo=get("periodo") or periodo,
                    tipo_comprobante=get("tipo_comprobante").zfill(2),
                    serie=get("serie"),
                    numero=get("numero").lstrip("0") or "0",
                    fecha_emision=_parse_date(get("fecha_emision")),
                    fecha_vencimiento=_parse_optional_date(get("fecha_vencimiento")),
                    ruc_contraparte=get("ruc_contraparte"),
                    razon_social_contraparte=get("razon_social_contraparte") or None,
                    moneda=(get("moneda") or "PEN").upper(),
                    tipo_cambio=_parse_optional_decimal(get("tipo_cambio"), _RATE_SCALE),
                    base_imponible=_parse_decimal(get("base_imponible"), _CENT),
                    igv=_parse_decimal(get("igv"), _CENT),
                    importe_total=_parse_decimal(get("importe_total"), _CENT),
                    doc_modificado_tipo=doc_mod_tipo.zfill(2) if doc_mod_tipo else None,
                    doc_modificado_serie=get("doc_modificado_serie") or None,
                    doc_modificado_numero=(doc_mod_num.lstrip("0") or "0") if doc_mod_num else None,
                    estado_sunat=_parse_estado_sunat(get("estado_sunat")),
                    raw_data=dict(zip(headers, values, strict=False)),
                )
            )
        except (ValueError, InvalidOperation) as exc:
            result.errores.append(f"Línea {line_number}: {exc}")

    return result


def _detect_delimiter(header_line: str) -> str:
    for candidate in ("|", ",", ";"):
        if candidate in header_line:
            return candidate
    return "|"


def _normalize_header(header: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", header).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", ascii_text.lower())


def _map_headers(headers: list[str]) -> dict[str, int]:
    positions: dict[str, int] = {}
    for idx, header in enumerate(headers):
        positions.setdefault(_normalize_header(header), idx)
    mapping: dict[str, int] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in positions:
                mapping[field_name] = positions[alias]
                break
    return mapping


def _decode_text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _parse_decimal(value: str, scale: Decimal) -> Decimal:
    cleaned = value.replace(",", "").strip()
    return Decimal(cleaned or "0").quantize(scale)


def _parse_optional_decimal(value: str, scale: Decimal) -> Decimal | None:
    return _parse_decimal(value, scale) if value.strip() else None


def _parse_date(value: str) -> date:
    cleaned = value.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Fecha inválida '{value}'")


def _parse_optional_date(value: str) -> date | None:
    return _parse_date(value) if value.strip() else None


def _parse_estado_sunat(value: str) -> EstadoSunatComprobante:
    normalized = value.strip().upper()
    if normalized in {"2", "ANULADO", "BAJA", "02"}:
        return EstadoSunatComprobante.ANULADO
    if normalized in {"RECTIFICADO", "MODIFICADO"}:
        return EstadoSunatComprobante.RECTIFICADO
    return EstadoSunatComprobante.VIGENTE
