"""Database engine and session management (Postgres-only)."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings

# 2 uvicorn workers x (5 + 10) = 30 max connections, well under Postgres' default 100
engine = create_engine(
    get_settings().DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """
    Database dependency for FastAPI endpoints.
    Yields a database session, rolls back on error, and ensures cleanup.
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
