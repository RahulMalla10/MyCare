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

Install `llama.cpp` locally and place the compatible model at `models/Qwen3.5-4B-Q4_K_M.gguf`. Keep the model and key out of Git. The backend starts the model server on loopback, logs when it is ready, and stops only the process it started when the backend exits. An already-running local model server is reused and logged. If autostart is disabled, the backend logs that state. Set `ASSISTANT_MODEL_PATH` or `ASSISTANT_SERVER_EXECUTABLE` in `.env` to use a different model file or executable.

Start the backend:

```bash
cd backend
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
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

Milestone 7 is in progress. Home includes a patient-entered calendar for one-time and recurring medicine reminders, planned appointments, and to-dos, with editing, deletion, and confirmation before patient-marked completion. The calendar sits beside the health overview on desktop and stacks on smaller screens; **Expand calendar** opens the full `/calendar` view without adding a separate navigation item. In-app reminders are checked every 30 seconds while MyCare is open. Optional alarm sound requires an explicit user gesture and works only while the app remains open; browser or operating-system settings may delay or silence it. Neither alert confirms that a dose was taken.

My Medicines can ask the local model to scan every extracted page of a PDF for medicine instructions, dates, and stop/change notes. Conflicting or incompletely scanned documents do not offer reminder setup. The exact quoted source is shown for the patient to review; the patient must verify it, choose the date, time, and repetition, then explicitly save a reminder. MyCare never creates a reminder or infers timing automatically from the document.

The health timeline can locally analyze every uploaded document page for quoted lab results and measurements, then chart comparable dated values alongside reviewed facts. AI findings are labeled for source verification and are not saved as reviewed medical records. Exact values and source links remain available; charts provide no target ranges or clinical interpretation.

Planned calendar appointments remain separate from past doctor-visit history. Shared design tokens and route-backed navigation support the responsive app shell.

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

