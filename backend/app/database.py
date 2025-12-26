# app/database.py
"""Database configuration, models, and utilities for Veritas AI Auditor"""

from sqlalchemy import create_engine, Column, Integer, String, DateTime, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime, timezone
import uuid
import structlog
from decouple import config

# Configure logging
logger = structlog.get_logger()

# Configuration from environment variables
DATABASE_URL = config('DATABASE_URL', default='sqlite:///./veritas.db')

# Database setup
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Document(Base):
    """Document model for tracking uploaded files"""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    file_id = Column(String, unique=True, index=True)
    filename = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    content_type = Column(String, nullable=False)
    file_size = Column(Integer, nullable=False)
    document_type = Column(String, nullable=False)
    session_id = Column(String, index=True)
    user_id = Column(String, index=True)
    upload_date = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    processing_status = Column(String, default="uploaded")
    extracted_data = Column(JSON, nullable=True, default=None)
    comprehensive_analysis = Column(JSON, nullable=True, default=None)  # For comprehensive extraction
    extraction_metadata = Column(JSON, nullable=True, default=None)     # For extraction statistics
    processed_date = Column(DateTime, nullable=True, default=None)


class EnhancedUploadSession(Base):
    """Enhanced upload session for tracking document uploads and processing"""
    __tablename__ = "enhanced_upload_sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, unique=True, index=True)
    user_id = Column(String, index=True)
    pdf_document_id = Column(String, nullable=True)
    excel_document_ids = Column(JSON, nullable=True)
    extraction_results = Column(JSON, nullable=True)
    validation_data = Column(JSON, nullable=True)
    validated_pdf_values = Column(JSON, nullable=True, default=None)
    validated_excel_values = Column(JSON, nullable=True, default=None)
    total_files = Column(Integer, default=0)
    total_size = Column(Integer, default=0)
    created_date = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    status = Column(String, default="active")
    # New fields for comprehensive tracking
    comprehensive_statistics = Column(JSON, nullable=True, default=None)
    extraction_performance = Column(JSON, nullable=True, default=None)
    # Processing status tracking fields (for polling)
    processing_status = Column(String, default="pending")  # pending, processing, completed, failed
    processing_message = Column(String, nullable=True, default=None)
    current_page = Column(Integer, default=0)  # Deprecated: use pages_completed instead
    pages_completed = Column(Integer, default=0)  # Number of pages processed (monotonically increasing)
    total_pages = Column(Integer, default=0)
    pdf_values_extracted = Column(Integer, default=0)
    excel_embeddings_created = Column(Integer, default=0)
    total_excel_cells = Column(Integer, default=0)
    processing_start_date = Column(DateTime, nullable=True, default=None)
    processing_completion_date = Column(DateTime, nullable=True, default=None)


class User(Base):
    """User model for authentication and authorization"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String, unique=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String, nullable=False)
    role = Column(String, default="analyst")
    created_date = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_login = Column(DateTime, nullable=True)


class DirectAuditSession(Base):
    """Direct audit session for tracking validation audits"""
    __tablename__ = "direct_audit_sessions"

    id = Column(Integer, primary_key=True, index=True)
    audit_session_id = Column(String, unique=True, index=True)
    upload_session_id = Column(String, index=True)
    user_id = Column(String, index=True)
    validated_pdf_values = Column(JSON, nullable=True)
    validated_excel_values = Column(JSON, nullable=True)
    audit_results = Column(JSON, nullable=True)
    created_date = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    status = Column(String, default="pending")  # pending, processing, completed, failed
    completion_date = Column(DateTime, nullable=True)
    # New field for comprehensive audit metadata
    comprehensive_audit_metadata = Column(JSON, nullable=True, default=None)
    # Progress tracking fields
    current_batch = Column(Integer, default=0)
    total_batches = Column(Integer, default=0)
    processing_message = Column(String, nullable=True, default=None)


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


def get_db():
    """
    Database dependency for FastAPI endpoints
    Yields a database session and ensures proper cleanup
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
