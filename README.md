# MyCare

MyCare is a personal health-records app for keeping medical documents and everyday health information together. It gives you one place to review uploaded files, track your history and medicines, prepare for appointments, and understand dated results.

## What you can do

- Upload and organize multiple PDF health documents.
- Keep personal notes about conditions, allergies, medicines, appointments, and habits.
- Review a source-linked health timeline and charts of comparable dated results.
- Plan medicine reminders, appointments, and to-dos on a calendar.
- Ask MyCare questions about your records or ask the local assistant general questions.
- Switch between light and dark appearance; MyCare remembers your choice in this browser.

Ask MyCare runs through a local llama.cpp model. When you ask about your records, answers link back to their documents. Extracted details should be checked against their source; MyCare is not a diagnosis or a replacement for professional care. Reminders are personal schedules, not confirmation that medicine was taken.

## Setup

### 1. Install the tools

Install these on Windows, macOS, or Linux:

- Git
- Python 3.12
- Node.js 24 and npm
- Tesseract OCR with English language data, for scanned PDFs
- llama.cpp with the `llama-server` executable
- A compatible GGUF chat/instruct model that fits your computer's available memory

For Tesseract:

- **Windows:** Install Tesseract OCR and its English language data, then add `tesseract.exe` to `PATH`.
- **macOS:** Install [Homebrew](https://brew.sh/) if needed, then run `brew install tesseract`.
- **Debian/Ubuntu:** Run `sudo apt install tesseract-ocr tesseract-ocr-eng`. On other Linux distributions, install the equivalent Tesseract and English-language packages.

Install llama.cpp for your operating system from its [official releases](https://github.com/ggml-org/llama.cpp/releases), or build it using the project's installation instructions. On macOS with Homebrew, run:

```bash
brew install llama.cpp
```

Make sure `llama-server` (or `llama-server.exe` on Windows) is available on `PATH`.

Download the [Qwen3.5-4B Q4_K_M GGUF model (about 3 GB)](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf?download=true) from Hugging Face. Save it to your Downloads folder, then move it into the repository's `models/` folder.

**macOS or Linux, from the repository root:**

```bash
mkdir -p models
mv ~/Downloads/Qwen3.5-4B-Q4_K_M.gguf models/
```

**Windows PowerShell, from the repository root:**

```powershell
New-Item -ItemType Directory -Force -Path models | Out-Null
Move-Item "$HOME\Downloads\Qwen3.5-4B-Q4_K_M.gguf" .\models\
```

The default configured filename is `Qwen3.5-4B-Q4_K_M.gguf`; alternatively, set `ASSISTANT_MODEL_PATH` in your local `.env` to the model you installed. The model stays on your computer and is not stored in Git.

### 2. Install project dependencies

From the repository root, create a Python environment and install the backend packages.

**Windows PowerShell:**

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..
```

**macOS or Linux:**

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
cd ..
```

Install the frontend packages:

```bash
cd frontend
npm install
cd ..
```

### 3. Create your local configuration

Copy `.env.example` to `.env` only if you don't already have a local `.env`. This preserves existing local settings and credentials.

**Windows PowerShell:**

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

**Windows Command Prompt:**

```bat
if not exist .env copy .env.example .env
```

**macOS or Linux:**

```bash
test -f .env || cp .env.example .env
```

Generate a random local assistant key:

**Windows:**

```powershell
py -3.12 -c "import secrets; print(secrets.token_hex(32))"
```

**macOS or Linux:**

```bash
python3 -c 'import secrets; print(secrets.token_hex(32))'
```

Copy the generated value into `ASSISTANT_API_KEY` in your local `.env`. Keep `.env` private; commit `.env.example`, never `.env`.

If Tesseract is not on `PATH`, set `TESSERACT_COMMAND` in `.env` to its executable path. If your model or llama.cpp executable has a different name or location, set `ASSISTANT_MODEL_PATH` or `ASSISTANT_SERVER_EXECUTABLE`. To run the rest of the app without the assistant, set `ASSISTANT_AUTO_START=false`.

### 4. Create or update the database

**Windows PowerShell:**

```powershell
cd backend
New-Item -ItemType Directory -Force -Path ..\data | Out-Null
.\.venv\Scripts\python.exe -m alembic upgrade head
cd ..
```

**macOS or Linux:**

```bash
cd backend
mkdir -p ../data
.venv/bin/python -m alembic upgrade head
cd ..
```

## Run MyCare

Start the backend in one terminal from the repository root.

**Windows PowerShell:**

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**macOS or Linux:**

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The backend starts the local model server automatically when configured; you do not need a separate model-server terminal. Keep this backend terminal open.

Start the frontend in a second terminal:

```bash
cd frontend
npm run dev -- --host 127.0.0.1
```

Open **http://127.0.0.1:5173**. The backend health check is at **http://127.0.0.1:8000/api/v1/health**, and interactive API documentation is at **http://127.0.0.1:8000/docs**.

## Run checks

**Windows PowerShell:**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
cd ..
cd frontend
npm test
npm run build
npm run lint
cd ..
```

**macOS or Linux:**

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
