"""SQLAlchemy models for Veritas AI Auditor."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, JSON, String
from sqlalchemy.orm import declarative_base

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
