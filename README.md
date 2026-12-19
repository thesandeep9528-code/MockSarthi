# MockSarthi — Your AI Interview Companion

**A Generative AI-powered interview preparation platform for internship and fresher-level candidates, featuring Resume & JD Intelligence, a Shared AI Interview Engine across Text, Voice, and Video modes, Evidence-Based Evaluation, Adaptive Difficulty, Contextual Follow-ups, Consent-Gated Recording, and Performance Benchmarking.**

---

## 1. Project Overview

MockSarthi simulates realistic technical, coding, project-based, HR, behavioral, and scenario-based interviews tailored to a candidate's uploaded PDF resume and optional target Job Description (JD). Unlike generic chatbots or static question banks, MockSarthi pairs deterministic backend state management with structured OpenAI LLM outputs, embeddings-based hybrid matching, and multi-dimensional answer evaluation.

### Problem Statement

Students and freshers preparing for technical internships and entry-level roles often lack access to realistic, personalized mock interviews that:
- Probe their actual resume projects and technical claims instead of asking generic textbook questions.
- Adapt question difficulty based on demonstrated performance.
- Ask context-aware follow-up questions when answers are vague, incomplete, or technically inaccurate.
- Provide structured, rubric-based feedback and track readiness over time.

---

## 2. Key Features

- **Resume Intelligence (PyMuPDF + Structured LLM Output):** Validates PDFs, extracts text per page, detects scanned/empty PDFs, and builds a hallucination-guarded structured candidate profile.
- **Job Description Intelligence & Hybrid Matching:** Extracts required/preferred skills and responsibilities, computes OpenAI embedding cosine similarity + exact skill matching + LLM reasoning, and produces a weighted Job Fit Score (0–100) and preparation gap analysis.
- **Intelligent Question Generation:** Generates non-duplicate, category-specific questions across 7+ categories (`Technical`, `Project-based`, `Coding`, `Problem-solving`, `HR`, `Behavioral`, `Scenario-based`, `Mixed`) with hidden evaluation criteria.
- **Shared AI Interview Engine:** Single controller managing session state (`CREATED`, `IN_PROGRESS`, `PAUSED`, `COMPLETED`, `CANCELLED`), bounded conversation context, and one-question-at-a-time pacing across **Text**, **Voice**, and **Video** modes.
- **Answer Evaluation Engine:** Evaluates answers on 5 core dimensions (`Technical Accuracy`, `Conceptual Understanding`, `Problem-Solving & Reasoning`, `Completeness`, `Communication Clarity`) plus category-specific coding/STAR fields, excluding failed or low-confidence evaluations from aggregates.
- **Category-Wise Adaptive Difficulty:** Adjusts `Easy ↔ Medium ↔ Hard` per category using a rolling window of reliable evaluations without abrupt jumps.
- **Contextual Follow-Up Engine:** Decides whether a follow-up (`Deep-dive`, `Cross-question`, `Clarification`, `Why/How`, `Scenario`, `Challenge`, `Correction probe`, `Alternative approach`) is warranted based on the candidate's actual answer.
- **Three Unified Interview Modes:**
  - **Text Mode:** Chat-style interface with server-side timer, pause/resume, and Simulation vs. Practice feedback visibility.
  - **Voice Mode:** Browser microphone capture, OpenAI Whisper STT (`whisper-1`) with Hinglish/English support, and OpenAI TTS (`tts-1`) interviewer speech.
  - **Video Mode:** Two-person browser call layout using WebRTC peer connections, live candidate webcam, and AI interviewer panel.
- **AI Avatar & Real-Time Voice Visualizer:** Switchable SVG AI interviewer avatar (amplitude-driven mouth animation + idle/listening/thinking/speaking states) and Web Audio API voice visualizer.
- **Consent-Gated Recording & Transcripts:** Separate explicit opt-in for audio/video `MediaRecorder` capture and speaker-labeled transcripts, stored privately outside public static directories with short-lived HMAC-signed playback URLs.
- **Performance Analytics, Readiness & Practice Benchmarking:** Tracks score trends, recurring mistake patterns, evidence-gated readiness (`Insufficient Evidence`, `Needs Improvement`, `Developing`, `Interview Ready`), and internal practice benchmarks across 6 role profiles.

---

## 3. System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (Streamlit + Browser Web APIs)"]
        UI["Streamlit Panels (Resume, JD, Questions, Interview, Analytics)"]
        MicCam["Web Audio / MediaDevices / MediaRecorder"]
        WebRTCClient["WebRTC PeerConnection + SVG Avatar / Visualizer"]
    end

    subgraph Backend["FastAPI Backend (backend/app)"]
        API["REST & WebSocket Routers (/api/v1/*)"]
        Controller["Shared Interview Controller (Phase 5)"]
        Engines["GenAI & Analytics Engines"]
        Storage["Private Storage Adapter (Local / Optional S3)"]
    end

    subgraph External["External Services & Persistence"]
        PG["PostgreSQL (20 SQLAlchemy Tables)"]
        OpenAI["OpenAI API (Chat Completions, Embeddings, Whisper STT, TTS)"]
        STUN["STUN / TURN Servers (WebRTC ICE)"]
    end

    UI -->|"HTTP / JSON"| API
    MicCam -->|"Chunked Audio / MediaRecorder"| API
    WebRTCClient <-->|"Signaling"| API
    WebRTCClient <-->|"ICE / Media"| STUN
    API --> Controller
    Controller --> Engines
    Engines --> OpenAI
    API --> Storage
    Controller --> PG
    Engines --> PG
```

---

## 4. Main User Workflow

```mermaid
flowchart LR
    A["1. Upload / Select PDF Resume"] --> B["2. Optional JD Analysis & Fit Gap"]
    B --> C["3. Configure Simulation & Generate Questions"]
    C --> D["4. Start Interview (Text / Voice / Video)"]
    D --> E["5. Submit Answer (Typed or STT Transcript)"]
    E --> F["6. Evaluate Answer (Phase 6)"]
    F --> G["7. Adaptive Difficulty & Follow-up Check (Phases 7-8)"]
    G -->|"More Questions / Follow-up"| D
    G -->|"Completed"| H["8. Final Report, Consented Recording, Analytics & Benchmark"]
```

---

## 5. GenAI Architecture & Technology Stack

| Component | Technology | Rationale |
| :--- | :--- | :--- |
| **Backend API** | FastAPI + Uvicorn | Async support, native Pydantic validation, clean OpenAPI docs (disabled in production), WebSocket/signaling support. |
| **Frontend** | Streamlit + Custom HTML/JS Components | Rapid Python-first UI with embedded browser components for Web Audio, `MediaRecorder`, WebRTC, and SVG/Canvas visuals. |
| **Database** | PostgreSQL + SQLAlchemy | Relational integrity across 20 normalized tables (`resumes`, `job_descriptions`, `interview_sessions`, `answer_evaluations`, `simulation_benchmarks`, etc.). |
| **LLM & Speech** | OpenAI Python SDK | Structured JSON outputs (`gpt-4o-mini` configurable), embeddings (`text-embedding-3-small`), Whisper STT (`whisper-1`), and TTS (`tts-1`). |
| **PDF Parsing** | PyMuPDF (`fitz`) | Fast, page-aware text extraction with detection of empty or scanned PDFs. |
| **Validation** | Pydantic v2 | Strict schema validation for configuration, API contracts, and LLM structured outputs. |

### GenAI Engineering Safeguards
- **Prompt Isolation:** Prompts live in `backend/app/prompts/` separate from business logic and services.
- **Hallucination Prevention:** Resume, JD, evaluation, and follow-up prompts instruct strict grounding in source evidence; missing fields return `null` or empty lists.
- **Deterministic State Control:** The LLM never controls interview state transitions, question sequencing, or readiness scores—Python controllers and deterministic rules own state and math.
- **Bounded Context:** Conversation history uses a configurable recent turn window (`INTERVIEW_CONTEXT_WINDOW_TURNS`) with rolling summarization compatibility.

---

## 6. Database Architecture

PostgreSQL stores **20 SQLAlchemy models** initialized safely on startup via `init_db()` (`backend/app/database/init_db.py`):
- **Resume & JD:** `resumes`, `job_descriptions`, `jd_match_analyses`
- **Questions & Sessions:** `question_sets`, `questions`, `interview_sessions`, `interview_messages`, `candidate_answers`
- **Evaluation, Adaptive & Follow-ups:** `answer_evaluations`, `difficulty_decisions`, `followup_questions`
- **Voice & Video:** `voice_turns`, `video_sessions`
- **Recording & Transcripts:** `interview_recordings`, `recording_consents`, `interview_transcripts`
- **Analytics & Benchmarking:** `analytics_snapshots`, `preparation_roadmap_items`, `simulation_benchmarks` (plus session/report metadata)

---

## 7. Local Setup & Installation (Windows / VS Code)

### Prerequisites
- Python 3.11+ (tested on Python 3.14)
- PostgreSQL 15+ running locally
- An OpenAI API key (required for live LLM, embedding, STT, and TTS features)

### 1. Clone & Create Virtual Environment
```powershell
git clone https://github.com/thesandeep9528-code/MockSarthi.git
cd MockSarthi
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install Dependencies
```powershell
pip install -r requirements.txt
```
*(Optional: install `boto3` only if you configure `RECORDING_STORAGE_PROVIDER=s3`.)*

### 3. Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
Edit `.env` and set your real values:
- `POSTGRES_PASSWORD=<your_postgres_password>` (or `DATABASE_URL`)
- `OPENAI_API_KEY=<your_openai_api_key>`
- `RECORDING_TOKEN_SECRET=<random_secret_for_signed_playback_urls>`

### 4. Create PostgreSQL Database
```sql
CREATE DATABASE mocksarthi;
```
Tables are created automatically and safely on backend startup via `init_db()`.

### 5. Run Backend & Frontend
Terminal 1 (FastAPI Backend):
```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 (Streamlit Frontend):
```powershell
.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

---

## 8. Running Tests

Run all non-live regression tests (requires local PostgreSQL running; skips live OpenAI API calls):
```powershell
.venv\Scripts\pytest.exe -v -k "not test_live_"
```

Run a specific phase test suite (e.g., Phase 15 Benchmarking + UI `AppTest`):
```powershell
.venv\Scripts\pytest.exe tests\test_benchmarking.py -v -s
```

---

## 9. Deployment Guide & Production Considerations

MockSarthi is a **multi-service application** and cannot be deployed as a single standalone Streamlit script. Production deployment requires:

1. **FastAPI Backend** (e.g., Render, Railway, Fly.io, AWS ECS/EC2):
   ```bash
   uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT
   ```
   - Health check endpoint: `GET /health`
   - Set `APP_ENV=production` (automatically enforces `DEBUG=false` and disables `/docs` and `/redoc`).
   - Set `CORS_ORIGINS` to your deployed frontend origin(s).
2. **Streamlit Frontend** (e.g., Streamlit Community Cloud, Render, Docker):
   ```bash
   streamlit run frontend/app.py --server.port $PORT --server.address 0.0.0.0
   ```
   - Set `BACKEND_URL` to the deployed FastAPI HTTPS URL.
3. **Managed PostgreSQL** (e.g., Neon, Supabase, RDS, Render PostgreSQL):
   - Configure `DATABASE_URL` in backend environment variables.
4. **Private Recording Storage:**
   - Local disk storage (`storage/`) is ephemeral on most PaaS free tiers. For production recording persistence, set `RECORDING_STORAGE_PROVIDER=s3` with private bucket credentials (`RECORDING_S3_*`) and a strong `RECORDING_TOKEN_SECRET`.
5. **WebRTC STUN/TURN for Video Mode:**
   - Public STUN (`stun:stun.l.google.com:19302`) works on many home networks, **but restrictive corporate/campus NATs and firewalls require a TURN server** (`WEBRTC_TURN_URL`, `WEBRTC_TURN_USERNAME`, `WEBRTC_TURN_CREDENTIAL`).
   - Video interviews should be verified in the target HTTPS deployment environment before claiming production WebRTC reliability.
6. **Free-Tier Limitations:**
   - Free PaaS tiers often spin down on idle (causing cold-start latency on `/health` and WebSocket disconnects) and provide ephemeral local filesystems.

---

## 10. Privacy & Security Notes

- `.env`, `.streamlit/secrets.toml`, `.venv/`, and `storage/` are excluded via `.gitignore`.
- `OPENAI_API_KEY` and database credentials are never exposed to the frontend.
- Recording and transcript persistence require separate, non-preselected explicit user consent.
- Recordings are stored outside public static directories and accessed via short-lived signed tokens (`RECORDING_SIGNED_URL_TTL_SECONDS`).
- Session and resource endpoints enforce `candidate_session_id` ownership isolation (`403 Forbidden` on mismatch).

---

## 11. Known Limitations & Future Improvements

### Known Limitations
- **Scanned PDFs:** PyMuPDF supports text-based PDFs only; scanned image-only PDFs are detected and rejected because OCR is not implemented.
- **Audio/Video Recording Scope:** Browser `MediaRecorder` captures candidate audio/video streams cleanly; combined server-side mixing of AI TTS + candidate video is subject to browser `MediaStream` capabilities.
- **Avatar Lip-Sync:** The SVG AI Avatar uses Web Audio API amplitude-driven mouth movement rather than phoneme-level viseme lip-sync.
- **Internal Practice Benchmarks:** Phase 15 benchmark bands are configurable internal practice baselines and do not represent verified external employer hiring thresholds.
- **Authentication:** Candidate isolation currently uses browser/client `candidate_session_id` ownership checks rather than full OAuth/JWT user accounts.

### Future Improvements
- Full user authentication (OAuth2 / JWT) and multi-device profile sync.
- Dedicated TURN server provisioning and end-to-end production WebRTC load testing.
- OCR pipeline for scanned resumes.
- Code execution sandbox for live coding interviews.

---

## 12. Screenshots

*No static screenshot images are currently committed in this repository. All UI panels can be launched locally using the Run instructions above.*
