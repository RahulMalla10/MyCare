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
- Node.js and npm

## Installation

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

Milestone 4 authentication is implemented and awaiting review:

- Register and sign in
- Secure password storage
- Session cookies
- Logout and session revocation
- Login throttling
- Protected account endpoint

The full patient document, history, medicine and AI features are completed in later milestones.

## Test

```bash
cd backend
.venv/bin/python -m pytest -q
cd ..

cd frontend
npm run build
npm run lint
cd ..
```

