# Veritas AI Auditor - Project Context

## Project Overview

Veritas AI Auditor is an enterprise-grade AI-powered document validation system that automatically validates business PDF presentations against source Excel spreadsheets. The system uses Google Gemini 2.5 Pro for intelligent data extraction and validation.

## Technology Stack

### Backend
- **Framework**: FastAPI (Python 3.9+)
- **Database**: SQLAlchemy ORM with SQLite (dev) / PostgreSQL (prod)
- **AI Service**: Google Gemini 2.5 Pro for document analysis
- **Authentication**: JWT-based auth with HTTPBearer
- **Logging**: Structlog for structured logging
- **File Processing**: PyMuPDF (fitz), openpyxl for document parsing
- **Configuration**: python-decouple for environment management

### Frontend
- **Framework**: React 18.3.1
- **Build Tool**: Vite 7.x
- **Styling**: Tailwind CSS 3.4 (PRIMARY - Use Tailwind for ALL styling)
- **HTTP Client**: Axios 1.12.2
- **Routing**: React Router DOM 7.x
- **Notifications**: React Hot Toast
- **Charts**: Chart.js with react-chartjs-2
- **Icons**: Lucide React
- **Drag & Drop**: React Dropzone

**IMPORTANT**: This project uses Tailwind CSS exclusively for styling. Do NOT create CSS modules or separate CSS files. All styling should be done using Tailwind utility classes directly in JSX.

### Development Tools
- **Linting**: ESLint 9.x with React plugins
- **CSS Processing**: PostCSS with Autoprefixer
- **Package Management**: npm

## Project Structure

```
veritas-dev/
├── backend/
│   ├── app/
│   │   ├── api/              # API route handlers
│   │   │   ├── __init__.py
│   │   │   └── excel.py      # Excel viewer endpoints (tile-based data fetching)
│   │   ├── services/         # Business logic layer
│   │   │   ├── __init__.py
│   │   │   ├── enhanced_ai_service.py # Main AI orchestration service (Gemini integration)
│   │   │   └── audit/                 # Specialized audit modules
│   │   │       ├── __init__.py
│   │   │       ├── excel_analysis.py  # Excel extraction with FAISS vector DB
│   │   │       ├── fuzzy_matching.py  # Fuzzy string matching algorithms
│   │   │       └── pdf_analysis.py    # PDF extraction with Gemini AI
│   │   ├── database.py       # Database models (SQLAlchemy) and session management
│   │   │                     # Contains: Document, EnhancedUploadSession, User, DirectAuditSession
│   │   └── main.py           # FastAPI application entry point (823 lines)
│   │                         # Contains: all API routes, authentication, JWT security
│   ├── uploads/              # Uploaded files storage (gitignored)
│   ├── faiss_db/             # FAISS vector database storage (semantic search)
│   ├── veritas.db            # SQLite database file (dev environment)
│   ├── requirements.txt      # Python dependencies
│   └── .env                  # Environment variables (gitignored)
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── Common/           # Shared/reusable components
│   │   │   │   ├── ErrorBoundary.jsx  # Error boundary for React error handling
│   │   │   │   ├── Header.jsx         # Application header/navigation
│   │   │   │   ├── LoadingSpinner.jsx # Loading indicator component
│   │   │   │   └── LoginForm.jsx      # Login form component
│   │   │   ├── Dashboard/        # Dashboard and audit results components
│   │   │   │   ├── AuditDashboard.jsx   # Main audit dashboard
│   │   │   │   ├── DiscrepancyList.jsx  # List of validation discrepancies
│   │   │   │   └── Preview.jsx          # Document preview component
│   │   │   ├── Upload/           # File upload components
│   │   │   │   └── EnhancedFileUpload.jsx  # Drag-and-drop file upload
│   │   │   ├── Validation/       # Validation UI components
│   │   │   │   └── InteractiveValidation.jsx  # Interactive validation review
│   │   │   └── Viewer/           # Document viewer components
│   │   │       └── ExcelViewer.jsx  # Excel file viewer with navigation
│   │   ├── services/         # API service layer
│   │   │   ├── api.js        # Main API client with axios configuration
│   │   │   └── auth.js       # Authentication service
│   │   ├── hooks/            # Custom React hooks
│   │   │   └── useExcelTiles.js  # Hook for Excel tile navigation
│   │   ├── App.jsx           # Main application component with routing
│   │   ├── App.css           # Global application styles (legacy, use Tailwind instead)
│   │   ├── index.css         # Base styles and Tailwind imports
│   │   └── main.jsx          # Application entry point (Vite)
│   ├── public/               # Static assets
│   ├── package.json          # Node dependencies
│   ├── vite.config.js        # Vite build configuration
│   ├── tailwind.config.js    # Tailwind CSS configuration
│   ├── postcss.config.js     # PostCSS configuration
│   └── eslint.config.js      # ESLint configuration
├── .gitignore                # Git ignore rules
├── CLAUDE.md                 # Project guidelines and instructions (this file)
└── README.md                 # Project documentation
```

## Core Features

1. **AI-Powered Data Extraction**: Uses Google Gemini 2.5 Pro to extract data from PDFs and Excel files
2. **Intelligent Validation**: Automatically validates PDF values against Excel source data
3. **Interactive UI**: User-friendly interface for reviewing and confirming validations
4. **Comprehensive Auditing**: Context-aware validation with detailed discrepancy analysis
5. **Multi-Format Reporting**: Interactive dashboards and detailed reports
6. **Enterprise Security**: JWT authentication, secure file storage, input validation

## Architecture Notes

### Backend Architecture

The backend follows a consolidated architecture pattern with centralized routing:

1. **API Layer** (`app/main.py`): All API routes are consolidated in the main.py file (823 lines) for easier maintenance and overview. Routes are organized by domain (auth, upload, processing, validation, audit). The `app/api/excel.py` router is mounted for Excel viewer endpoints.

2. **Service Layer** (`app/services/`): Contains all business logic organized by domain:
   - **AI Orchestration**: `enhanced_ai_service.py` - Main AI service coordinating Gemini 2.5 Pro operations
   - **Specialized Audit Services** (`audit/` subdirectory):
     - `excel_analysis.py` (688 lines): Comprehensive Excel extraction with FAISS vector database integration for semantic search
     - `pdf_analysis.py` (351 lines): PDF data extraction using Gemini 2.5 Pro with coordinate-based value positioning
     - `fuzzy_matching.py` (379 lines): Advanced fuzzy string matching algorithms for validation

3. **Data Layer** (`app/database.py`): Unified file containing SQLAlchemy models and database session management. Includes four core models:
   - `Document`: File metadata and processing status
   - `EnhancedUploadSession`: Multi-file upload session tracking with extraction results
   - `User`: Authentication and user management
   - `DirectAuditSession`: Audit operation tracking with comprehensive results

4. **Security & Authentication**: JWT implementation embedded in `main.py` with token verification, password hashing (bcrypt), and HTTPBearer authentication. Default users: demo/demo123, admin/admin123, auditor/auditor123.

5. **Vector Database** (`faiss_db/`): FAISS vector database integration in `excel_analysis.py` for semantic search, similarity matching, and intelligent Excel data retrieval. Supports large-scale document analysis with embeddings.

### Frontend Architecture

The frontend is a single-page application (SPA) built with React and follows a component-based architecture:

1. **Component Organization**: Components are organized by feature/domain:
   - `Common/`: Shared components used across the application
   - `Dashboard/`: Audit results and analytics visualization
   - `Upload/`: File upload interface with drag-and-drop
   - `Validation/`: Interactive validation review interface
   - `Viewer/`: Document viewing components

2. **Service Layer** (`services/`): Centralized API communication using axios with interceptors for authentication.

3. **Custom Hooks** (`hooks/`): Reusable React hooks for common patterns like Excel navigation.

4. **State Management**: Uses React hooks (useState, useEffect, useContext) for state management. State is kept as close to where it's used as possible.

### Key Architectural Decisions

1. **Consolidated Routing**: All API routes are centralized in `main.py` instead of separate route files. This provides a single source of truth for all endpoints and simplifies middleware management.

2. **Modular Audit System**: The audit logic is split into specialized modules (`services/audit/`) to maintain separation of concerns. Each module handles a specific domain: Excel analysis, PDF analysis, and fuzzy matching.

3. **Comprehensive Database Schema**: Four SQLAlchemy models track the complete audit lifecycle:
   - `Document` for file metadata
   - `EnhancedUploadSession` for multi-file upload sessions
   - `User` for authentication
   - `DirectAuditSession` for audit operations

4. **Deep FAISS Integration**: Vector database is deeply integrated into the Excel analysis service for semantic search, not just a supplementary feature. Enables intelligent matching across large datasets.

5. **Tile-Based Excel Viewing**: Frontend uses a tile/page-based system to fetch Excel data on demand, preventing memory issues with large spreadsheets. Custom `useExcelTiles` hook manages caching.

6. **Stateless API**: FastAPI backend is stateless, relying on JWT tokens (24-hour expiration) for authentication and database for all persistence.

## API Endpoints Reference

### Complete API Endpoint List

All endpoints are defined in `backend/app/main.py` unless otherwise noted.

#### Authentication & Health

| Method | Endpoint | Description | Auth Required | Location |
|--------|----------|-------------|---------------|----------|
| POST | `/api/auth/login` | User login with credentials | No | main.py:168-208 |
| GET | `/api/auth/validate` | Validate JWT token | Yes | main.py:168-208 |
| GET | `/` | Root endpoint with system info | No | main.py:130-163 |
| GET | `/health` | Health check | No | main.py:130-163 |

#### Document Upload & Processing

| Method | Endpoint | Description | Auth Required | Location |
|--------|----------|-------------|---------------|----------|
| POST | `/api/upload/documents` | Upload 1 PDF + 1+ Excel files | Yes | main.py:210-312 |
| POST | `/api/process/comprehensive/{session_id}` | Extract data from uploaded documents | Yes | main.py:315-488 |

**Upload Requirements:**
- Accepts: `multipart/form-data`
- Required files: 1 PDF file, at least 1 Excel file (.xlsx, .xls)
- Returns: `session_id`, document metadata, file IDs

**Processing Output:**
- PDF: All extracted values with coordinates (no limits)
- Excel: All cell values with FAISS vector embeddings
- Returns: Extraction statistics, performance metrics

#### Validation & Audit

| Method | Endpoint | Description | Auth Required | Location |
|--------|----------|-------------|---------------|----------|
| GET | `/api/validation/data/{session_id}` | Get validation UI data | Yes | main.py:491-760 |
| POST | `/api/validation/start-direct-audit/{session_id}` | Start comprehensive audit | Yes | main.py:491-760 |
| GET | `/api/audit/results/{audit_session_id}` | Get audit results | Yes | main.py:763-818 |

**Validation Data Response:**
- PDF values with coordinates
- Excel values from all sheets
- Document preview images (base64-encoded)
- Session metadata

**Audit Results:**
- Matched values
- Mismatched values with explanations
- Formatting errors
- Unverifiable values
- Comprehensive statistics

#### Excel Viewer (Router: app/api/excel.py)

| Method | Endpoint | Description | Auth Required | Location |
|--------|----------|-------------|---------------|----------|
| GET | `/api/excel/meta` | Get Excel file metadata (sheets, dimensions) | No | api/excel.py |
| GET | `/api/excel/page` | Get Excel data tile/page | No | api/excel.py |

**Excel Page Parameters:**
- `file_id`: File UUID
- `sheet`: Sheet name
- `r0, r1`: Row range (1-based, inclusive)
- `c0, c1`: Column range (1-based, inclusive)

**Example:** `/api/excel/page?file_id=abc123&sheet=Sheet1&r0=1&r1=100&c0=1&c1=20`

### Database Schema

#### Document Model
```python
- file_id: UUID (Primary Key)
- filename: String
- file_path: String
- content_type: String
- file_size: Integer
- document_type: Enum (pdf, excel)
- session_id: String (Foreign Key to EnhancedUploadSession)
- user_id: UUID (Foreign Key to User)
- processing_status: String (uploaded, processing, completed, failed)
- upload_date: DateTime (UTC)
- processed_date: DateTime (UTC)
- extracted_data: JSON (raw extraction results)
- comprehensive_analysis: JSON (detailed analysis metadata)
```

#### EnhancedUploadSession Model
```python
- session_id: String (Primary Key)
- user_id: UUID (Foreign Key to User)
- pdf_document_id: UUID (Foreign Key to Document)
- excel_document_ids: JSON Array of UUIDs
- extraction_results: JSON (PDF and Excel extraction data)
- validation_data: JSON (prepared for UI display)
- validated_pdf_values: JSON (user-confirmed PDF values)
- validated_excel_values: JSON (user-confirmed Excel values)
- comprehensive_statistics: JSON (extraction stats)
- extraction_performance: JSON (performance metrics)
- created_date: DateTime (UTC)
- updated_date: DateTime (UTC)
```

#### User Model
```python
- user_id: UUID (Primary Key)
- username: String (Unique, Indexed)
- email: String (Unique, Indexed)
- hashed_password: String (bcrypt)
- role: String (admin, auditor, viewer)
- created_date: DateTime (UTC)
- last_login: DateTime (UTC)
```

#### DirectAuditSession Model
```python
- audit_session_id: String (Primary Key)
- upload_session_id: String (Foreign Key to EnhancedUploadSession)
- user_id: UUID (Foreign Key to User)
- validated_pdf_values: JSON (PDF values for audit)
- validated_excel_values: JSON (Excel values for audit)
- audit_results: JSON (complete audit results)
- status: String (pending, processing, completed, failed)
- created_date: DateTime (UTC)
- completed_date: DateTime (UTC)
- comprehensive_audit_metadata: JSON (audit performance and stats)
```

## Coding Guidelines

### General Principles

1. **Code Quality**
   - Write clean, readable, and maintainable code
   - Follow DRY (Don't Repeat Yourself) principle
   - Use meaningful variable and function names
   - Add comments for complex logic, but prefer self-documenting code
   - Handle errors gracefully with appropriate error messages

2. **Responsive Design - MANDATORY**
   - **CRITICAL**: Every UI component MUST be fully responsive and work seamlessly across all screen sizes
   - Always test on multiple screen sizes: Mobile (320px+), Tablet (768px+), Desktop (1024px+), Large screens (1440px+)
   - No horizontal scrolling on mobile devices (unless intentional for tables/carousels)
   - Touch targets must be at least 44x44px on mobile devices
   - Use CSS media queries, Tailwind responsive utilities, or CSS Grid/Flexbox for responsive layouts
   - Mobile-first development approach: design for mobile, enhance for desktop

3. **Security**
   - NEVER commit API keys, secrets, or credentials to version control
   - Always validate and sanitize user inputs
   - Use parameterized queries to prevent SQL injection
   - Implement proper authentication and authorization checks
   - Follow OWASP security best practices

4. **Performance**
   - Optimize database queries (avoid N+1 queries)
   - Use pagination for large datasets
   - Implement caching where appropriate
   - Use async/await for I/O operations
   - Monitor and log performance metrics
   - Optimize images and assets for different screen sizes (use responsive images)
   - Minimize bundle size for faster mobile loading

### Backend (Python/FastAPI)

1. **Code Style**
   - Follow PEP 8 style guide
   - Use type hints for function parameters and return types
   - Use snake_case for variables and functions
   - Use PascalCase for class names
   - Maximum line length: 120 characters

2. **API Endpoints**
   - Use RESTful conventions for endpoint naming
   - Include proper HTTP status codes
   - Use Pydantic models for request/response validation
   - Add clear docstrings to endpoint functions
   - Group related endpoints using routers

3. **Database**
   - Use SQLAlchemy ORM for database operations
   - Define models with proper relationships
   - Always use timezone-aware datetime objects (UTC)
   - Use database transactions appropriately
   - Close database sessions in finally blocks

4. **Error Handling**
   ```python
   # Use HTTPException for API errors
   from fastapi import HTTPException, status

   if not user:
       raise HTTPException(
           status_code=status.HTTP_404_NOT_FOUND,
           detail="User not found"
       )

   # Use structured logging
   import structlog
   logger = structlog.get_logger()

   try:
       # Operation
       logger.info(f"Processing document: {doc_id}")
   except Exception as e:
       logger.error(f"Failed to process document: {e}")
       raise HTTPException(status_code=500, detail=str(e))
   ```

5. **Service Layer Pattern**
   - Keep business logic in service classes
   - API endpoints should be thin, delegating to services
   - Services should be reusable and testable
   - Use dependency injection where appropriate

6. **Authentication**
   ```python
   # Always use the get_current_user dependency
   from fastapi import Depends

   @app.get("/api/protected")
   async def protected_route(
       current_user: User = Depends(get_current_user),
       db: Session = Depends(get_db)
   ):
       # Your logic here
   ```

### Frontend (React/JavaScript)

1. **Code Style**
   - Use ES6+ features (arrow functions, destructuring, template literals)
   - Use camelCase for variables and functions
   - Use PascalCase for component names
   - Prefer functional components with hooks over class components
   - Use 2 spaces for indentation

2. **Component Structure**
   ```jsx
   // Import order: React, third-party, local components
   // NO style imports - use Tailwind classes directly in JSX
   import React, { useState, useEffect } from 'react';
   import axios from 'axios';
   import MyComponent from './MyComponent';

   function ComponentName({ prop1, prop2 }) {
     // Hooks at the top
     const [state, setState] = useState(initialValue);

     // Effects
     useEffect(() => {
       // Effect logic
     }, [dependencies]);

     // Event handlers
     const handleEvent = () => {
       // Handler logic
     };

     // Render
     return (
       <div className="container">
         {/* JSX */}
       </div>
     );
   }

   export default ComponentName;
   ```

3. **State Management**
   - Use React hooks (useState, useEffect, useContext) for state
   - Keep state as close to where it's used as possible
   - Lift state up only when necessary
   - Use custom hooks for reusable stateful logic

4. **API Calls**
   - Always use the apiService from `services/api.js`
   - Handle loading and error states
   - Use try-catch for error handling
   - Show user-friendly error messages using toast notifications

   ```jsx
   import { toast } from 'react-hot-toast';
   import apiService from '../services/api';

   const fetchData = async () => {
     try {
       setLoading(true);
       const data = await apiService.getData();
       setData(data);
     } catch (error) {
       toast.error(error.message || 'Failed to fetch data');
     } finally {
       setLoading(false);
     }
   };
   ```

5. **Styling with Tailwind - MANDATORY**
   - **CRITICAL**: Use Tailwind utility classes EXCLUSIVELY for all styling
   - Do NOT create separate CSS files, CSS modules, or use inline styles
   - **ALWAYS use Tailwind responsive utilities** (sm:, md:, lg:, xl:, 2xl:) to ensure components work on all screen sizes
   - Extend Tailwind config for custom colors, spacing, or patterns when needed
   - Maintain consistent spacing and colors using Tailwind's design system
   - Extract repeated patterns into reusable React components
   - **Example responsive patterns**:
     ```jsx
     // Mobile: full width, Desktop: half width
     <div className="w-full md:w-1/2">

     // Hidden on mobile, visible on desktop
     <div className="hidden md:block">

     // Smaller text on mobile, larger on desktop
     <h1 className="text-xl md:text-2xl lg:text-3xl">

     // Vertical stack on mobile, horizontal on desktop
     <div className="flex flex-col md:flex-row gap-4">

     // Gradient backgrounds
     <div className="bg-gradient-to-br from-blue-600 to-blue-500">

     // Hover effects
     <button className="hover:bg-blue-700 active:scale-95 transition-all duration-200">

     // Focus states for accessibility
     <button className="focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2">
     ```
   - **Common Tailwind Patterns for Professional UI**:
     ```jsx
     // Professional input field
     <input className="w-full px-4 py-3 border-[1.5px] border-gray-300 rounded-lg
       focus:border-blue-600 focus:ring-4 focus:ring-blue-100 transition-all duration-200" />

     // Professional button
     <button className="px-6 py-3 bg-blue-600 hover:bg-blue-700 text-white
       font-semibold rounded-lg active:scale-95 transition-all duration-200" />

     // Card container
     <div className="bg-white border border-gray-200 rounded-lg p-6 shadow-sm" />

     // Centered layout
     <div className="flex items-center justify-center min-h-screen" />
     ```

6. **UI/UX Design Standards - Professional Enterprise Look**
   - **Follow the Login Page Design as Reference**: Use the professional, clean, modern design pattern established in the login page as the standard for all UI components
   - **CRITICAL: Use Tailwind CSS ONLY**: All styling MUST be done using Tailwind utility classes directly in JSX components. Do NOT create CSS modules, separate CSS files, or use inline styles
   - **Tailwind-First Approach**: Think in terms of Tailwind utility classes when designing components
   - **Professional Color Palette**:
     - Primary Blue: #2563eb (buttons, links, focus states)
     - Dark Blue: #1d4ed8 (hover states)
     - Neutral Grays: #111827 (text), #6b7280 (secondary text), #9ca3af (placeholders)
     - Success: #10b981, Error: #ef4444, Warning: #f59e0b
     - Backgrounds: #ffffff (cards), #fafafa (page background)
   - **Typography**:
     - Use system fonts: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Inter', 'Roboto', 'Helvetica Neue', sans-serif
     - Font weights: 400 (normal), 500 (medium), 600 (semi-bold), 700 (bold)
     - Font sizes: Use consistent scale (13px, 14px, 15px, 18px, 24px, 28px)
     - Letter spacing: -0.02em for large headings
   - **Spacing & Layout**:
     - Consistent padding and margins (8px, 12px, 16px, 20px, 24px, 32px, 60px)
     - Use flexbox and grid for layouts
     - Maintain generous whitespace for breathing room
   - **Form Elements**:
     - Input padding: 12px vertical, 16px horizontal, with icon spacing 46-52px left
     - Border radius: 8px for inputs, buttons, cards; 12px for larger containers
     - Border: 1.5px solid with subtle colors (#d1d5db)
     - Focus states: Border color change + subtle box-shadow (0 0 0 3px rgba(37, 99, 235, 0.1))
     - Hover states: Smooth transitions (0.2s) on all interactive elements
   - **Buttons**:
     - Primary button: Blue background (#2563eb), white text, 8px border-radius
     - Padding: 12px 24px
     - Hover: Darker blue (#1d4ed8)
     - Active: Slight scale down (scale(0.98))
     - Disabled: 0.6 opacity with not-allowed cursor
   - **Icons**:
     - Use Lucide React for consistent icon set
     - Standard sizes: 18px for inputs, 20px-24px for buttons/UI elements
     - Icon color: #6b7280 (neutral), changes with focus/error/success states
   - **Cards & Containers**:
     - White background (#ffffff) with subtle shadows
     - Border-radius: 8px-12px
     - Border: 1px solid #e5e7eb for subtle separation
   - **Loading States**:
     - Use spinner animations for async operations
     - Show loading text alongside spinners
     - Disable interactive elements during loading
   - **Animations**:
     - Subtle, smooth transitions (0.2s ease)
     - Loading spinners with rotation animation
     - Scale effects on button clicks
     - Avoid excessive or distracting animations
   - **Responsive Design - CRITICAL REQUIREMENT**:
     - **ALL frontend components MUST be fully responsive and compatible with different screen sizes**
     - **Test on multiple screen sizes**: Mobile (320px-640px), Tablet (640px-1024px), Desktop (1024px+), Large Desktop (1440px+)
     - **Mobile-first approach**: Design for mobile first, then enhance for larger screens
     - **Standard Breakpoints**:
       - Small (sm): 640px - Mobile devices
       - Medium (md): 768px - Tablets
       - Large (lg): 1024px - Small laptops/desktops
       - Extra Large (xl): 1280px - Large desktops
       - 2XL: 1536px - Ultra-wide screens
     - **Responsive Patterns**:
       - Use flexbox and CSS Grid for fluid layouts
       - Use percentage-based widths, not fixed pixels where possible
       - Hide complex elements on mobile, show simplified versions
       - Stack elements vertically on mobile, horizontally on desktop
       - Reduce padding/margins proportionally on smaller screens
     - **Typography Responsiveness**:
       - Scale font sizes down for mobile (e.g., 28px title → 24px on mobile)
       - Adjust line heights for better readability on small screens
       - Ensure text remains readable at all screen sizes (minimum 14px for body text)
     - **Touch-Friendly Design**:
       - Minimum touch target size: 44x44px for all interactive elements
       - Adequate spacing between clickable elements (at least 8px)
       - Larger buttons on mobile vs desktop
     - **Navigation Responsiveness**:
       - Show full navigation on desktop
       - Hide or collapse navigation on mobile (hamburger menu or simplified nav)
       - Ensure logo remains visible at all sizes
     - **Content Responsiveness**:
       - Tables: Use horizontal scrolling or card layout on mobile
       - Forms: Full-width inputs on mobile, constrained on desktop
       - Images: Use responsive images with proper sizing
       - Modals: Full-screen on mobile, centered dialog on desktop
     - **Testing Requirements**:
       - Test every component on Chrome DevTools device emulation
       - Test on actual mobile devices when possible
       - Verify no horizontal scrolling on mobile (except tables/specific cases)
       - Ensure no content is cut off or inaccessible on any screen size

7. **Error Handling & User Feedback**
   - **CRITICAL: Use Toast Notifications ONLY**
     - ALL error messages MUST be shown using React Hot Toast, not inline in the UI
     - ALL success messages MUST be shown using React Hot Toast, not inline in the UI
     - Do NOT display error/success messages between UI elements or as inline components
     - The only exception is form field validation errors (shown directly below input fields)
   - **Toast Configuration**:
     ```jsx
     import { toast } from 'react-hot-toast';

     // Success
     toast.success('Operation completed successfully');

     // Error
     toast.error('Operation failed. Please try again.');

     // Loading
     const loadingToast = toast.loading('Processing...');
     // Later dismiss: toast.dismiss(loadingToast);
     ```
   - **Error Handling Pattern**:
     ```jsx
     try {
       setLoading(true);
       await apiService.performAction();
       toast.success('Action completed successfully');
     } catch (error) {
       toast.error(error.message || 'Action failed');
       console.error('Error details:', error);
     } finally {
       setLoading(false);
     }
     ```
   - Use ErrorBoundary component to catch React errors
   - Log errors to console for debugging
   - Provide loading states while async operations are in progress

8. **Performance**
   - Use React.memo for expensive components
   - Implement proper dependency arrays in useEffect
   - Lazy load components when appropriate
   - Optimize large lists with virtualization (react-window)
   - Debounce expensive operations (search, API calls)

### API Communication

1. **API Service Pattern**
   - Use the centralized API service class
   - Axios interceptors handle auth tokens automatically
   - API responses are unwrapped (return response.data)
   - Errors are enriched with status codes and details

2. **Request Format**
   ```javascript
   // GET request
   const data = await apiService.getData();

   // POST request with body
   const result = await apiService.createItem({ name, value });

   // File upload
   const formData = new FormData();
   formData.append('file', file);
   const response = await apiService.uploadDocuments(formData);
   ```

3. **Error Handling**
   - All API errors include: message, status, data, url, method
   - Check error.status to determine error type
   - Use error.data for server-provided error details

### Database Conventions

1. **Model Naming**
   - Use singular names for models (User, Document, not Users, Documents)
   - Use descriptive column names
   - Always include id, created_date, and updated_date where applicable

2. **Datetime Handling**
   ```python
   from datetime import datetime, timezone

   # Always use timezone-aware datetimes
   created_date = Column(DateTime, default=lambda: datetime.now(timezone.utc))
   ```

3. **JSON Columns**
   - Use JSON columns for flexible/nested data structures
   - Validate JSON structure in application code
   - Be mindful of queryability limitations

### File Handling

1. **File Uploads**
   - Validate file types on both frontend and backend
   - Use unique filenames (UUID-based) to prevent conflicts
   - Store files outside the git repository
   - Implement file size limits
   - Clean up temporary files after processing

2. **File Processing**
   - Process files asynchronously for large files
   - Provide progress feedback to users
   - Handle processing errors gracefully
   - Store processing results in database

### Logging

1. **Backend Logging**
   ```python
   import structlog
   logger = structlog.get_logger()

   # Info level for normal operations
   logger.info(f"User {user_id} uploaded document",
               doc_id=doc.id, filename=doc.filename)

   # Warning for recoverable issues
   logger.warning(f"Missing optional field: {field_name}")

   # Error for failures
   logger.error(f"Processing failed: {error}",
                doc_id=doc.id, exc_info=True)
   ```

2. **Frontend Logging**
   - Use console.log for development debugging
   - Implement error tracking service for production
   - Log user actions for analytics

### Environment Configuration

1. **Backend (.env)**
   ```env
   # Required environment variables
   SECRET_KEY=your-secret-key
   DATABASE_URL=sqlite:///./veritas.db
   GEMINI_API_KEY=your-gemini-api-key
   UPLOAD_DIR=./uploads
   ```

2. **Frontend**
   - API base URL configured in services/api.js
   - Use environment variables for different environments

### Testing Guidelines

1. **Backend Testing**
   - Write unit tests for service layer
   - Write integration tests for API endpoints
   - Use pytest for testing framework
   - Mock external dependencies (AI service, database)

2. **Frontend Testing**
   - Test user interactions
   - Test error states
   - Test loading states
   - Use React Testing Library

### Git Commit Messages

- Use clear, descriptive commit messages
- Format: `type(scope): description`
- Types: feat, fix, docs, style, refactor, test, chore
- Examples:
  - `feat(api): add audit results endpoint`
  - `fix(ui): resolve file upload validation issue`
  - `docs(readme): update installation instructions`

### Documentation

1. **Code Documentation**
   - Add docstrings to all public functions and classes
   - Document complex algorithms and business logic
   - Keep README.md up to date
   - Document API endpoints in docstrings

2. **API Documentation**
   - FastAPI automatically generates OpenAPI docs at `/docs`
   - Add description fields to endpoint decorators
   - Document request/response models with Pydantic

## Common Patterns

### Authentication Flow
1. User logs in with credentials
2. Backend validates and returns JWT token
3. Frontend stores token in localStorage
4. API service adds token to all requests via interceptor
5. Backend validates token on protected routes

### Document Processing Flow
1. **Upload** (`POST /api/upload/documents`): User uploads 1 PDF + 1+ Excel files. Backend stores files in `./uploads/` directory with UUID filenames and creates `EnhancedUploadSession` and `Document` records.

2. **Comprehensive Processing** (`POST /api/process/comprehensive/{session_id}`):
   - PDF Analysis: `PdfAnalysisService` sends entire PDF to Gemini 2.5 Pro for comprehensive extraction with coordinates
   - Excel Analysis: `ExcelAuditSystem` extracts all cell values and builds FAISS vector database with embeddings
   - No artificial limits on extraction - processes all pages and sheets
   - Returns extraction statistics and performance metrics

3. **Validation UI** (`GET /api/validation/data/{session_id}`):
   - Backend generates PDF preview images (base64-encoded, first 3 pages)
   - Prepares PDF and Excel values for display
   - Frontend displays `InteractiveValidation` component for user review
   - User can filter, search, and confirm values

4. **Direct Audit** (`POST /api/validation/start-direct-audit/{session_id}`):
   - User-confirmed values sent to backend
   - `EnhancedGeminiService` processes PDF values in batches
   - Each PDF value searched against FAISS index for Excel matches
   - Gemini 2.5 Pro performs final validation with context
   - Results categorized: matched, mismatched, formatting_error, unverifiable
   - Creates `DirectAuditSession` record

5. **Results** (`GET /api/audit/results/{audit_session_id}`):
   - Frontend displays `AuditDashboard` with comprehensive results
   - Chart.js visualizations show statistics
   - `DiscrepancyList` component shows detailed validation results
   - User can filter by status and review each discrepancy

### Error Handling Pattern
1. Try-catch in async functions
2. Log errors with context
3. **Show user-friendly messages via toast ONLY** (never inline in the UI)
4. Provide loading states for async operations
5. Track errors for monitoring
6. Form validation errors are the ONLY exception - show them below the specific input field

## Development Workflow

1. **Starting Development**
   ```bash
   # Backend
   cd backend
   python -m venv venv
   source venv/bin/activate  # or venv\Scripts\activate on Windows
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8008

   # Frontend
   cd frontend
   npm install
   npm run start
   ```

2. **Making Changes**
   - Create feature branch from main
   - Make changes following coding guidelines
   - Test locally
   - Commit with clear message
   - Create pull request

3. **Before Committing**
   - Run linters (eslint for frontend)
   - Test your changes on multiple screen sizes (mobile, tablet, desktop)
   - Test responsive design using Chrome DevTools device emulation
   - Verify no horizontal scrolling on mobile
   - Update documentation if needed
   - Ensure no secrets are committed

## AI Service Integration

- Google Gemini 2.5 Pro is used for document analysis
- API key stored in environment variables
- Structured prompts for consistent extraction
- Handle rate limits and errors gracefully
- Log AI service usage for cost tracking

## Performance Considerations

1. **Database**
   - Use indexes on frequently queried columns
   - Optimize complex queries
   - Use pagination for large result sets

2. **Frontend**
   - Lazy load components and routes
   - Optimize images and assets for different screen sizes
   - Use responsive images (srcset, picture element)
   - Use virtual scrolling for large lists
   - Minimize bundle size, especially for mobile users
   - Test performance on mobile devices (slower networks, less powerful devices)

3. **API**
   - Use async/await for I/O operations
   - Implement caching where appropriate
   - Return minimal necessary data

## Security Checklist

- [ ] All API endpoints require authentication
- [ ] Input validation on all user inputs
- [ ] File upload validation (type, size)
- [ ] SQL injection prevention (use ORM)
- [ ] XSS prevention (React escapes by default)
- [ ] Secrets in environment variables
- [ ] CORS properly configured
- [ ] Rate limiting implemented
- [ ] JWT tokens have expiration

## Troubleshooting

### Common Issues

1. **CORS errors**: Check CORS configuration in backend/app/main.py
2. **Authentication failures**: Verify JWT token in localStorage
3. **File upload failures**: Check file size limits and allowed types
4. **AI extraction errors**: Verify Gemini API key and quota
5. **Database errors**: Check database connection and migrations

## Resources

- FastAPI Documentation: https://fastapi.tiangolo.com/
- React Documentation: https://react.dev/
- Tailwind CSS: https://tailwindcss.com/
- Google Gemini API: https://ai.google.dev/
- SQLAlchemy: https://docs.sqlalchemy.org/

---

**Note**: This document should be updated as the project evolves. Keep it synchronized with actual implementation.
- always warn about the context remaining and before starting a new task make sure the left over context is enough for the task or not. if not ask the user to use compact