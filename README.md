# MockSarthi — Your AI Interview Companion

Phase 1: Project Foundation (FastAPI backend, PostgreSQL + SQLAlchemy database layer, minimal Streamlit frontend, centralized `.env` configuration, and test suite).

## Project Structure

```text
MockSarthi/
├── backend/
│   └── app/
│       ├── api/
│       │   └── routes/
│       │       └── health.py
│       ├── core/
│       │   ├── config.py
│       │   ├── exceptions.py
│       │   └── logging.py
│       ├── database/
│       │   ├── base.py
│       │   ├── init_db.py
│       │   └── session.py
│       ├── models/
│       ├── schemas/
│       │   └── health.py
│       ├── services/
│       │   └── health_service.py
│       └── main.py
├── frontend/
│   ├── components/
│   │   └── status_panel.py
│   └── app.py
├── tests/
│   ├── conftest.py
│   ├── test_config.py
│   ├── test_database.py
│   └── test_health.py
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Setup

1. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your PostgreSQL password (and optionally `OPENAI_API_KEY` for future phases):
   ```powershell
   Copy-Item .env.example .env
   ```
4. Ensure PostgreSQL is running and the `mocksarthi` database exists:
   ```sql
   CREATE DATABASE mocksarthi;
   ```

## Running the Application

Start the FastAPI backend:
```powershell
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the Streamlit frontend (in a separate terminal):
```powershell
streamlit run frontend/app.py
```

## Running Tests

```powershell
pytest -v
```
