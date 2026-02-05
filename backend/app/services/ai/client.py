"""Vertex AI client factories, shared retry policy, structured-output helper.

Two cached clients: Gemini generation lives in GCP_LOCATION (global) while
gemini-embedding-001 is served regionally from GCP_EMBED_LOCATION. The clients
hold only credentials/connection state — safe for concurrent use across jobs;
all per-job state lives in function arguments and the database.

All functions here are synchronous; callers run them via asyncio.to_thread /
an executor. Retries (tenacity) apply to transient transport errors only and
run worker-side — the API never calls Gemini after Phase 4.
"""

import json
import os
import threading
import time
from functools import lru_cache
from typing import get_args

import structlog
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError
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


# Vertex quotas are per-minute (5 RPM per base model on unupgradable
# projects): short waits retry inside the same quota window and always lose.
# Waits must span minutes. Non-retryable errors (400 bad schema, 401/403
# auth, 404 model/location) still fail fast via _is_retryable.
retry_vertex_quota = retry(
    retry=retry_if_exception(_is_retryable),
    wait=wait_exponential(multiplier=15, min=15, max=120),
    stop=stop_after_attempt(7),
    reraise=True,
    before_sleep=_log_retry,
)


# GEN_REQUESTS_PER_MINUTE is a hard per-minute Vertex quota shared by every
# generate call in this worker process — serialize the pacing across threads.
# (Embeddings pace themselves the same way in embeddings.py; the quota bucket
# is per base model, so the two throttles are intentionally independent.)
_gen_throttle_lock = threading.Lock()
_gen_next_call_at = 0.0


def _throttle_generate_call() -> None:
    global _gen_next_call_at
    interval = 60.0 / max(1, get_settings().GEN_REQUESTS_PER_MINUTE)
    with _gen_throttle_lock:
        now = time.monotonic()
        wait = _gen_next_call_at - now
        _gen_next_call_at = max(now, _gen_next_call_at) + interval
    if wait > 0:
        logger.info("gen_throttle_wait", seconds=round(wait, 1))
        time.sleep(wait)


@retry_vertex_quota
def _generate_once(model: str, contents: list, config: types.GenerateContentConfig):
    _throttle_generate_call()
    return get_gemini_client().models.generate_content(model=model, contents=contents, config=config)


def _response_text(response) -> str:
    if response is None or not response.candidates:
        return ""
    return response.text or ""


def _finish_reason(response):
    if response is None or not response.candidates:
        return None
    return getattr(response.candidates[0], "finish_reason", None)


def _repair_json(text: str) -> dict | None:
    """Best-effort parse of truncated structured output.

    json.loads first; otherwise walk from the first '{' tracking string/escape
    state and a bracket stack, remember the offset after each element that
    completes as an item of a top-level list (both our schemas are
    {"field": [items]}), truncate there and close with "]}".
    """
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start == -1:
        return None
    stack: list[str] = []
    in_string = False
    escaped = False
    last_complete_item_end = None
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]":
            if not stack:
                return None
            stack.pop()
            if stack == ["{", "["]:
                last_complete_item_end = i + 1
    if last_complete_item_end is None:
        return None
    try:
        return json.loads(text[start:last_complete_item_end] + "]}")
    except json.JSONDecodeError:
        return None


def _salvage_items(
    data: dict | None, schema: type[BaseModel], field: str, context: str
) -> BaseModel | None:
    """Validate list items individually and keep the survivors."""
    if not isinstance(data, dict) or not isinstance(data.get(field), list):
        return None
    item_model = get_args(schema.model_fields[field].annotation)[0]
    kept, dropped = [], 0
    for item in data[field]:
        try:
            kept.append(item_model.model_validate(item))
        except ValidationError:
            dropped += 1
    if not kept:
        return None
    logger.warning("structured_salvage", context=context, kept=len(kept), dropped=dropped)
    return schema.model_validate({field: kept})


def generate_structured(
    model: str,
    contents: list,
    schema: type[BaseModel],
    *,
    max_output_tokens: int = 65535,
    context: str = "",
    salvage_list_field: str | None = None,
) -> BaseModel:
    """Call Gemini with a pydantic response_schema and return the parsed model.

    response.parsed is None when the model violated the schema or the output
    was truncated. Schema violations get exactly one full retry (with a fresh
    transport retry budget); MAX_TOKENS truncation gets none — at temperature
    0 an identical request truncates identically, so the retry would only burn
    a quota slot. Either way, when salvage_list_field is set the raw text is
    then repaired and its items validated individually, keeping the survivors.
    Only after all of that fails does RuntimeError fail the job.
    """
    s = get_settings()
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema,
        max_output_tokens=max_output_tokens,
        temperature=0.0,
        thinking_config=(
            types.ThinkingConfig(thinking_budget=s.GEMINI_THINKING_BUDGET)
            if s.GEMINI_THINKING_BUDGET >= 0
            else None
        ),
    )
    last_response = None
    unparsed_texts: list[str] = []  # newest first
    for attempt in (1, 2):
        response = _generate_once(model, contents, config)
        if response.parsed is not None:
            return response.parsed
        last_response = response
        finish_reason = _finish_reason(response)
        unparsed_texts.insert(0, _response_text(response))
        logger.warning(
            "structured_output_unparsed",
            context=context,
            attempt=attempt,
            finish_reason=str(finish_reason),
            text_snippet=unparsed_texts[0][:500],
        )
        if "MAX_TOKENS" in str(finish_reason):
            break
    if salvage_list_field:
        for text in unparsed_texts:
            salvaged = _salvage_items(_repair_json(text), schema, salvage_list_field, context)
            if salvaged is not None:
                return salvaged
    raise RuntimeError(
        f"Structured output failed for {context or schema.__name__} "
        f"(finish_reason={_finish_reason(last_response)})"
    )
