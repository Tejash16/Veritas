from fastapi import FastAPI, File, UploadFile, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Dict, Any
from datetime import datetime, timedelta, timezone
import os
import uuid
import shutil
import jwt
from jwt.exceptions import PyJWTError, ExpiredSignatureError, InvalidSignatureError
import hashlib
import structlog
import base64
import asyncio
import math

# Service imports
from app.services.enhanced_ai_service import enhanced_gemini_service
from app.api.excel import router as excel_router

# Database imports
from app.database import (
    Document,
    EnhancedUploadSession,
    User,
    DirectAuditSession,
    initialize_database,
    migrate_database,
    create_default_users,
    get_db
)

# Configuration using decouple
from decouple import config

# Logging setup
logger = structlog.get_logger()

# Configuration from environment variables
UPLOAD_DIR = config('UPLOAD_DIR', default='./uploads')
SECRET_KEY = config('SECRET_KEY', default='your-secret-key-change-in-production')
ALGORITHM = config('ALGORITHM', default='HS256')
ACCESS_TOKEN_EXPIRE_MINUTES = config('ACCESS_TOKEN_EXPIRE_MINUTES', default=1440, cast=int)

# Create upload directory
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Authentication utilities
def hash_password(password: str) -> str:
    return hashlib.sha256((password + SECRET_KEY).encode()).hexdigest()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return hash_password(plain_password) == hashed_password

def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()

    now = datetime.now(timezone.utc)  # aware UTC
    expire = now + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))

    to_encode.update({
        "exp": expire,  # PyJWT accepts aware datetimes and converts to timestamp
        "iat": now,
        "nbf": now,
    })

    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_token(credentials: HTTPAuthorizationCredentials) -> dict:
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        return payload
    except ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except (PyJWTError, InvalidSignatureError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

# Initialize database
initialize_database()

# Run database migrations
migrate_database()

# Create default users
create_default_users(hash_password)

# Auth dependency
security = HTTPBearer()

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    payload = verify_token(credentials)
    user_id = payload.get("sub")
    
    user = db.query(User).filter(User.user_id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user

# Pydantic models
class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    access_token: str
    token_type: str
    user: dict

# FastAPI app with comprehensive features
app = FastAPI(
    title="Veritas AI Auditor - Comprehensive Direct Validation Edition",
    description="Advanced enterprise presentation validation with comprehensive extraction and 100% coverage",
    version="13.0.0"  # Updated version for comprehensive features
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://34.93.126.49:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# Routes
@app.get("/")
async def root():
    return {
        "message": "Veritas AI Auditor - Comprehensive Direct Validation Edition",
        "version": "1.0.0", 
        "status": "operational",
        "ai_model": "gemini-2.5-pro",
        "features": [
            "comprehensive_gemini_pdf_extraction",
            "comprehensive_excel_extraction_no_limits", 
            "direct_value_validation",
            "complete_coverage_auditing",
            "no_artificial_bottlenecks",
            "intelligent_batching",
            "large_dataset_support",
            "real_time_validation_ui"
        ],
        "improvements": {
            "excel_extraction": "Removed all artificial limits - extract ALL values",
            "pdf_extraction": "Enhanced coordinate mapping and value detection",
            "validation_ui": "Advanced filtering, pagination, and large dataset support",
            "audit_coverage": "100% comprehensive validation of all extracted values"
        }
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy", 
        "service": "veritas-comprehensive-validation",
        "ai_model": "gemini-2.5-pro",
        "ai_enabled": enhanced_gemini_service.ai_enabled,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

app.include_router(excel_router, prefix="/api/excel", tags=["excel"])

# Authentication endpoints
@app.post("/api/auth/login", response_model=LoginResponse)
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Enhanced authentication with detailed logging"""
    logger.info(f"Login attempt for user: {request.username}")
    
    user = db.query(User).filter(User.username == request.username).first()
    if not user or not verify_password(request.password, user.hashed_password):
        logger.warning(f"Failed login attempt for user: {request.username}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    
    user.last_login = datetime.now(timezone.utc)
    db.commit()
    
    access_token = create_access_token(
        data={"sub": user.user_id, "username": user.username, "role": user.role}
    )
    
    logger.info(f"Successful login for user: {request.username}")
    
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user={
            "user_id": user.user_id,
            "username": user.username,
            "email": user.email,
            "role": user.role
        }
    )

@app.get("/api/auth/validate")
async def validate_token(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    """Validate JWT token and return user info"""
    payload = verify_token(credentials)
    username = payload.get("username")
    
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {"username": user.username, "email": user.email, "role": user.role}

# File Upload
@app.post("/api/upload/documents")
async def upload_documents_enhanced(
    files: List[UploadFile] = File(...), 
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Upload documents into a single UPLOAD_DIR without deleting previous files."""
    logger.info(f"Comprehensive upload started by user: {current_user.username}")

    # Make sure the upload dir exists (no-op if it already does)
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    # Validate files
    pdf_files = [f for f in files if f.content_type == "application/pdf"]
    excel_files = [f for f in files if f.content_type in [
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel"
    ]]

    if len(pdf_files) != 1:
        raise HTTPException(status_code=400, detail="Exactly one PDF required")
    if len(excel_files) == 0:
        raise HTTPException(status_code=400, detail="At least one Excel file required")

    # Create session (no per-session folder)
    session_id = str(uuid.uuid4())
    upload_session = EnhancedUploadSession(
        session_id=session_id,
        user_id=current_user.user_id,
        total_files=len(files)
    )
    db.add(upload_session)

    uploaded_documents: List[Dict[str, Any]] = []
    total_size = 0

    for file in files:
        file_id = str(uuid.uuid4())
        file_extension = os.path.splitext(file.filename)[1]
        unique_filename = f"{file_id}{file_extension}"
        file_path = os.path.join(UPLOAD_DIR, unique_filename)

        # Extra guard: in the extremely rare case of a collision, regenerate the name
        while os.path.exists(file_path):
            file_id = str(uuid.uuid4())
            unique_filename = f"{file_id}{file_extension}"
            file_path = os.path.join(UPLOAD_DIR, unique_filename)

        # Save the file (previous uploads remain untouched)
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        file_size = os.path.getsize(file_path)
        total_size += file_size

        # Persist document metadata
        document = Document(
            file_id=file_id,
            filename=file.filename,
            file_path=file_path,
            content_type=file.content_type,
            file_size=file_size,
            document_type="pdf" if file.content_type == "application/pdf" else "excel",
            session_id=session_id,
            user_id=current_user.user_id,
            processing_status="uploaded"
        )
        db.add(document)

        uploaded_documents.append({
            "id": document.file_id,
            "filename": document.filename,
            "file_size": file_size,
            "content_type": document.content_type,
            "document_type": document.document_type,
            "processing_status": document.processing_status
        })

        # Update session pointers
        if document.document_type == "pdf":
            upload_session.pdf_document_id = file_id
        else:
            excel_ids = upload_session.excel_document_ids or []
            excel_ids.append(file_id)
            upload_session.excel_document_ids = excel_ids

    upload_session.total_size = total_size
    upload_session.status = "completed"
    db.commit()
    logger.info(f"✓ Status committed: completed")

    logger.info(f"Upload completed: {len(uploaded_documents)} files, session: {session_id}")

    return {
        "session_id": session_id,
        "documents": uploaded_documents,
        "total_files": len(uploaded_documents),
        "total_size": total_size,
        "uploaded_by": current_user.username,
        "approach": "comprehensive_direct_validation",
        "extraction_mode": "comprehensive_no_limits",
        "message": f"Successfully uploaded {len(uploaded_documents)} files for comprehensive analysis (no previous files deleted)."
    }

async def process_comprehensive_in_background(session_id: str):
    """Background task to process documents comprehensively and update database"""
    from app.database import SessionLocal
    db = SessionLocal()

    try:
        start_time = datetime.now(timezone.utc)
        logger.info(f"Background comprehensive processing started for: {session_id}")

        session = db.query(EnhancedUploadSession).filter(
            EnhancedUploadSession.session_id == session_id
        ).first()

        if not session:
            logger.error(f"Session not found: {session_id}")
            return

        # Get documents
        pdf_doc = db.query(Document).filter(
            Document.file_id == session.pdf_document_id
        ).first()

        excel_docs = db.query(Document).filter(
            Document.file_id.in_(session.excel_document_ids or [])
        ).all()

        if not pdf_doc or not excel_docs:
            session.processing_status = "failed"
            session.processing_message = "Documents not found"
            db.commit()
            logger.info(f"✓ Status committed: processing")
            return

        # Update status to processing
        session.processing_status = "processing"
        session.processing_message = "Initializing document processing..."
        session.processing_start_date = start_time
        db.commit()
        logger.info(f"✓ Status committed: processing")
        # Process PDF with comprehensive extraction
        logger.info(f"COMPREHENSIVE PDF processing: {pdf_doc.filename}")
        pdf_doc.processing_status = "processing"
        session.processing_message = f"Extracting data from PDF: {pdf_doc.filename}"
        db.commit()
        logger.info(f"✓ Status committed: processing")

        # Pass db session to PDF extraction for status updates
        pdf_analysis = await enhanced_gemini_service.extract_comprehensive_pdf_data(
            pdf_doc.file_path,
            db_session=db,
            session_id=session_id
        )

        pdf_doc.comprehensive_analysis = pdf_analysis
        pdf_doc.processing_status = "processed"
        pdf_doc.processed_date = datetime.now(timezone.utc)
        session.processing_message = "PDF extraction completed"
        db.commit()
        logger.info(f"✓ Status committed: processing")
        
        # Process ALL Excel files with COMPREHENSIVE extraction (NO LIMITS)
        all_excel_values = []
        excel_analyses = {}
        comprehensive_statistics = {
            "total_excel_files": len(excel_docs),
            "files_processed": 0,
            "total_excel_values_extracted": 0,
            "processing_errors": 0,
            "extraction_start_time": start_time.isoformat()
        }

        for excel_doc in excel_docs:
            logger.info(f"COMPREHENSIVE Excel processing: {excel_doc.filename}")
            excel_doc.processing_status = "processing"
            session.processing_message = f"Extracting data from Excel: {excel_doc.filename}"
            db.commit()
            logger.info(f"✓ Status committed: processing")

            try:
                # Use the NEW comprehensive Excel extraction with status updates
                excel_analysis = await enhanced_gemini_service.analyze_excel_comprehensive(
                    excel_doc.file_path,
                    db_session=db,
                    session_id=session_id
                )

                excel_doc.comprehensive_analysis = excel_analysis
                excel_doc.processing_status = "processed"
                excel_doc.processed_date = datetime.now(timezone.utc)

                excel_analyses[excel_doc.file_id] = excel_analysis
                total_excel_values = excel_analysis.get("potential_sources", [])
                all_excel_values = total_excel_values
                comprehensive_statistics["files_processed"] += 1

            except Exception as excel_error:
                logger.error(f"Error processing Excel file {excel_doc.filename}: {excel_error}")
                excel_doc.processing_status = "failed_partial"
                comprehensive_statistics["processing_errors"] += 1
                session.processing_message = f"Error processing {excel_doc.filename}: {str(excel_error)}"
                db.commit()
                logger.info(f"✓ Status committed: processing")
                # Continue with other files instead of failing completely
                continue
        
        # Calculate processing performance
        end_time = datetime.now(timezone.utc)
        processing_duration = (end_time - start_time).total_seconds()

        comprehensive_statistics.update({
            "extraction_end_time": end_time.isoformat(),
            "processing_duration_seconds": processing_duration,
            "excel_values_per_second": comprehensive_statistics["total_excel_values_extracted"] / max(processing_duration, 1),
            "average_values_per_file": comprehensive_statistics["total_excel_values_extracted"] / max(comprehensive_statistics["files_processed"], 1)
        })

        # Store COMPREHENSIVE extraction results
        session.extraction_results = {
            "pdf_analysis": pdf_analysis,
            "excel_analyses": excel_analyses,
            "all_pdf_values": pdf_analysis.get('all_extracted_values', []),
            "all_excel_values": all_excel_values,  # ALL VALUES - NO LIMITS
            "extraction_timestamp": datetime.now(timezone.utc).isoformat(),
            "approach": "comprehensive_no_limits",
            "comprehensive_statistics": comprehensive_statistics
        }

        # Store comprehensive statistics
        session.comprehensive_statistics = comprehensive_statistics
        session.extraction_performance = {
            "processing_duration_seconds": processing_duration,
            "total_values_extracted": len(pdf_analysis.get('all_extracted_values', [])) + all_excel_values,
            "values_per_second": (len(pdf_analysis.get('all_extracted_values', [])) + all_excel_values) / max(processing_duration, 1),
            "files_processed": len(excel_docs) + 1,
            "success_rate": (comprehensive_statistics["files_processed"] + 1) / (len(excel_docs) + 1) * 100
        }

        # Initialize validated values with ALL extracted values
        session.validated_pdf_values = pdf_analysis.get('all_extracted_values', [])
        session.validated_excel_values = all_excel_values  # ALL EXCEL VALUES

        # Update final status
        session.processing_status = "completed"
        session.processing_message = "Processing completed successfully"
        session.processing_completion_date = end_time

        db.commit()
        logger.info(f"✓ Status committed: processing")

        pdf_count = len(pdf_analysis.get('all_extracted_values', []))
        excel_count = total_excel_values
        total_values = pdf_count + excel_count

        logger.info(f"COMPREHENSIVE processing completed for session: {session_id}")
        logger.info(f"COMPREHENSIVE results: {pdf_count} PDF values + {excel_count} Excel values = {total_values} total values")
        logger.info(f"Processing performance: {processing_duration:.2f}s, {comprehensive_statistics.get('values_per_second', 0):.2f} values/sec")

    except Exception as e:
        logger.error(f"Comprehensive processing failed for session {session_id}: {e}")

        try:
            session = db.query(EnhancedUploadSession).filter(
                EnhancedUploadSession.session_id == session_id
            ).first()
            if session:
                session.processing_status = "failed"
                session.processing_message = f"Processing failed: {str(e)}"
                db.commit()
                logger.info(f"✓ Status committed: processing")
        except Exception as db_error:
            logger.error(f"Failed to update session status: {db_error}")
    finally:
        db.close()


# ENHANCED Document Processing with Comprehensive Extraction
@app.post("/api/process/comprehensive/{session_id}")
async def process_documents_comprehensive(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """COMPREHENSIVE document processing with no artificial limits - Returns immediately and processes in background"""
    logger.info(f"Starting COMPREHENSIVE processing for session: {session_id}")

    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Get documents
    pdf_doc = db.query(Document).filter(
        Document.file_id == session.pdf_document_id
    ).first()

    excel_docs = db.query(Document).filter(
        Document.file_id.in_(session.excel_document_ids or [])
    ).all()

    if not pdf_doc:
        raise HTTPException(status_code=400, detail="PDF document not found")

    if not excel_docs:
        raise HTTPException(status_code=400, detail="Excel documents not found")

    try:
        # Initialize processing status
        session.processing_status = "pending"
        session.processing_message = "Processing queued..."
        session.processing_start_date = datetime.now(timezone.utc)
        db.commit()
        logger.info(f"✓ Status committed: processing")

        logger.info(f"Processing session queued: {session_id}")

        # Start background processing
        asyncio.create_task(process_comprehensive_in_background(session_id))

        # Return immediately with session ID
        return {
            "status": "processing_started",
            "session_id": session_id
        }

    except Exception as e:
        logger.error(f"Failed to start comprehensive processing: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start processing: {str(e)}")


# Processing Status (for polling)
@app.get("/api/process/status/{session_id}")
async def get_processing_status(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current status of document processing (for polling)"""
    # Expire all cached objects to force fresh read from database
    db.expire_all()

    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Refresh the session object to get the latest data from the database
    db.refresh(session)

    return {
        "session_id": session.session_id,
        "processing_status": session.processing_status,
        "processing_message": session.processing_message,
        "pages_completed": session.pages_completed,  # Use this for progress bar (monotonically increasing)
        "current_page": session.current_page,  # Deprecated: kept for backwards compatibility
        "total_pages": session.total_pages,
        "pdf_values_extracted": session.pdf_values_extracted,
        "excel_embeddings_created": session.excel_embeddings_created,
        "total_excel_cells": session.total_excel_cells,
        "processing_start_date": session.processing_start_date.isoformat() if session.processing_start_date else None,
        "processing_completion_date": session.processing_completion_date.isoformat() if session.processing_completion_date else None,
        "extraction_results": session.extraction_results if session.processing_status == "completed" else None
    }


# Direct Validation Endpoints
@app.get("/api/validation/data/{session_id}")
async def get_validation_data(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get comprehensive validation data for direct value validation"""
    logger.info(f"Loading validation data for session: {session_id}")
    
    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    if not session.extraction_results:
        raise HTTPException(status_code=404, detail="No extraction results available")
    
    try:
        # Get PDF document
        pdf_doc = db.query(Document).filter(
            Document.file_id == session.pdf_document_id
        ).first()
        
        if not pdf_doc:
            raise HTTPException(status_code=404, detail="PDF document not found")
        
        # Get Excel documents - CRITICAL: Get file_id for Excel viewer
        excel_docs = db.query(Document).filter(
            Document.file_id.in_(session.excel_document_ids or [])
        ).all()
        
        # Use first Excel file's ID for the viewer
        excel_file_id = None
        if excel_docs:
            excel_file_id = excel_docs[0].file_id  # This is the UUID file_id
            logger.info(f"Excel file ID for viewer: {excel_file_id}")
        
        # Generate document preview
        document_preview = await generate_document_preview(pdf_doc.file_path)
        
        # Get extraction results
        extraction_results = session.extraction_results
        pdf_values = session.validated_pdf_values or extraction_results.get("all_pdf_values", [])
        excel_values = session.validated_excel_values or extraction_results.get("all_excel_values", [])
        
        # Prepare validation data - ADD excel_file_id and excel_documents
        validation_data = {
            "session_id": session_id,
            "approach": "comprehensive_direct_value_validation",
            "document_preview": document_preview,
            "pdf_values": pdf_values,
            "excel_values": excel_values,
            "excel_file_id": excel_file_id,  # ← ADD THIS LINE
            "excel_documents": [              # ← ADD THIS BLOCK
                {
                    "file_id": doc.file_id,
                    "filename": doc.filename,
                    "file_path": doc.file_path
                }
                for doc in excel_docs
            ],
            "validation_statistics": {
                "total_pdf_values": len(pdf_values),
                "total_excel_values": excel_values,
                "total_pages": document_preview.get("total_pages", 0),
            },
            "validation_features": {
                "edit_pdf_values": True,
                "edit_excel_values": True,
                "coordinate_based_highlighting": True,
                "excel_viewer_enabled": excel_file_id is not None  # ← ADD THIS
            }
        }
        
        session.validation_data = validation_data
        db.commit()
        
        logger.info(f"Validation data prepared: {len(pdf_values)} PDF values, {excel_values} Excel values")
        logger.info(f"Excel viewer enabled: {excel_file_id is not None}")  # ← ADD THIS
        
        return validation_data
        
    except Exception as e:
        logger.error(f"Failed to prepare validation data: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to prepare validation data: {str(e)}")

# Document preview generation
async def generate_document_preview(pdf_path: str) -> Dict[str, Any]:
    """Generate document preview with page images for validation UI"""
    try:
        import fitz  # PyMuPDF
        
        doc = fitz.open(pdf_path)
        pages = []
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            
            # Generate high-quality image for preview
            mat = fitz.Matrix(2.0, 2.0)  # 2x zoom for good quality
            pix = page.get_pixmap(matrix=mat)
            img_data = pix.tobytes("png")
            
            # Convert to base64 for frontend
            img_base64 = base64.b64encode(img_data).decode('utf-8')
            
            pages.append({
                "page_number": page_num + 1,
                "image_data": img_base64,
                "width": pix.width,
                "height": pix.height,
                "format": "png"
            })
        
        doc.close()
        
        return {
            "total_pages": len(pages),
            "pages": pages,
            "preview_quality": "high",
            "coordinate_system": "normalized"
        }
        
    except Exception as e:
        logger.error(f"Document preview generation failed: {e}")
        return {
            "total_pages": 0,
            "pages": [],
            "error": str(e)
        }


async def process_audit_in_background(audit_session_id: str, pdf_values: list, excel_values, audit_metadata: dict):
    """Background task to process audit and update database"""
    from app.database import SessionLocal
    db = SessionLocal()

    try:
        logger.info(f"Background audit processing started for: {audit_session_id}")

        audit_session = db.query(DirectAuditSession).filter(
            DirectAuditSession.audit_session_id == audit_session_id
        ).first()

        if not audit_session:
            logger.error(f"Audit session not found: {audit_session_id}")
            return

        # Update status to processing
        audit_session.status = "processing"
        audit_session.processing_message = "Initializing audit process..."
        db.commit()

        start_time = datetime.now(timezone.utc)

        # Calculate batches
        batch_size = 10
        total_batches = math.ceil(len(pdf_values) / batch_size)

        audit_session.total_batches = total_batches
        audit_session.current_batch = 0
        db.commit()

        # Use enhanced Gemini service for comprehensive direct audit with progress updates
        audit_results = await enhanced_gemini_service.run_direct_comprehensive_audit(
            pdf_json_data=pdf_values,
            batch_size=batch_size,
            db_session=db,
            audit_session_id=audit_session_id
        )

        end_time = datetime.now(timezone.utc)
        audit_duration = (end_time - start_time).total_seconds()

        # Prepare audit results with metadata
        enhanced_audit_results = {
            **audit_results,
            "audit_metadata": {
                **audit_metadata,
                "completion_timestamp": end_time.isoformat(),
                "audit_duration_seconds": audit_duration,
                "values_per_second": len(pdf_values) / max(audit_duration, 1),
                "excel_comparison_scope": "comprehensive_all_sources",
                "limitations_removed": [
                    "excel_extraction_limits",
                    "mapping_bottlenecks",
                    "artificial_cell_limits",
                    "sheet_count_restrictions"
                ]
            }
        }

        # Save results
        audit_session.audit_results = enhanced_audit_results
        audit_session.status = "completed"
        audit_session.completion_date = datetime.now(timezone.utc)
        audit_session.processing_message = "Audit completed successfully"

        if audit_session.comprehensive_audit_metadata:
            audit_session.comprehensive_audit_metadata.update({
                "completion_timestamp": end_time.isoformat(),
                "audit_duration_seconds": audit_duration
            })

        db.commit()

        summary = audit_results.get("summary", {})
        matched = summary.get("matched", 0)
        total_audited = summary.get("total", len(pdf_values))

        logger.info(f"Background audit completed: {audit_session_id}")
        logger.info(f"Results: {matched}/{total_audited} values matched")
        logger.info(f"Performance: {audit_duration:.2f}s, {len(pdf_values) / max(audit_duration, 1):.2f} values/sec")

    except Exception as e:
        logger.error(f"Background audit failed for {audit_session_id}: {e}")
        try:
            audit_session = db.query(DirectAuditSession).filter(
                DirectAuditSession.audit_session_id == audit_session_id
            ).first()
            if audit_session:
                audit_session.status = "failed"
                audit_session.processing_message = f"Audit failed: {str(e)}"
                db.commit()
        except Exception as db_error:
            logger.error(f"Failed to update audit session status: {db_error}")
    finally:
        db.close()


# Comprehensive Direct Audit
@app.post("/api/validation/start-direct-audit/{session_id}")
async def start_direct_audit(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Start direct comprehensive audit of ALL PDF vs ALL Excel values - Returns immediately"""
    logger.info(f"Starting COMPREHENSIVE direct audit for session: {session_id}")

    session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Get validated values
    pdf_values = session.validated_pdf_values or []
    excel_values = session.validated_excel_values or []

    if len(pdf_values) == 0:
        raise HTTPException(status_code=400, detail="No PDF values available for audit")

    try:
        # Create direct audit session
        audit_session_id = str(uuid.uuid4())

        # Add comprehensive audit metadata
        audit_metadata = {
            "audit_type": "comprehensive_direct_validation",
            "ai_model": "gemini-2.5-pro-comprehensive",
            "pdf_values_count": len(pdf_values),
            "excel_values_count": excel_values,
            "total_values_to_audit": len(pdf_values),
            "total_excel_sources_available": excel_values,
            "extraction_approach": "comprehensive_no_limits",
            "coverage_percentage": 100.0,
            "initiated_by": current_user.username,
            "start_timestamp": datetime.now(timezone.utc).isoformat()
        }

        audit_session = DirectAuditSession(
            audit_session_id=audit_session_id,
            upload_session_id=session_id,
            user_id=current_user.user_id,
            validated_pdf_values=pdf_values,
            validated_excel_values=excel_values,
            status="pending",
            comprehensive_audit_metadata=audit_metadata,
            processing_message="Audit queued for processing..."
        )

        db.add(audit_session)
        db.commit()

        logger.info(f"Audit session created: {audit_session_id}")
        logger.info(f"Queuing audit for {len(pdf_values)} PDF values against {excel_values} Excel values")

        # Start background processing
        asyncio.create_task(process_audit_in_background(
            audit_session_id,
            pdf_values,
            excel_values,
            audit_metadata
        ))

        # Return immediately with audit session ID
        return {
            "status": "audit_started",
            "session_id": session_id,
            "audit_session_id": audit_session_id
        }

    except Exception as e:
        logger.error(f"Failed to start comprehensive direct audit: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start audit: {str(e)}")


# Audit Status (for polling)
@app.get("/api/audit/status/{audit_session_id}")
async def get_audit_status(
    audit_session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current status of audit processing (for polling)"""
    audit_session = db.query(DirectAuditSession).filter(
        DirectAuditSession.audit_session_id == audit_session_id,
        DirectAuditSession.user_id == current_user.user_id
    ).first()

    if not audit_session:
        raise HTTPException(status_code=404, detail="Audit session not found")

    return {
        "audit_session_id": audit_session.audit_session_id,
        "status": audit_session.status,
        "current_batch": audit_session.current_batch,
        "total_batches": audit_session.total_batches,
        "processing_message": audit_session.processing_message,
        "audit_results": audit_session.audit_results if audit_session.status == "completed" else None,
        "completion_date": audit_session.completion_date.isoformat() if audit_session.completion_date else None
    }


# Audit Results
@app.get("/api/audit/results/{audit_session_id}")
async def get_direct_audit_results(
    audit_session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get comprehensive direct audit results"""
    audit_session = db.query(DirectAuditSession).filter(
        DirectAuditSession.audit_session_id == audit_session_id,
        DirectAuditSession.user_id == current_user.user_id
    ).first()

    if not audit_session:
        raise HTTPException(status_code=404, detail="Audit session not found")

    # Get the upload session to retrieve Excel file information
    upload_session = db.query(EnhancedUploadSession).filter(
        EnhancedUploadSession.session_id == audit_session.upload_session_id,
        EnhancedUploadSession.user_id == current_user.user_id
    ).first()

    # Get Excel documents for the viewer
    excel_file_id = None
    excel_documents = []
    if upload_session and upload_session.excel_document_ids:
        excel_docs = db.query(Document).filter(
            Document.file_id.in_(upload_session.excel_document_ids)
        ).all()

        if excel_docs:
            excel_file_id = excel_docs[0].file_id  # Use first Excel file for viewer
            excel_documents = [
                {
                    "file_id": doc.file_id,
                    "filename": doc.filename,
                    "file_path": doc.file_path
                }
                for doc in excel_docs
            ]

    return {
        "audit_session_id": audit_session.audit_session_id,
        "upload_session_id": audit_session.upload_session_id,
        "status": audit_session.status,
        "approach": "comprehensive_direct_validation",
        "ai_model": "gemini-2.5-pro",
        "created_date": audit_session.created_date.isoformat(),
        "completion_date": audit_session.completion_date.isoformat() if audit_session.completion_date else None,
        "validated_pdf_values": audit_session.validated_pdf_values,
        "validated_excel_values": audit_session.validated_excel_values,
        "audit_results": audit_session.audit_results,
        "comprehensive_audit_metadata": audit_session.comprehensive_audit_metadata,
        "excel_file_id": excel_file_id,
        "excel_documents": excel_documents
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8008, reload=True)