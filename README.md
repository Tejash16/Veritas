# Veritas AI Auditor

<div align="center">

**Enterprise-Grade AI-Powered Document Validation System**

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.3+-61DAFB.svg)](https://react.dev/)
[![License](https://img.shields.io/badge/License-Enterprise-red.svg)](LICENSE)

[Features](#features) • [Installation](#installation) • [Usage](#usage) • [Documentation](#documentation)

</div>

---

## 📋 Overview

Veritas AI Auditor is an enterprise-grade AI-powered document validation system that automatically validates business PDF presentations against source Excel spreadsheets. Powered by Google Gemini 2.5 Pro, it intelligently extracts, maps, and validates data to ensure accuracy and compliance in business documents.

### Key Highlights

- 🤖 **AI-Powered Intelligence**: Leverages Google Gemini 2.5 Pro for advanced document understanding
- 🎯 **High Accuracy**: Context-aware validation with fuzzy matching algorithms
- 🚀 **Fast Processing**: Optimized pipeline for large document sets
- 🔒 **Enterprise Security**: JWT authentication, file validation, and secure storage
- 📊 **Comprehensive Reporting**: Interactive dashboards and detailed audit reports
- 📈 **Analytics & Monitoring**: Built-in metrics tracking and performance monitoring

---

## ✨ Features

### Core Capabilities

- **AI-Powered Data Extraction**
  - Intelligent extraction from PDF presentations and Excel spreadsheets
  - Context-aware data understanding with Google Gemini 2.5 Pro
  - Support for complex layouts and multi-page documents

- **Intelligent Mapping & Validation**
  - Automatic mapping suggestions between PDF and Excel data
  - Fuzzy matching algorithms for handling variations
  - Interactive confirmation interface for user review

- **Comprehensive Auditing**
  - Detailed discrepancy analysis with root cause identification
  - Context-aware validation rules
  - Confidence scoring for each validation

- **Multi-Format Reporting**
  - Interactive dashboards with Chart.js visualizations
  - Annotated Excel exports with highlighted discrepancies
  - Executive summary reports with key metrics

- **Enterprise Features**
  - JWT-based authentication and authorization
  - Secure file upload and storage
  - Role-based access control
  - Audit trail and logging

- **Usage Analytics**
  - Real-time performance monitoring
  - AI token usage and cost tracking
  - Error rate analysis
  - Prometheus metrics integration

---

## 🏗️ System Architecture

### Processing Pipeline

```
┌─────────────────────────────────────────────────────────────────────┐
│                         USER UPLOADS FILES                          │
│                    (1 PDF + 1+ Excel files)                         │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                   COMPREHENSIVE EXTRACTION                          │
├─────────────────────────────────────────────────────────────────────┤
│  PDF Analysis (Gemini 2.5 Pro)  │  Excel Analysis (FAISS)          │
│  - Extract all text values      │  - Extract all cell values        │
│  - Capture coordinates          │  - Build vector embeddings        │
│  - Multi-page support           │  - Create semantic index          │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    INTERACTIVE VALIDATION UI                        │
│  - User reviews extracted values                                    │
│  - Filter, search, and confirm values                              │
│  - PDF preview with highlighting                                    │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                       DIRECT AUDIT ENGINE                           │
├─────────────────────────────────────────────────────────────────────┤
│  1. FAISS Vector Search     │  2. Gemini 2.5 Pro Validation       │
│     - Semantic matching     │     - Context-aware validation       │
│     - Find similar values   │     - Explain discrepancies         │
│     - Top candidates        │     - Categorize results            │
└────────────────────────────┬────────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        AUDIT RESULTS                                │
│  ✓ Matched      ✗ Mismatched      ⚠ Formatting Errors             │
│  ? Unverifiable                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### Key Technologies

- **Google Gemini 2.5 Pro**: Multi-modal AI for document understanding and validation
- **FAISS (Facebook AI Similarity Search)**: Vector database for semantic search at scale
- **FastAPI**: High-performance async Python web framework
- **React + Tailwind**: Modern, responsive UI with utility-first CSS
- **SQLAlchemy**: Robust ORM for database operations
- **PyMuPDF (fitz)**: Fast, accurate PDF text extraction with coordinates

### Database Schema

The system uses **four core SQLAlchemy models**:

1. **Document**: Stores uploaded file metadata (PDF/Excel)
2. **EnhancedUploadSession**: Tracks multi-file upload sessions with extraction results
3. **User**: Manages authentication and authorization
4. **DirectAuditSession**: Records audit operations and comprehensive results

All structured data (extraction results, audit findings) stored as **JSON columns** for flexibility.

---

## 🛠️ Technology Stack

### Backend

| Technology | Purpose |
|------------|---------|
| **FastAPI** | High-performance async web framework |
| **Python 3.9+** | Core programming language |
| **SQLAlchemy** | ORM for database operations |
| **SQLite/PostgreSQL** | Database (SQLite for dev, PostgreSQL for prod) |
| **Google Gemini 2.5 Pro** | AI-powered document analysis |
| **PyMuPDF (fitz)** | PDF processing and text extraction |
| **openpyxl** | Excel file processing |
| **Structlog** | Structured logging |
| **JWT** | Authentication and authorization |

### Frontend

| Technology | Purpose |
|------------|---------|
| **React 18.3** | UI framework |
| **Vite 7.x** | Build tool and dev server |
| **Tailwind CSS 3.4** | Utility-first CSS framework |
| **React Router 7.x** | Client-side routing |
| **Axios** | HTTP client for API communication |
| **Chart.js** | Data visualization |
| **React Hot Toast** | Toast notifications |
| **Lucide React** | Icon library |
| **React Dropzone** | File upload with drag & drop |

### DevOps & Tools

- **Docker** - Containerization
- **ESLint** - Code linting
- **Prometheus** - Metrics and monitoring
- **Git** - Version control

---

## 🚀 Getting Started

### Prerequisites

Before you begin, ensure you have the following installed:

- **Python 3.9 or higher** - [Download](https://www.python.org/downloads/)
- **Node.js 16 or higher** - [Download](https://nodejs.org/)
- **npm** - Comes with Node.js
- **Google AI Studio API Key** - [Get API Key](https://ai.google.dev/)

### Installation

#### 1. Clone the Repository

```bash
git clone https://github.com/Orbicle-Labs/Veritas.git
cd veritas-dev
```

#### 2. Backend Setup

```bash
# Navigate to backend directory
cd backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create .env file
copy .env.example .env  # Windows
# cp .env.example .env  # macOS/Linux

# Edit .env and add your configuration
```

#### 3. Frontend Setup

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install
```

#### 4. Environment Configuration

Create a `.env` file in the `backend` directory with the following variables:

```env
# Application Settings
SECRET_KEY=your-secret-key-here
DATABASE_URL=sqlite:///./veritas.db

# Google Gemini API
GEMINI_API_KEY=your-gemini-api-key-here

# File Storage
UPLOAD_DIR=./uploads

# CORS Settings
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

# Optional: Production Settings
# DATABASE_URL=postgresql://user:password@localhost/veritas
# ENVIRONMENT=production
```

---

## 💻 Usage

### Starting the Development Servers

#### Option 1: Using Scripts (Windows)

#### Option 2: Manual Start

**Backend:**
```bash
cd backend
uvicorn app.main:app --reload --port 8008
```

**Frontend:**
```bash
cd frontend
npm run start
```

### Accessing the Application

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:8008
- **API Documentation**: http://localhost:8008/docs
- **Prometheus Metrics**: http://localhost:8001/metrics

### Basic Workflow

1. **Login/Authentication**
   - Navigate to http://localhost:5173
   - Login with default credentials:
     - Username: `demo` / Password: `demo123`
     - Or: `admin` / `admin123`
     - Or: `auditor` / `auditor123`
   - JWT token stored in localStorage for subsequent requests

2. **Upload Documents**
   - Navigate to the Upload page
   - Upload **one PDF presentation** (your presentation to validate)
   - Upload **one or more Excel files** (source data for validation)
   - Drag & drop or click to select files
   - Click "Upload & Process" to start

3. **Comprehensive Processing**
   - System extracts all values from PDF using Gemini 2.5 Pro
   - System extracts all cells from Excel files
   - FAISS vector database built for semantic search
   - Processing takes 1-3 minutes depending on file sizes

4. **Interactive Validation Review**
   - Review all extracted PDF values
   - Filter by status, page, or search keywords
   - PDF preview with coordinate-based highlighting
   - Excel viewer shows source data
   - Confirm values to include in audit

5. **Run Direct Audit**
   - Click "Start Audit" with confirmed values
   - System matches PDF values against Excel data using FAISS
   - Gemini 2.5 Pro performs final validation
   - Results categorized: Matched, Mismatched, Formatting Errors, Unverifiable

6. **Analyze Results**
   - View comprehensive audit dashboard
   - Pie charts show validation statistics
   - Review detailed discrepancy list
   - Filter by validation status
   - Export results for reporting

---

## 📁 Project Structure

```
veritas-dev/
├── backend/                    # Backend FastAPI application
│   ├── app/
│   │   ├── api/               # API route handlers
│   │   │   ├── __init__.py
│   │   │   └── excel.py       # Excel viewer endpoints (tile-based fetching)
│   │   ├── services/          # Business logic layer
│   │   │   ├── __init__.py
│   │   │   ├── enhanced_ai_service.py  # Main AI orchestration (Gemini 2.5 Pro)
│   │   │   └── audit/                  # Specialized audit modules
│   │   │       ├── __init__.py
│   │   │       ├── excel_analysis.py   # Excel extraction + FAISS vector DB
│   │   │       ├── fuzzy_matching.py   # Fuzzy matching algorithms
│   │   │       └── pdf_analysis.py     # PDF extraction with Gemini AI
│   │   ├── database.py        # SQLAlchemy models + session management
│   │   │                      # Contains: Document, EnhancedUploadSession, User, DirectAuditSession
│   │   └── main.py            # FastAPI entry point (all API routes defined here)
│   ├── uploads/               # Uploaded files storage (gitignored)
│   ├── faiss_db/              # FAISS vector database for semantic search
│   ├── requirements.txt       # Python dependencies
│   └── .env                   # Environment variables (gitignored)
│
├── frontend/                  # Frontend React application
│   ├── src/
│   │   ├── components/
│   │   │   ├── Common/        # Shared components
│   │   │   │   ├── ErrorBoundary.jsx
│   │   │   │   ├── Header.jsx
│   │   │   │   ├── LoadingSpinner.jsx
│   │   │   │   └── LoginForm.jsx
│   │   │   ├── Dashboard/     # Dashboard components
│   │   │   │   ├── AuditDashboard.jsx
│   │   │   │   ├── DiscrepancyList.jsx
│   │   │   │   └── Preview.jsx
│   │   │   ├── Upload/        # File upload components
│   │   │   │   └── EnhancedFileUpload.jsx
│   │   │   ├── Validation/    # Validation UI
│   │   │   │   └── InteractiveValidation.jsx
│   │   │   └── Viewer/        # Document viewers
│   │   │       └── ExcelViewer.jsx
│   │   ├── services/          # API service layer
│   │   │   ├── api.js         # API client
│   │   │   └── auth.js        # Authentication service
│   │   ├── hooks/             # Custom React hooks
│   │   │   └── useExcelTiles.js
│   │   ├── App.jsx            # Main application component
│   │   ├── index.css          # Global styles
│   │   └── main.jsx           # Application entry point
│   ├── public/                # Static assets
│   ├── package.json           # Node dependencies
│   ├── vite.config.js         # Vite configuration
│   ├── tailwind.config.js     # Tailwind CSS configuration
│   ├── postcss.config.js      # PostCSS configuration
│   └── eslint.config.js       # ESLint configuration
│
├── scripts/                   # Utility scripts
│   ├── setup.bat             # Setup script
│   ├── run-dev.bat           # Development server script
│   └── build.bat             # Build script
│
├── .gitignore                # Git ignore rules
├── CLAUDE.md                 # Project guidelines
├── README.md                 # This file
└── docker-compose.yml        # Docker Compose configuration
```

---

## 📖 Documentation

### API Documentation

When running the development server, comprehensive API documentation is automatically generated and available at:

- **Swagger UI**: http://localhost:8008/docs
- **ReDoc**: http://localhost:8008/redoc

### Key API Endpoints

#### Authentication & Health
| Endpoint | Method | Description | Auth Required |
|----------|--------|-------------|---------------|
| `/api/auth/login` | POST | User authentication (returns JWT token) | No |
| `/api/auth/validate` | GET | Validate JWT token | Yes |
| `/` | GET | Root endpoint with system information | No |
| `/health` | GET | Health check endpoint | No |

#### Document Upload & Processing
| Endpoint | Method | Description | Auth Required |
|----------|--------|-------------|---------------|
| `/api/upload/documents` | POST | Upload 1 PDF + 1+ Excel files | Yes |
| `/api/process/comprehensive/{session_id}` | POST | Extract data from uploaded documents | Yes |

#### Validation & Audit
| Endpoint | Method | Description | Auth Required |
|----------|--------|-------------|---------------|
| `/api/validation/data/{session_id}` | GET | Get validation UI data (PDF/Excel values, previews) | Yes |
| `/api/validation/start-direct-audit/{session_id}` | POST | Start comprehensive audit process | Yes |
| `/api/audit/results/{audit_session_id}` | GET | Get complete audit results | Yes |

#### Excel Viewer
| Endpoint | Method | Description | Auth Required |
|----------|--------|-------------|---------------|
| `/api/excel/meta` | GET | Get Excel file metadata (sheets, dimensions) | No |
| `/api/excel/page` | GET | Get Excel data tile/page (supports large files) | No |

**Note:** All endpoints returning JSON. See complete API documentation at http://localhost:8008/docs when running the server.

---

## ⚙️ Configuration

### Backend Configuration

The backend is configured via environment variables in the `.env` file:

```env
# Security
SECRET_KEY=your-secret-key-here         # JWT secret key
JWT_ALGORITHM=HS256                     # JWT algorithm
ACCESS_TOKEN_EXPIRE_MINUTES=30          # Token expiration

# Database
DATABASE_URL=sqlite:///./veritas.db     # Database connection string

# Google Gemini
GEMINI_API_KEY=your-api-key-here        # Gemini API key
GEMINI_MODEL=gemini-2.5-pro-preview-0409-2 # Model version

# File Upload
UPLOAD_DIR=./uploads                    # Upload directory
MAX_FILE_SIZE=50                        # Max file size in MB

# CORS
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

# Logging
LOG_LEVEL=INFO                          # Logging level
```

### Frontend Configuration

Frontend configuration is in `src/services/api.js`:

```javascript
const API_BASE_URL = 'http://localhost:8008';
```

---

## 🔒 Security Features

- **JWT Authentication**: Secure token-based authentication with HS256 algorithm
  - 24-hour token expiration
  - Tokens verified on all protected endpoints
  - HTTPBearer authentication scheme
- **Password Hashing**: Bcrypt password hashing with salt rounds
- **File Validation**:
  - File type validation (PDF, .xlsx, .xls only)
  - File size limits enforced
  - Secure filename generation using UUIDs
- **SQL Injection Prevention**: Parameterized queries via SQLAlchemy ORM
- **CORS Configuration**: Controlled cross-origin resource sharing
- **Input Sanitization**: All user inputs validated with Pydantic models
- **Secure File Storage**:
  - Files stored in `./uploads/` directory outside web root
  - Unique UUID-based filenames prevent conflicts
  - Files not directly accessible via web
- **Security Headers**: CORS and security headers properly configured

### Default User Accounts

The system comes with three pre-configured user accounts for testing:

| Username | Password | Role | Use Case |
|----------|----------|------|----------|
| `demo` | `demo123` | viewer | Basic demonstration and testing |
| `admin` | `admin123` | admin | Full administrative access |
| `auditor` | `auditor123` | auditor | Audit operations and validation |

**⚠️ IMPORTANT**: Change these default credentials before deploying to production!

---

## 📝 License

Enterprise License - Contact for commercial use

**Note**: This project is proprietary software. All rights reserved.

<div align="center">

**Built with ❤️ for enterprise document validation**

</div>
