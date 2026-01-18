"""Idempotent initial-admin seeding from ADMIN_USERNAME / ADMIN_INITIAL_PASSWORD.

Run standalone (docker-entrypoint.sh does this after migrations, before the
workers fork): python -m app.scripts.seed_admin

- Envs unset → skipped with a warning (never fails startup).
- Username already exists → skipped untouched (a since-changed password must
  never be clobbered on reboot).
- Otherwise the admin is created with must_change_password=true, so the first
  login forces a password change.
"""

import structlog

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import User
from app.db.session import SessionLocal

logger = structlog.get_logger()


def seed_admin() -> None:
    settings = get_settings()
    username = settings.ADMIN_USERNAME
    password = settings.ADMIN_INITIAL_PASSWORD

    if not username or not password:
        logger.warning("seed_admin_skipped", reason="ADMIN_USERNAME/ADMIN_INITIAL_PASSWORD not set")
        return

    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == username).first():
            logger.info("seed_admin_skipped", reason="user already exists", username=username)
            return
        db.add(User(
            username=username,
            password_hash=hash_password(password),
            role="admin",
            must_change_password=True,
        ))
        db.commit()
        logger.info("seeded_admin", username=username)
    finally:
        db.close()


if __name__ == "__main__":
    seed_admin()
