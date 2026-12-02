from __future__ import annotations

import logging
from typing import Any, Protocol

from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError
from tenacity.wait import wait_base

from apps.core.http_utils import DEFAULT_RETRY_WAIT, build_retrying, is_transient_http_error
from apps.vouchers.base import ExtractionOutput, VoucherDocument, VoucherExtractionError
from apps.vouchers.schemas import NormalizedVoucher, VoucherExtractionBatch
from apps.vouchers.validators import normalize_extraction_item

logger = logging.getLogger(__name__)

_EXTRACTION_PROMPT_TEMPLATE = """\
Eres un asistente contable peruano. Analiza la constancia de pago adjunta (BCP, BBVA, Interbank,
Scotiabank, Yape, Plin, BanBif, Pichincha, Banco de la Nación u otra entidad) y devuelve SOLO los
datos visibles según el esquema JSON.

Contexto de la empresa cliente:
- RUC: {company_ruc}
- Razón social: {company_name}

Reglas:
- Si el PDF contiene múltiples constancias o transferencias (pago masivo), devuelve un elemento por
  cada operación en la lista `vouchers`.
- No inventes datos: si un campo no es visible o legible, devuelve null.
- monto: importe exacto de la operación como texto decimal sin símbolo (ej. "S/ 1,250.50" -> "1250.50").
- fecha_pago en YYYY-MM-DD (convierte meses en español, ej. "01 dic. 2026" -> "2026-12-01").
- hora_pago en HH:MM (24 horas, ej. "3:45 p. m." -> "15:45").
- direccion: "EGRESO" si la empresa cliente envía/paga; "INGRESO" si la empresa cliente recibe/cobra;
  null si no puede determinarse con certeza.
- numero_operacion: copia el código de operación/transacción/constancia tal como figura.
- documento_origen / documento_destino: solo RUC (11 dígitos) o DNI (8 dígitos) visibles.
- es_documento_valido=false si el archivo no es una constancia de pago.
"""


class GenerativeModels(Protocol):
    def generate_content(self, *, model: str, contents: Any, config: Any) -> Any: ...


class GenAIClient(Protocol):
    @property
    def models(self) -> GenerativeModels: ...


def _is_transient_genai_error(exc: BaseException) -> bool:
    if isinstance(exc, genai_errors.ServerError):
        return True
    if isinstance(exc, genai_errors.ClientError):
        return exc.code == 429
    return is_transient_http_error(exc)


class GeminiVoucherExtractor:
    def __init__(
        self,
        client: GenAIClient,
        model: str,
        *,
        max_file_bytes: int,
        retry_attempts: int = 4,
        retry_wait: wait_base = DEFAULT_RETRY_WAIT,
    ) -> None:
        self._client = client
        self._model = model
        self._max_file_bytes = max_file_bytes
        self._retrying = build_retrying(_is_transient_genai_error, retry_attempts, retry_wait)

    def extract(
        self,
        document: VoucherDocument,
        *,
        company_ruc: str | None = None,
        company_name: str | None = None,
    ) -> ExtractionOutput:
        if not document.contenido:
            raise VoucherExtractionError("Archivo vacío")
        if len(document.contenido) > self._max_file_bytes:
            size_mb = len(document.contenido) / 1_048_576
            raise VoucherExtractionError(f"Archivo de {size_mb:.1f} MB excede el límite permitido")

        prompt = _EXTRACTION_PROMPT_TEMPLATE.format(
            company_ruc=company_ruc or "No especificado",
            company_name=company_name or "No especificada",
        )
        batch = self._retrying.copy()(self._call_model, document.contenido, document.mime_type, prompt)
        raw_batch = batch.model_dump(mode="json")

        if not batch.es_documento_valido or not batch.vouchers:
            reason = batch.motivo_invalido or "No se detectaron constancias de pago válidas"
            raise VoucherExtractionError(reason, raw_batch)

        normalized: list[NormalizedVoucher] = []
        for idx, item in enumerate(batch.vouchers, start=1):
            try:
                normalized.append(normalize_extraction_item(item, company_ruc=company_ruc))
            except ValueError as exc:
                raise VoucherExtractionError(
                    f"Error normalizando voucher #{idx} en {document.nombre}: {exc}",
                    raw_batch,
                ) from exc

        logger.info("Archivo %s extraído con Gemini: %d voucher(s)", document.nombre, len(normalized))
        return ExtractionOutput(vouchers=tuple(normalized), raw_batch=raw_batch)

    def _call_model(self, contenido: bytes, mime_type: str, prompt: str) -> VoucherExtractionBatch:
        response = self._client.models.generate_content(
            model=self._model,
            contents=[types.Part.from_bytes(data=contenido, mime_type=mime_type), prompt],
            config=types.GenerateContentConfig(
                temperature=0,
                response_mime_type="application/json",
                response_schema=VoucherExtractionBatch,
            ),
        )
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, VoucherExtractionBatch):
            return parsed
        text = getattr(response, "text", None)
        if not text:
            raise VoucherExtractionError("El modelo no devolvió contenido")
        try:
            return VoucherExtractionBatch.model_validate_json(text)
        except ValidationError as exc:
            raise VoucherExtractionError("La respuesta del modelo no cumple el esquema") from exc
