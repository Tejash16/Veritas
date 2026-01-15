"""INTERIM demo-user seeding — deleted in Phase 3 (env-seeded admin replaces it).

Run standalone (docker-entrypoint.sh does this after migrations, before the
workers fork): python -m app.db.seed
"""

import structlog

from app.core.security import hash_password
from app.db.models import User
from app.db.session import SessionLocal

logger = structlog.get_logger()

DEFAULT_USERS = [
    ("demo", "demo123", "auditor"),
    ("admin", "admin123", "admin"),
    ("auditor", "auditor123", "auditor"),
]


def seed_demo_users() -> None:
    """Idempotently create the demo users (per-username check)."""
    db = SessionLocal()
    try:
        for username, password, role in DEFAULT_USERS:
            if not db.query(User).filter(User.username == username).first():
                db.add(User(username=username, password_hash=hash_password(password), role=role))
                logger.info("seeded_user", username=username, role=role)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_users()
