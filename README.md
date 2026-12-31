# MyCare

MyCare is a private, offline-first personal health records web app for organizing medical documents, history, medicines, appointments, results, and questions for a healthcare visit.

The supplied PDF documents are fictional demo data. Maya is a demo patient; the application is intended to work for other users and their own uploaded documents.

## Technology

- React, TypeScript and Vite
- FastAPI
- SQLite and SQLAlchemy/Alembic
- Argon2id authentication
- Local server-side sessions

## Prerequisites

- macOS
- Python 3.12
- Node.js 24 and npm (needed by the current frontend test environment)
- Tesseract OCR with English language data

## Installation

Install the local OCR engine:

```bash
brew install tesseract
tesseract --version
tesseract --list-langs
```

Confirm that `eng` is listed.

From the repository root:

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
cd ..

cd frontend
npm install
cd ..
```

Create a local environment file:

```bash
cat > .env <<'EOF'
DATABASE_URL=sqlite:///./data/mycare.db
ALLOW_MULTIPLE_ACCOUNTS=false
ALLOWED_ORIGINS=http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000
ALLOWED_HOSTS=127.0.0.1,localhost
COOKIE_SECURE=false
EOF

mkdir -p data
```

Never commit `.env`, database files, private planning files or model files.

## Database

Create or update the local database:

```bash
cd backend
.venv/bin/python -m alembic upgrade head
cd ..
```

## Run

Start the backend:

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal:

```bash
cd frontend
npm run dev -- --host 127.0.0.1
```

Open:

- App: `http://127.0.0.1:5173`
- Health check: `http://127.0.0.1:8000/api/v1/health`
- API docs: `http://127.0.0.1:8000/docs`

## Current milestone

Milestone 4 authentication is implemented and awaiting review. Milestone 5 Parts A and B are implemented and awaiting review:

- Register and sign in
- Secure password storage
- Session cookies
- Logout and session revocation
- Login throttling
- Protected account endpoint
- Idempotent local import of the supplied demo PDFs
- Page-level text extraction and reviewed-fact source checks
- Local Tesseract OCR support in the document extraction service for scanned PDFs and JPEG/PNG images
- A private document library with multi-file PDF, JPEG/JPG, and PNG uploads
- Original document previews, page-level extracted text, and reviewed facts with source IDs and page references

My History, My Medicines, and the rest of the patient portal are still in progress. AI chat remains a later milestone. Summaries are shown only from reviewed facts; the app does not invent a summary for other uploads.

To import the supplied demo PDFs into an existing account:

```bash
cd backend
.venv/bin/python -m app.cli load-documents --email person@example.com
cd ..
```

## Test

```bash
cd backend
.venv/bin/python -m pytest -q
cd ..

cd frontend
npm test
npm run build
npm run lint
cd ..
```

