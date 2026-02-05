"""Phase 5 retry-policy unit tests — no network, no waiting.

Tests the retryability predicate directly (tenacity's backoff machinery is
not ours to test; what matters is which errors we classify as transient).
"""


def _api_error(code: int):
    from google.genai import errors

    return errors.APIError(code, {"error": {"message": f"http {code}", "status": str(code)}})


def test_transient_codes_are_retryable():
    from app.services.ai.client import _is_retryable

    for code in (429, 500, 502, 503, 504):
        assert _is_retryable(_api_error(code)), f"{code} should be retryable"


def test_client_errors_fail_fast():
    from app.services.ai.client import _is_retryable

    for code in (400, 401, 403, 404):
        assert not _is_retryable(_api_error(code)), f"{code} should fail fast"


def test_connection_errors_are_retryable():
    from app.services.ai.client import _is_retryable

    assert _is_retryable(ConnectionError("boom"))
    assert _is_retryable(TimeoutError("slow"))
    assert not _is_retryable(ValueError("logic bug"))


def test_generation_uses_minute_spanning_policy():
    """The Vertex quota is per-minute: waits under ~15s retry inside the same
    quota window and always lose. Guards against reintroducing short backoff."""
    from app.services.ai.client import _generate_once

    assert _generate_once.retry.wait.min >= 15
    assert _generate_once.retry.stop.max_attempt_number >= 7


def test_embeddings_use_minute_spanning_policy():
    from app.services.ai.embeddings import _embed_batch_once

    assert _embed_batch_once.retry.wait.min >= 15
    assert _embed_batch_once.retry.stop.max_attempt_number >= 7


def test_retry_decorator_exhausts_attempts(monkeypatch):
    """Wire the predicate to a failing function with waits zeroed out."""
    import tenacity

    from app.services.ai import client as client_mod

    calls = {"n": 0}

    @tenacity.retry(
        retry=tenacity.retry_if_exception(client_mod._is_retryable),
        wait=tenacity.wait_none(),
        stop=tenacity.stop_after_attempt(7),
        reraise=True,
    )
    def always_429():
        calls["n"] += 1
        raise _api_error(429)

    from google.genai import errors

    try:
        always_429()
        raised = False
    except errors.APIError:
        raised = True

    assert raised
    assert calls["n"] == 7
