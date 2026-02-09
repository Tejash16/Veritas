"""update_session_progress — row-locked merges under concurrency, and the
deleted-row (False) cancellation signal.

Uses a dedicated seeded user so no demo-account retention math is disturbed.
"""

import threading


def _seed_user(username, password="pw-progress-tests"):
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


def _make_session(user_id, status="processing"):
    from app.db.models import AuditSession
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        session = AuditSession(user_id=user_id, kind="validation", status=status, result={})
        db.add(session)
        db.commit()
        return session.id
    finally:
        db.close()


def _get_progress(session_id):
    from app.db.models import AuditSession
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        session = db.query(AuditSession).filter(AuditSession.id == session_id).first()
        return dict((session.result or {}).get("progress", {})), session.progress
    finally:
        db.close()


def test_concurrent_writers_never_clobber(client):
    """Two branches writing disjoint progress keys in parallel: the row lock
    serializes the read-modify-write merges, so both key sets survive."""
    from app.services.session_progress import update_session_progress

    user_id = _seed_user("progress_concurrent")
    sid = _make_session(user_id)
    errors = []

    def writer(fn):
        try:
            fn()
        except Exception as exc:  # surfaced below — thread asserts don't fail pytest
            errors.append(exc)

    def pdf_writer():
        for i in range(20):
            assert update_session_progress(
                sid,
                {"pages_completed": i, "pdf_values_extracted": i * 3},
                progress_value=i,
            )

    def excel_writer():
        for i in range(20):
            assert update_session_progress(
                sid,
                {"excel_embeddings_created": i, "total_excel_cells": 100},
            )

    threads = [
        threading.Thread(target=writer, args=(pdf_writer,)),
        threading.Thread(target=writer, args=(excel_writer,)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, errors
    progress, progress_value = _get_progress(sid)
    assert progress["pages_completed"] == 19
    assert progress["pdf_values_extracted"] == 57
    assert progress["excel_embeddings_created"] == 19
    assert progress["total_excel_cells"] == 100
    assert progress_value == 19


def test_returns_false_when_session_deleted(client):
    from app.db.models import AuditSession
    from app.db.session import SessionLocal
    from app.services.session_progress import update_session_progress

    user_id = _seed_user("progress_deleted")
    sid = _make_session(user_id)

    db = SessionLocal()
    try:
        db.query(AuditSession).filter(AuditSession.id == sid).delete()
        db.commit()
    finally:
        db.close()

    assert update_session_progress(sid, {"message": "late write"}) is False
