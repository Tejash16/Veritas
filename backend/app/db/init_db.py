"""Database initialization: table creation, migrations, and default users.

The hand-rolled migration here is replaced by Alembic in Phase 2.
"""

import uuid

import structlog

from app.db.models import Base, User
from app.db.session import SessionLocal, engine

logger = structlog.get_logger()


def initialize_database():
    """Initialize database tables"""
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Enhanced database initialized successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise


def migrate_database():
    """Run database migrations for schema changes"""
    db = SessionLocal()
    try:
        # Migration: Add pages_completed column if it doesn't exist
        from sqlalchemy import inspect, text
        inspector = inspect(engine)
        columns = [col['name'] for col in inspector.get_columns('enhanced_upload_sessions')]

        if 'pages_completed' not in columns:
            logger.info("Adding 'pages_completed' column to enhanced_upload_sessions table")
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE enhanced_upload_sessions ADD COLUMN pages_completed INTEGER DEFAULT 0"))
                conn.commit()
            logger.info("Migration completed: pages_completed column added")
        else:
            logger.info("Migration check: pages_completed column already exists")

    except Exception as e:
        logger.error(f"Database migration failed: {e}")
        # Don't raise - allow app to continue even if migration fails
    finally:
        db.close()


def create_default_users(hash_password_func):
    """
    Create default users for the application

    Args:
        hash_password_func: Function to hash passwords (from security utilities)
    """
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            demo_user = User(
                user_id=str(uuid.uuid4()),
                username="demo",
                email="demo@veritas.com",
                hashed_password=hash_password_func("demo123"),
                role="analyst"
            )
            admin_user = User(
                user_id=str(uuid.uuid4()),
                username="admin",
                email="admin@veritas.com",
                hashed_password=hash_password_func("admin123"),
                role="admin"
            )
            auditor_user = User(
                user_id=str(uuid.uuid4()),
                username="auditor",
                email="auditor@veritas.com",
                hashed_password=hash_password_func("auditor123"),
                role="analyst"
            )

            db.add(demo_user)
            db.add(admin_user)
            db.add(auditor_user)
            db.commit()
            logger.info("Default users created successfully")
    except Exception as e:
        logger.error(f"Error creating users: {e}")
        db.rollback()
    finally:
        db.close()
