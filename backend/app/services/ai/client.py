"""Vertex AI client factories, shared retry policy, structured-output helper.

Two cached clients: Gemini generation lives in GCP_LOCATION (global) while
gemini-embedding-001 is served regionally from GCP_EMBED_LOCATION. The clients
hold only credentials/connection state — safe for concurrent use across jobs;
all per-job state lives in function arguments and the database.

All functions here are synchronous; callers run them via asyncio.to_thread /
an executor. Retries (tenacity) apply to transient transport errors only and
run worker-side — the API never calls Gemini after Phase 4.
"""

import os
from functools import lru_cache

import structlog
from google import genai
from google.genai import errors, types
from pydantic import BaseModel
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.config import get_settings

logger = structlog.get_logger()

# 429 = quota/rate limit; 5xx = transient server errors; 504 = deadline.
_RETRYABLE_CODES = {429, 500, 502, 503, 504}


def ai_configured() -> bool:
    """AI features are enabled iff a GCP project is configured."""
    return bool(get_settings().GCP_PROJECT)


def _export_credentials_env() -> None:
    """Make GOOGLE_APPLICATION_CREDENTIALS from Settings visible to google-auth.

    pydantic-settings reads backend/.env without exporting to os.environ, but
    google-auth only looks at the process env. In Docker the variable is set
    directly on the container and this is a no-op.
    """
    creds = get_settings().GOOGLE_APPLICATION_CREDENTIALS
    if creds and not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = creds


@lru_cache
def get_gemini_client() -> genai.Client:
    s = get_settings()
    _export_credentials_env()
    return genai.Client(vertexai=True, project=s.GCP_PROJECT, location=s.GCP_LOCATION)


@lru_cache
def get_embed_client() -> genai.Client:
    s = get_settings()
    _export_credentials_env()
    return genai.Client(vertexai=True, project=s.GCP_PROJECT, location=s.GCP_EMBED_LOCATION)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, errors.APIError):  # covers ClientError (4xx) and ServerError (5xx)
        return exc.code in _RETRYABLE_CODES
    return isinstance(exc, (ConnectionError, TimeoutError))


def _log_retry(retry_state) -> None:
    logger.warning(
        "genai_retry",
        attempt=retry_state.attempt_number,
        wait_seconds=getattr(retry_state.next_action, "sleep", None),
        error=str(retry_state.outcome.exception()),
    )


# Non-retryable errors (400 bad schema, 401/403 auth, 404 model/location) fail
# fast — retrying them only burns minutes per job.
retry_genai = retry(
    retry=retry_if_exception(_is_retryable),
    wait=wait_exponential(multiplier=2, min=2, max=60),
    stop=stop_after_attempt(5),
    reraise=True,
    before_sleep=_log_retry,
)


# Embedding quota is per-minute (5 RPM on unupgradable projects): short waits
# retry inside the same quota window and always lose. Waits must span minutes.
retry_embed = retry(
    retry=retry_if_exception(_is_retryable),
    wait=wait_exponential(multiplier=15, min=15, max=120),
    stop=stop_after_attempt(7),
    reraise=True,
    before_sleep=_log_retry,
)


@retry_genai
def _generate_once(model: str, contents: list, config: types.GenerateContentConfig):
    return get_gemini_client().models.generate_content(model=model, contents=contents, config=config)


def generate_structured(
    model: str,
    contents: list,
    schema: type[BaseModel],
    *,
    max_output_tokens: int = 65535,
    context: str = "",
) -> BaseModel:
    """Call Gemini with a pydantic response_schema and return the parsed model.

    response.parsed is None when the model violated the schema or the output
    was truncated; that gets exactly one full retry (with a fresh transport
    retry budget), then a RuntimeError — the job fails cleanly.
    """
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema,
        max_output_tokens=max_output_tokens,
        temperature=0.0,
    )
    last_response = None
    for attempt in (1, 2):
        response = _generate_once(model, contents, config)
        parsed = response.parsed
        if parsed is not None:
            return parsed
        last_response = response
        finish_reason = None
        if response.candidates:
            finish_reason = getattr(response.candidates[0], "finish_reason", None)
        logger.warning(
            "structured_output_unparsed",
            context=context,
            attempt=attempt,
            finish_reason=str(finish_reason),
            text_snippet=(response.text or "")[:500] if response.candidates else "",
        )
    raise RuntimeError(
        f"Structured output failed twice for {context or schema.__name__} "
        f"(finish_reason={getattr(last_response.candidates[0], 'finish_reason', None) if last_response and last_response.candidates else None})"
    )
