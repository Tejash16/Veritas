"""Phase 6 tests — session history endpoints and newest-10 retention.

Retention is per-user, so every test here seeds its own throwaway user instead
of touching the shared demo account (whose session count other test modules
depend on — demo ends the suite at exactly the retention limit).
"""

import os
from pathlib import Path

import pytest


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _seed_user(username, password="pw-phase6-tests"):
    from app.core.security import hash_password
    from app.db.models import User
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        user = User(
            username=username,
            password_hash=hash_password(password),
            role="auditor",
            must_change_password=False,
        )
        db.add(user)
        db.commit()
        return user.id
    finally:
        db.close()


def _login(client, username, password="pw-phase6-tests"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes):
    response = client.post(
        "/api/upload/documents",
        headers=_auth(token),
        files=[
            ("files", ("report.pdf", tiny_pdf_bytes, "application/pdf")),
            ("files", ("data.xlsx", tiny_xlsx_bytes,
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")),
        ],
    )
    assert response.status_code == 200, response.text
    return response.json()["session_id"]


def _session_dir(session_id):
    return Path(os.environ["UPLOAD_DIR"]) / session_id


def _db():
    from app.db.session import SessionLocal
    return SessionLocal()


def _add_job(session_id, status):
    from app.db.models import Job

    db = _db()
    try:
        job = Job(session_id=session_id, type="process_comprehensive", payload={}, status=status)
        db.add(job)
        db.commit()
        return job.id
    finally:
        db.close()


def _set_job_status(job_id, status):
    from app.db.models import Job

    db = _db()
    try:
        db.query(Job).filter(Job.id == job_id).update({"status": status})
        db.commit()
    finally:
        db.close()


def _add_embedding(session_id):
    from app.db.models import Embedding

    db = _db()
    try:
        db.add(Embedding(
            session_id=session_id,
            sheet="Sheet1",
            chunk_text="Revenue 1234",
            meta={},
            embedding=[0.0] * 768,
        ))
        db.commit()
    finally:
        db.close()


def _add_direct_audit_child(parent_id, user_id, result=None, status="completed"):
    from app.db.models import AuditSession

    db = _db()
    try:
        child = AuditSession(
            user_id=user_id,
            parent_id=parent_id,
            kind="direct_audit",
            status=status,
            result=result or {},
        )
        db.add(child)
        db.commit()
        return child.id
    finally:
        db.close()


def _count(model, **filters):
    db = _db()
    try:
        query = db.query(model)
        for attr, value in filters.items():
            column = getattr(model, attr)
            query = query.filter(column.in_(value) if isinstance(value, (list, set, tuple)) else column == value)
        return query.count()
    finally:
        db.close()


# ---- Auth --------------------------------------------------------------------

def test_sessions_require_auth(client):
    assert client.get("/api/sessions").status_code == 403
    assert client.delete(
        "/api/sessions/00000000-0000-0000-0000-000000000000"
    ).status_code == 403


# ---- Retention: the plan's 12-session scenario --------------------------------

def test_retention_keeps_newest_ten(client, tiny_pdf_bytes, tiny_xlsx_bytes):
    from app.db.models import AuditSession, Document, Embedding, Job

    user_a_id = _seed_user("retention_a")
    _seed_user("retention_b")
    token_a = _login(client, "retention_a")
    token_b = _login(client, "retention_b")

    # Another user's session must be untouched by A's retention
    other_sid = _upload(client, token_b, tiny_pdf_bytes, tiny_xlsx_bytes)

    uploaded = [_upload(client, token_a, tiny_pdf_bytes, tiny_xlsx_bytes)]
    # Attach a finished job + an embedding to the oldest session so the test
    # proves the CASCADE actually reaches jobs and embeddings.
    _add_job(uploaded[0], "succeeded")
    _add_embedding(uploaded[0])

    for _ in range(11):
        uploaded.append(_upload(client, token_a, tiny_pdf_bytes, tiny_xlsx_bytes))

    evicted, kept = uploaded[:2], uploaded[2:]

    # History lists exactly the newest 10, newest first
    response = client.get("/api/sessions", headers=_auth(token_a))
    assert response.status_code == 200
    listed = response.json()
    assert [row["session_id"] for row in listed] == list(reversed(kept))
    assert all(row["kind"] == "validation" for row in listed)
    assert all(row["filenames"] == ["report.pdf", "data.xlsx"] for row in listed)

    # Rows, documents, jobs and embeddings of the evicted sessions are gone
    assert _count(AuditSession, user_id=user_a_id, kind="validation") == 10
    assert _count(AuditSession, id=evicted) == 0
    assert _count(Document, session_id=evicted) == 0
    assert _count(Job, session_id=evicted) == 0
    assert _count(Embedding, session_id=evicted) == 0

    # Directories: evicted gone, kept present
    for sid in evicted:
        assert not _session_dir(sid).exists()
    assert _session_dir(kept[-1]).is_dir()

    # The other user's session survived, row and directory alike
    assert _count(AuditSession, id=other_sid) == 1
    assert _session_dir(other_sid).is_dir()


def test_retention_skips_sessions_with_active_jobs(client, tiny_pdf_bytes, tiny_xlsx_bytes):
    from app.db.models import AuditSession

    _seed_user("retention_c")
    token = _login(client, "retention_c")

    first = _upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)
    job_id = _add_job(first, "queued")

    uploaded = [first]
    for _ in range(10):
        uploaded.append(_upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes))

    # 11 sessions, but the excess one has an active job — skipped, still alive
    assert _count(AuditSession, id=first) == 1
    assert _session_dir(first).is_dir()

    # Job finishes; the next upload sweeps both excess sessions
    _set_job_status(job_id, "succeeded")
    uploaded.append(_upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes))

    assert _count(AuditSession, id=uploaded[:2]) == 0
    assert not _session_dir(first).exists()
    assert _count(AuditSession, kind="validation", id=uploaded) == 10


# ---- History list contents -----------------------------------------------------

def test_list_includes_audit_children_with_parent_files_and_findings(
    client, tiny_pdf_bytes, tiny_xlsx_bytes
):
    user_id = _seed_user("history_list")
    token = _login(client, "history_list")

    parent = _upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)
    child = _add_direct_audit_child(parent, user_id, result={
        "audit_results": {
            "summary": {"total": 5, "matched": 3, "mismatched": 1, "unverifiable": 1},
            "detailed_results": [{"pdf_value": str(n), "audit_reasoning": "x" * 500}
                                 for n in range(200)],
        }
    })

    response = client.get("/api/sessions", headers=_auth(token))
    assert response.status_code == 200
    rows = {row["session_id"]: row for row in response.json()}

    assert rows[child]["kind"] == "direct_audit"
    assert rows[child]["parent_id"] == parent
    assert rows[child]["filenames"] == ["report.pdf", "data.xlsx"]  # borrowed from parent
    assert rows[child]["findings_count"] == 2  # total - matched
    assert rows[parent]["findings_count"] is None

    # Slim list: the ~100 KB detailed_results blob must not ship
    assert len(response.content) < 4096


def test_session_detail_and_ownership(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    _seed_user("history_detail")
    token = _login(client, "history_detail")
    sid = _upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)

    response = client.get(f"/api/sessions/{sid}", headers=_auth(token))
    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == sid
    assert body["kind"] == "validation"
    assert body["filenames"] == ["report.pdf", "data.xlsx"]
    assert body["error"] is None

    # Not-owned, malformed and unknown ids are indistinguishable 404s
    assert client.get(f"/api/sessions/{sid}", headers=_auth(demo_token)).status_code == 404
    assert client.get("/api/sessions/not-a-uuid", headers=_auth(token)).status_code == 404
    assert client.get(
        "/api/sessions/00000000-0000-0000-0000-000000000000", headers=_auth(token)
    ).status_code == 404


# ---- Delete --------------------------------------------------------------------

def test_delete_session(client, demo_token, tiny_pdf_bytes, tiny_xlsx_bytes):
    from app.db.models import AuditSession, Document

    user_id = _seed_user("history_delete")
    token = _login(client, "history_delete")

    sid = _upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)
    child = _add_direct_audit_child(sid, user_id)

    # Someone else's delete attempt: 404, nothing removed
    assert client.delete(f"/api/sessions/{sid}", headers=_auth(demo_token)).status_code == 404
    assert _count(AuditSession, id=sid) == 1

    response = client.delete(f"/api/sessions/{sid}", headers=_auth(token))
    assert response.status_code == 200
    assert response.json() == {"deleted": sid}

    assert _count(AuditSession, id=[sid, child]) == 0  # child cascaded
    assert _count(Document, session_id=sid) == 0
    assert not _session_dir(sid).exists()

    # Idempotence boundary: it is gone, so a second delete is a 404
    assert client.delete(f"/api/sessions/{sid}", headers=_auth(token)).status_code == 404


@pytest.mark.parametrize("job_on_child", [False, True])
def test_delete_conflicts_while_job_active(
    client, tiny_pdf_bytes, tiny_xlsx_bytes, job_on_child
):
    from app.db.models import AuditSession

    username = f"history_conflict_{int(job_on_child)}"
    user_id = _seed_user(username)
    token = _login(client, username)

    sid = _upload(client, token, tiny_pdf_bytes, tiny_xlsx_bytes)
    if job_on_child:
        child = _add_direct_audit_child(sid, user_id, status="processing")
        job_id = _add_job(child, "running")
    else:
        job_id = _add_job(sid, "running")

    assert client.delete(f"/api/sessions/{sid}", headers=_auth(token)).status_code == 409
    assert _count(AuditSession, id=sid) == 1

    _set_job_status(job_id, "succeeded")
    assert client.delete(f"/api/sessions/{sid}", headers=_auth(token)).status_code == 200
    assert _count(AuditSession, id=sid) == 0
