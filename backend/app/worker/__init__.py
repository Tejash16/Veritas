"""DB-backed job worker (Phase 4).

Run with `python -m app.worker`. Claims rows from the jobs table via
FOR UPDATE SKIP LOCKED, executes handlers, heartbeats every 15 s, and reaps
stale jobs left behind by crashed workers.
"""
