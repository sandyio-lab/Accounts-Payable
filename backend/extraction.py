import logging
import os
import time
from functools import lru_cache

from dotenv import load_dotenv
from google import genai
from google.genai import errors
from google.genai import types
from pydantic import ValidationError

from schemas import ExtractedInvoice, is_readable_invoice

load_dotenv(".env.local", override=False)
load_dotenv(".env", override=False)

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
MAX_RESPONSE_ATTEMPTS = 2
SUPPORTED_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}


def _gemini_response_schema() -> dict[str, object]:
    schema = ExtractedInvoice.model_json_schema()

    def remove_unsupported_properties(value: object) -> None:
        if isinstance(value, dict):
            value.pop("additionalProperties", None)
            for child in value.values():
                remove_unsupported_properties(child)
        elif isinstance(value, list):
            for child in value:
                remove_unsupported_properties(child)

    remove_unsupported_properties(schema)
    return schema


class InvoiceExtractionError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _get_client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in the backend environment.")
    return genai.Client(api_key=api_key)


def extract_invoice(
    file_bytes: bytes,
    mime_type: str,
) -> ExtractedInvoice | None:
    if not file_bytes:
        return None
    if mime_type not in SUPPORTED_MIME_TYPES:
        raise ValueError(f"Unsupported invoice MIME type: {mime_type}")

    client = _get_client()
    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    prompt = (
        "Extract the invoice fields from the supplied document. Return only the "
        "requested structured data. Use null for fields that are missing or "
        "unreadable; never guess. Include each visible invoice line. For money "
        "and quantities, return numeric values without currency symbols. For "
        "currency, return an ISO 4217 code if printed. If the Indian rupee "
        "symbol ₹ is shown, return INR. Otherwise preserve the visible symbol "
        "exactly and do not infer which currency '$' means. "
        "bank_account_last4 must contain exactly the final four digits when "
        "visible, otherwise null."
    )
    document = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)
    last_validation_error: ValidationError | None = None
    last_api_error: errors.APIError | None = None

    for attempt in range(1, MAX_RESPONSE_ATTEMPTS + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[prompt, document],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_gemini_response_schema(),
                    temperature=0,
                ),
            )
        except errors.APIError as error:
            if error.code not in {429, 500, 502, 503, 504}:
                raise
            last_api_error = error
            logger.warning(
                "Gemini request failed with retryable status %s (attempt %s/%s).",
                error.code,
                attempt,
                MAX_RESPONSE_ATTEMPTS,
            )
            if attempt < MAX_RESPONSE_ATTEMPTS:
                time.sleep(0.5 * attempt)
            continue

        last_api_error = None
        response_text = response.text
        if not response_text:
            return None

        try:
            invoice = ExtractedInvoice.model_validate_json(response_text)
        except ValidationError as error:
            last_validation_error = error
            logger.warning(
                "Gemini returned invalid invoice JSON (attempt %s/%s).",
                attempt,
                MAX_RESPONSE_ATTEMPTS,
            )
            continue

        return invoice if is_readable_invoice(invoice) else None

    if last_api_error is not None:
        raise InvoiceExtractionError(
            "Gemini request failed after "
            f"{MAX_RESPONSE_ATTEMPTS} attempts (status {last_api_error.code})."
        ) from last_api_error

    raise InvoiceExtractionError(
        "Gemini returned invalid invoice data after "
        f"{MAX_RESPONSE_ATTEMPTS} attempts."
    ) from last_validation_error
