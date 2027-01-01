# MyCare

MyCare is a private, offline-first personal health records web app for organizing medical documents, history, medicines, appointments, results, and questions for a healthcare visit.

The supplied PDF documents are fictional demo data. Maya is a demo patient; the application is intended to work for other users and their own uploaded documents.

## Technology

- React, TypeScript and Vite
- FastAPI
- SQLite and SQLAlchemy/Alembic
- Argon2id authentication
- Local server-side sessions
- Local llama.cpp assistant with source citations

## Prerequisites

- macOS
- Python 3.12
- Node.js 24 and npm (needed by the current frontend test environment)
- Tesseract OCR with English language data
- llama.cpp and a compatible local GGUF model to use Ask MyCare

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
ALLOW_MULTIPLE_ACCOUNTS=true
ALLOWED_ORIGINS=http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000,http://testserver
ALLOWED_HOSTS=127.0.0.1,localhost,testserver
COOKIE_SECURE=false
ASSISTANT_URL=http://127.0.0.1:8081
ASSISTANT_CONTEXT_SIZE=8192
ASSISTANT_MAX_OUTPUT_TOKENS=350
EOF

mkdir -p data
```

Never commit `.env`, database files, private planning files or model files.

## Database

Create or update the local database before starting the backend. The app uses Alembic migrations and does not create or change the schema on startup:

```bash
cd backend
.venv/bin/python -m alembic upgrade head
cd ..
```

To reset local development data, stop the backend and run:

```bash
cd backend
.venv/bin/python -m scripts.reset_db
cd ..
```

The script requires typing `RESET` before it deletes the local SQLite database and stored documents under `data/documents/`. It then recreates the database from the migrations. Seed PDFs, `.env`, source files, and local model files are preserved.

## Run

To enable Ask MyCare, generate a local-only key if `.env` has no non-empty `ASSISTANT_API_KEY`:

```bash
grep -q '^ASSISTANT_API_KEY=.' .env || printf '\nASSISTANT_API_KEY=%s\n' "$(openssl rand -hex 32)" >> .env
```

Start the local model server with that same key. Keep the model and key out of Git:

```bash
set -a
source .env
set +a
llama-server --model models/Qwen3.5-4B-Q4_K_M.gguf --host 127.0.0.1 --port 8081 --ctx-size 8192 --reasoning off --api-key "$ASSISTANT_API_KEY"
```

Run that command in its own terminal. The server context must match `.env`.

Start the backend:

```bash
cd backend
.venv/bin/python -m alembic upgrade head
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

Milestone 5 Part E's patient dashboard, health timeline, laboratory results, recorded measurement trends, appointment information, and printable visit sheet are implemented and awaiting review. The records view only includes reviewed document facts and patient-entered records, with source links and date provenance. It does not infer missing dates, calculate clinical advice, or treat old medicine records as a current regimen.

Milestone 6's offline assistant is implemented and awaiting review. It provides patient-scoped conversations, urgent-symptom notices, reviewed medicine-record summaries, source links, citation/value/date checks, and safe handling when the local model or verification is unavailable.

Earlier milestones provide account access, local document ingestion and upload, page-level extraction, patient-entered history, visits, reported medicines, and lifestyle information. My Medicines derives dated instructions and statuses from reviewed document facts, retains source-linked history, flags differences from patient reports, and offers an informational strip comparison that does not verify safety or recommend medicine changes. Possible medicine text in newly uploaded prescriptions appears in a separate unreviewed section and never changes documented statuses. The local model must be installed and configured separately; the application does not download a model.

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

