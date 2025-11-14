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
npm run dev
```

### Accessing the Application

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:8008
- **API Documentation**: http://localhost:8008/docs
- **Prometheus Metrics**: http://localhost:8001/metrics

### Basic Workflow

1. **Login/Authentication**
   - Navigate to the login page
   - Enter your credentials (or register for a new account)

2. **Upload Documents**
   - Upload a PDF presentation
   - Upload the corresponding Excel source file
   - Drag & drop or click to select files

3. **Review Mappings**
   - Review AI-suggested data mappings
   - Confirm or adjust mappings as needed
   - Add manual mappings if required

4. **Run Validation**
   - Start the validation process
   - Monitor progress in real-time
   - View validation results

5. **Analyze Results**
   - Review discrepancy dashboard
   - Examine detailed validation reports
   - Download annotated Excel files
   - Generate executive summaries

---

## 📁 Project Structure

```
veritas-dev/
├── backend/                    # Backend FastAPI application
│   ├── app/
│   │   ├── api/               # API route handlers
│   │   │   ├── auth.py        # Authentication endpoints
│   │   │   ├── upload.py      # File upload endpoints
│   │   │   ├── audit.py       # Audit endpoints
│   │   │   └── excel.py       # Excel viewer endpoints
│   │   ├── services/          # Business logic layer
│   │   │   ├── ai_service.py           # AI document extraction
│   │   │   ├── enhanced_ai_service.py  # Enhanced AI features
│   │   │   ├── pdf_service.py          # PDF processing
│   │   │   ├── excel_service.py        # Excel processing
│   │   │   ├── audit_service.py        # Audit orchestration
│   │   │   └── audit/                  # Specialized audit modules
│   │   │       ├── excel_analysis.py   # Excel analysis
│   │   │       ├── fuzzy_matching.py   # Fuzzy matching
│   │   │       └── pdf_analysis.py     # PDF analysis
│   │   ├── models/            # Database models (SQLAlchemy)
│   │   │   └── document.py    # Document model
│   │   ├── utils/             # Utility functions
│   │   │   ├── security.py    # Security utilities (JWT, hashing)
│   │   │   └── metrics.py     # Performance metrics
│   │   ├── database/          # Database configuration
│   │   │   └── database.py    # DB connection setup
│   │   ├── config.py          # Application configuration
│   │   └── main.py            # FastAPI application entry point
│   ├── uploads/               # Uploaded files storage (gitignored)
│   ├── faiss_db/              # FAISS vector database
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

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/auth/login` | POST | User authentication |
| `/api/auth/register` | POST | User registration |
| `/api/upload/documents` | POST | Upload PDF and Excel files |
| `/api/audit/validate` | POST | Run validation audit |
| `/api/audit/results/{id}` | GET | Get audit results |
| `/api/excel/preview` | POST | Preview Excel data |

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

- **JWT Authentication**: Secure token-based authentication
- **Password Hashing**: Bcrypt password hashing with salt
- **File Validation**: File type and size validation on upload
- **SQL Injection Prevention**: Parameterized queries via SQLAlchemy ORM
- **CORS Configuration**: Controlled cross-origin resource sharing
- **Input Sanitization**: All user inputs are validated and sanitized
- **Secure File Storage**: Files stored outside web root with unique names
- **Rate Limiting**: API rate limiting to prevent abuse
- **Security Headers**: CORS, CSP, and other security headers configured

---

## 📝 License

Enterprise License - Contact for commercial use

**Note**: This project is proprietary software. All rights reserved.

<div align="center">

**Built with ❤️ for enterprise document validation**

</div>
