"""Credential-gated live Vertex AI integration tests.

Skipped unless BOTH env vars are set:
  GCP_SA_KEY_LIVE   path to a service-account key (conftest blanks
                    GOOGLE_APPLICATION_CREDENTIALS for the offline suite,
                    so the live gate uses its own variable)
  GCP_PROJECT_LIVE  the GCP project id (e.g. docrack-veritas)

conftest freezes Settings with GCP_PROJECT="" for the offline suite, so these
tests build their own genai.Client instead of using the cached factories.

Run: GCP_PROJECT_LIVE=docrack-veritas GCP_SA_KEY_LIVE=../secrets/sa.json pytest tests/test_vertex_live.py
"""

import os

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(
    not (os.environ.get("GCP_SA_KEY_LIVE") and os.environ.get("GCP_PROJECT_LIVE")),
    reason="live Vertex credentials not configured (GCP_SA_KEY_LIVE + GCP_PROJECT_LIVE)",
)


def _client(location: str):
    from google import genai

    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.environ["GCP_SA_KEY_LIVE"]
    return genai.Client(
        vertexai=True,
        project=os.environ["GCP_PROJECT_LIVE"],
        location=location,
    )


def test_embed_768_and_normalization():
    from google.genai import types

    from app.services.ai.embeddings import l2_normalize

    # Bind the client to a local — a temporary genai.Client is GC'd after the
    # .models attribute access and its finalizer closes the httpx transport.
    client = _client("us-central1")
    resp = client.models.embed_content(
        model="gemini-embedding-001",
        contents=["revenue fy26 2759", "growth rate 0.42"],
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_DOCUMENT",
            output_dimensionality=768,
        ),
    )
    assert len(resp.embeddings) == 2
    for e in resp.embeddings:
        v = np.asarray(e.values, dtype=np.float32)
        assert v.shape == (768,)
        normalized = l2_normalize(v)
        assert np.isclose(np.linalg.norm(normalized), 1.0, atol=1e-5)


def test_structured_generation_parses():
    from google.genai import types
    from pydantic import BaseModel

    class Answer(BaseModel):
        number: int
        word: str

    client = _client("global")
    response = client.models.generate_content(
        model="gemini-2.5-pro",
        contents=["Reply with number=7 and word=seven."],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Answer,
            max_output_tokens=4096,
            temperature=0.0,
        ),
    )
    parsed = response.parsed
    assert isinstance(parsed, Answer)
    assert parsed.number == 7
