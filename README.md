# 🎯 MockSarthi — Your AI Interview Companion

**A Generative AI-powered interview preparation platform built for students, freshers, and internship applicants—combining Resume & Job Description Intelligence, a Shared AI Interview Engine across Text, Voice, and Video modes, Rubric-Based Evaluation, Category-Wise Adaptive Difficulty, Contextual Follow-Ups, Consent-Gated Recording, Analytics, Benchmarking, and Continuous Personalization.**

---

## 📑 Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Key Features](#2-key-features)
- [3. System Architecture](#3-system-architecture)
- [4. Interview Workflow](#4-interview-workflow)
- [5. GenAI Implementation](#5-genai-implementation)
- [6. Tech Stack](#6-tech-stack)
- [7. Development Challenges & Solutions](#7-development-challenges--solutions)
- [8. Evaluation & Performance](#8-evaluation--performance)
- [9. Project Limitations](#9-project-limitations)
- [10. Future Scope](#10-future-scope)
- [11. Database Architecture](#11-database-architecture)
- [12. Local Setup & Installation](#12-local-setup--installation-windows--vs-code)
- [13. Running Tests](#13-running-tests)
- [14. Deployment Guide](#14-deployment-guide--production-considerations)
- [15. Privacy & Security](#15-privacy--security)
- [16. Screenshots](#16-screenshots)

---

## 1. Project Overview

**MockSarthi** is a full-stack Generative AI interview preparation platform designed to help **college students, freshers, and internship applicants** practice realistic technical, coding, project-based, HR, behavioral, and scenario-based interviews.

### The Problem It Solves
Students preparing for internships and entry-level engineering roles often rely on static question banks or generic chatbots that:
- Ignore the candidate's actual resume projects, tech stack, and target Job Description (JD).
- Ask disconnected questions without probing technical claims, trade-offs, or missing details.
- Fail to adapt difficulty or track recurring conceptual mistakes across sessions.

### How Generative AI & Three Interview Modes Work Together
MockSarthi pairs **deterministic Python state management** with **OpenAI structured LLM outputs, embeddings, Whisper STT, and TTS** behind a **single Shared AI Interview Engine** across three communication modes:
- 💬 **Text Mode:** Chat-style interface with server-side timer, pause/resume, and Simulation vs. Practice feedback visibility.
- 🎙️ **Voice Mode:** Browser microphone capture, OpenAI Whisper speech-to-text (English & Hinglish support), and OpenAI text-to-speech interviewer responses.
- 🎥 **Video Mode:** Two-person browser call layout using WebRTC peer connections, live candidate webcam, and a switchable AI Avatar / real-time Voice Visualizer panel.

---

## 2. Key Features

> **Status Legend:** ✅ `Implemented` = Verified end-to-end in backend/UI tests (live OpenAI calls require `OPENAI_API_KEY`) · 🟡 `Partially Implemented` = Core logic verified, live external/browser/auth scope limited · 🗓️ `Planned` = Future roadmap.

| Feature | Description | How It Works / Value Provided | Status |
| :--- | :--- | :--- | :--- |
| **Resume Intelligence** | PDF upload, validation, text extraction, and structured candidate profiling. | PyMuPDF extracts page-aware text and rejects empty/scanned PDFs; OpenAI structured output extracts skills, projects, education, and experience with hallucination guards. | `Partially Implemented` *(no OCR for scanned PDFs)* |
| **JD Intelligence & Matching** | Extracts JD requirements and compares them against a saved resume. | Combines exact skill matching, OpenAI embedding cosine similarity, and LLM reasoning to compute a weighted Job Fit Score (0–100) and gap report. | `Implemented` |
| **Personalized Question Generation** | Generates non-duplicate, role- and resume-grounded questions. | Uses category-specific prompts, lexical + semantic deduplication, coding specs, and Phase 17 personalization context (`avoid_repeating_questions`). | `Implemented` |
| **Shared Interview Modes (Text / Voice / Video)** | Unified interview engine across typing, speech, and webcam video. | A single `InterviewController` manages state (`CREATED`, `IN_PROGRESS`, `PAUSED`, `COMPLETED`, `CANCELLED`), bounded context, and pacing across all 3 modes. | `Partially Implemented` *(live TURN/HTTPS WebRTC not tested in prod)* |
| **Answer Evaluation Engine** | Multi-dimensional, rubric-backed answer scoring and feedback. | Evaluates 5 core dimensions plus coding/STAR fields using category-specific weights and hidden Phase 4 criteria; deterministic `0` for empty answers. | `Implemented` |
| **Adaptive Difficulty** | Dynamic `Easy ↔ Medium ↔ Hard` adjustment per category. | Uses a rolling window of reliable Phase 6 evaluations per category (`>= 85` step up, `< 60` step down) without jumping tiers or altering fixed modes. | `Implemented` |
| **Contextual Follow-Up Engine** | Human-like probing based on the candidate's actual answer. | Decides whether to ask a `Deep-dive`, `Cross-question`, `Clarification`, `Why/How`, `Challenge`, or `Correction probe` within strict per-session limits. | `Implemented` |
| **AI Avatar & Voice Visualizer** | Visual interviewer presence in Voice and Video modes. | Switchable SVG AI Avatar (Web Audio amplitude-driven mouth animation) and Canvas Voice Visualizer synced to TTS playback state. | `Implemented` *(amplitude-based lip-sync)* |
| **Consent-Gated Recording & Transcripts** | Private audio/video recording and speaker-labeled transcripts. | Separate explicit opt-in consent; browser `MediaRecorder` uploads to private local or S3 storage accessed via short-lived HMAC-signed URLs. | `Implemented` |
| **Performance Analytics & Readiness** | Historical trends, recurring mistakes, and readiness labels. | Excludes failed/low-confidence evaluations; detects recurring mistakes (`>= 2` occurrences) and gates readiness (`Insufficient Evidence` → `Interview Ready`). | `Implemented` |
| **Role-Specific Benchmarking** | Compares session performance against configurable role baselines. | Evaluates 6 internal practice profiles (`Python Developer`, `Backend Developer`, `GenAI Engineer`, `AI/ML Intern`, `Data Analyst`, `Software Developer`). | `Implemented` *(internal practice baselines)* |
| **Personalization Memory & Recommendations** | Cross-session memory, topic retention, and next-practice ranking. | Upserts deduplicated PostgreSQL memories (`strength`, `weakness`, `mistake`, `project`, `preference`) and tracks `Improving` / `Needs Reassessment` topics. | `Implemented` |
| **Daily Preparation Plan** | Time-budgeted daily study and mock interview planner. | Schedules weak/reassessment/JD-gap tasks within `daily_minutes`, avoids recently completed tasks, and tracks task completion status. | `Implemented` |
| **Interview History & Comparison** | Side-by-side comparison of past sessions and benchmark deltas. | Compares comparable sessions with explicit warnings when category or difficulty differs. | `Implemented` |
| **Authentication & User Isolation** | Multi-user isolation across sessions and resources. | Session-scoped routes enforce `candidate_session_id` (`403 Forbidden` on mismatch); full OAuth2/JWT accounts are not yet implemented and older Phase 2–4 routes lack `403` checks. | `Partially Implemented` |

---

## 3. System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (Streamlit + Browser Web APIs)"]
        UI["Streamlit Panels (Resume, JD, Questions, Interview, Analytics & Personalization)"]
        VoiceUI["Web Audio API & MediaDevices Mic Capture"]
        VideoUI["WebRTC PeerConnection + SVG Avatar / Voice Visualizer"]
        RecUI["Consent-Gated MediaRecorder Widget"]
    end

    subgraph Backend["FastAPI Backend (backend/app)"]
        API["REST & WebSocket Routers (/api/v1/*)"]
        Controller["Shared Interview Controller (Phase 5)"]
        ResumeJD["Resume & JD Intelligence (Phases 2-3)"]
        QGen["Question Generation & Personalization (Phases 4 & 17)"]
        EvalAdapt["Answer Evaluation, Adaptive Difficulty & Follow-Ups (Phases 6-8)"]
        AnalyticsBench["Analytics, Readiness, Benchmarking & Planner (Phases 14-15, 17)"]
        MediaSvc["Voice STT/TTS, WebRTC Signaling & Private Storage (Phases 10-13)"]
    end

    subgraph External["Persistence & External Services"]
        PG["PostgreSQL (25 SQLAlchemy Tables)"]
        OpenAI["OpenAI API (Chat Completions, Embeddings, Whisper STT, TTS)"]
        Storage["Private Storage (Local Disk / Optional S3)"]
        ICE["STUN / TURN Servers (WebRTC ICE)"]
    end

    UI -->|"HTTP / JSON"| API
    VoiceUI -->|"Audio / WebSocket"| API
    VideoUI <-->|"SDP & ICE Signaling"| API
    VideoUI <-->|"Peer Media / ICE"| ICE
    RecUI -->|"Consented Media Upload"| API

    API --> Controller
    API --> ResumeJD
    API --> QGen
    API --> AnalyticsBench
    API --> MediaSvc

    Controller --> EvalAdapt
    Controller -->|"On COMPLETED"| AnalyticsBench
    QGen -->|"Personalization Context"| AnalyticsBench

    ResumeJD --> OpenAI
    QGen --> OpenAI
    EvalAdapt --> OpenAI
    MediaSvc --> OpenAI
    MediaSvc --> Storage

    Controller --> PG
    ResumeJD --> PG
    QGen --> PG
    EvalAdapt --> PG
    AnalyticsBench --> PG
    MediaSvc --> PG
```

### 🧩 Architecture Component Summary

| Layer | Responsibility | Key Modules |
| :--- | :--- | :--- |
| **Frontend (`frontend/`)** | Interactive candidate UI, browser mic/webcam capture, WebRTC peer connection, `MediaRecorder`, and SVG/Canvas visuals. | `frontend/app.py`, `frontend/components/*` |
| **API Layer (`backend/app/api/`)** | Request validation, CORS, exception handling, REST endpoints, and Voice/Video WebSockets. | `backend/app/api/routes/*`, `backend/app/main.py` |
| **Shared Interview Engine** | Transport-independent state machine, turn management, bounded conversation context, and post-session hooks. | `backend/app/services/interview/controller.py` |
| **GenAI & Intelligence Services** | Resume/JD parsing, hybrid matching, question generation, answer evaluation, adaptive difficulty, follow-ups, STT/TTS, analytics, benchmarking, and personalization. | `backend/app/services/*`, `backend/app/prompts/*` |
| **Persistence & Storage** | 25 PostgreSQL tables via SQLAlchemy + private local/S3 file storage with signed playback URLs. | `backend/app/models/*`, `backend/app/database/*` |

---

## 4. Interview Workflow

| Step | Stage | User Action | System Action |
| :---: | :--- | :--- | :--- |
| **1** | **Resume Upload** | Uploads a text-based PDF resume (or selects a saved one). | Validates PDF header/size, extracts text with PyMuPDF, and builds a structured `CandidateProfile` via OpenAI. |
| **2** | **JD Analysis (Optional)** | Pastes a target Job Description, company, and role. | Extracts required/preferred skills, computes embedding + exact match + LLM reasoning, and generates a Fit Score (0–100) and gap report. |
| **3** | **Interview Setup** | Chooses role, target level, simulation type, category, difficulty (`Easy`/`Medium`/`Hard`/`Adaptive`), mode (`Text`/`Voice`/`Video`), and feedback visibility. | Generates a non-duplicate, personalized question set grounded in resume, JD, and Phase 17 memory/weakness context. |
| **4** | **Interview Start** | Starts the session (and optionally grants separate recording/transcript consent). | `InterviewController` transitions session to `IN_PROGRESS`, starts server-side timer, and presents the first question (plus TTS audio in Voice/Video). |
| **5** | **Answer Submission** | Submits typed answer or speaks into microphone (reviewed via Whisper STT). | Persists answer, runs Phase 6 rubric evaluation, updates Phase 7 category difficulty (if `Adaptive`), and checks Phase 8 follow-up rules. |
| **6** | **Completion & Report** | Completes all questions/time or ends the interview manually. | Auto-stops any active recording, marks session `COMPLETED`, triggers Phase 17 personalization refresh, and generates the final report. |
| **7** | **Analytics & Next Plan** | Views Analytics, Benchmark comparison, and Personalization dashboard. | Updates readiness, recurring mistakes, topic retention (`Improving` / `Needs Reassessment`), next-practice priorities, and daily preparation plan. |

---

## 5. GenAI Implementation

| GenAI Component | Technology / Approach Used | Responsibility in MockSarthi |
| :--- | :--- | :--- |
| **LLM Integration** | OpenAI Python SDK (`Chat Completions`, `gpt-4o-mini` configurable) | Powers structured resume parsing, JD extraction/reasoning, question generation, interviewer turns, answer evaluation, and contextual follow-ups. |
| **Prompt Engineering** | Modular prompt builders in `backend/app/prompts/` | Isolates system/user prompts from business logic with category-specific guides and strict anti-hallucination rules. |
| **Structured Outputs** | Pydantic v2 schemas validated against OpenAI JSON outputs | Guarantees typed, validated responses; malformed or incomplete LLM responses are rejected rather than silently stored. |
| **Hybrid Semantic Matching** | OpenAI Embeddings (`text-embedding-3-small`) + cosine similarity + exact match + LLM | Prevents false-positive skill matching by distinguishing directly demonstrated skills from weak semantic overlap or missing skills. |
| **Contextual Questioning** | Bounded conversation window + Phase 17 personalization context | Passes recent turns (`INTERVIEW_CONTEXT_WINDOW_TURNS`), weak topics, reassessment topics, and `avoid_repeating_questions` without sending unbounded history. |
| **Answer Evaluation** | Question-type evaluation strategies + deterministic Python score weighting | Separates LLM qualitative/dimension scoring from deterministic Python validation, weight checks (sum = 100), and empty-answer handling. |
| **Personalization & Planning** | Deterministic Python scoring & PostgreSQL memory/retention | Avoids unnecessary LLM calls for routine prioritization, retention tracking, and daily plan budgeting. |
| **Speech Processing** | OpenAI Whisper (`whisper-1`) STT & OpenAI TTS (`tts-1`) | Transcribes English/Hinglish candidate speech with reviewable transcripts and synthesizes natural interviewer audio. |

---

## 6. Tech Stack

| Technology | Category | Purpose | Why It Was Selected |
| :--- | :--- | :--- | :--- |
| **Python 3.11+** | Language | Core backend, frontend, and test runtime | Unified ecosystem across FastAPI, Streamlit, SQLAlchemy, PyMuPDF, and OpenAI SDK. |
| **FastAPI** | Backend Framework | REST APIs, WebSockets, OpenAPI docs, dependency injection | High performance, async WebSocket support for Voice/Video signaling, and native Pydantic integration. |
| **Uvicorn** | ASGI Server | Serves the FastAPI backend | Lightweight, production-ready ASGI server. |
| **Streamlit** | Frontend Framework | Multi-panel interactive web UI + embedded HTML/JS components | Enables rapid iteration on data/AI workflows while supporting custom browser media components. |
| **PostgreSQL** | Relational Database | Persistent storage across 25 normalized tables | Strong ACID transactions, relational integrity, and JSON column support for structured profiles/evaluations. |
| **SQLAlchemy** | ORM | Database models, relationships, and session management | Clean Pythonic data modeling and safe `init_db()` schema initialization. |
| **Pydantic** | Validation | Config management, API schemas, and LLM output validation | Enforces strict contracts at API and LLM boundaries. |
| **OpenAI Python SDK** | GenAI & Speech | Chat Completions, Embeddings, Whisper STT, and TTS | Official SDK with structured output support and configurable models. |
| **PyMuPDF (`fitz`)** | PDF Processing | Page-aware text extraction from uploaded PDFs | Fast, accurate extraction with page metadata and empty/scanned PDF detection. |
| **HTTPX & python-multipart** | HTTP / Upload | Frontend-to-backend HTTP calls and multipart PDF/audio uploads | Clean sync/async HTTP client and FastAPI file upload support. |
| **python-dotenv** | Configuration | Loads environment variables from `.env` | Keeps secrets out of source control and supports environment-based config. |
| **Pytest** | Testing | Unit, API (`TestClient`), DB, and Streamlit `AppTest` verification | Comprehensive automated regression testing across all 17 phases. |
| **Browser Web APIs** | Client Media | `MediaDevices`, Web Audio API, `MediaRecorder`, WebRTC | Standards-based browser mic/camera capture, audio visualization, and peer signaling without heavy plugins. |

---

## 7. Development Challenges & Solutions

| Challenge | Problem Encountered | Root Cause | Solution Implemented | Why the Solution Works |
| :--- | :--- | :--- | :--- | :--- |
| **1. Multi-Modal Interview Consistency** | Text, Voice, and Video modes risked diverging in question order, timer rules, or evaluation behavior. | Building separate interview loops per mode duplicates state and breaks cross-mode parity. | Built a single transport-independent `InterviewController` (`backend/app/services/interview/controller.py`) shared by all 3 modes. | One source of truth controls session states, sequencing, timers, and hooks regardless of how answers arrive. |
| **2. Real-Time Browser Media in Streamlit** | Standard Streamlit widgets (`st.file_uploader`, basic audio input) do not support continuous WebRTC calls, live audio visualization, or `MediaRecorder`. | Streamlit reruns Python scripts on interaction and lacks native WebRTC/Web Audio APIs. | Built custom HTML/JS components (`voice_capture_component.py`, `video_interview_component.py`, `ai_visual_engine.py`, `recording_component.py`) talking to FastAPI REST/WebSockets. | Browser APIs handle real-time media locally while FastAPI manages signaling, STT/TTS, and private uploads. |
| **3. Preventing False Readiness & Analytics Skew** | Failed LLM evaluations, low-confidence scores, or single-answer sessions could inflate or distort readiness and adaptive difficulty. | Naively averaging all evaluation rows mixes failed runs, outliers, and insufficient samples. | Excluded `failed` and low-confidence evaluations in `performance_service.py` and gated readiness/adaptive transitions behind minimum sample thresholds. | Ensures scores and difficulty changes reflect reliable, repeatable evidence (`Insufficient Evidence` when data is sparse). |
| **4. Idempotent Continuous Personalization** | Re-running post-interview personalization or calling refresh endpoints could double-count mistakes or duplicate memory rows. | Without tracking processed sessions and unique topic keys, repeated calls increment counters or insert duplicates. | Added `UniqueConstraint(candidate_session_id, memory_category, topic_key)` and `processed_session_ids` tracking in `personalization_service.py`. | Guarantees `on_interview_completed` is idempotent and safe against duplicate triggers. |
| **5. Production Security Defaults** | Keeping `DEBUG=true` and Swagger `/docs` enabled in production exposes internal schema/error details. | Static `.env` defaults can accidentally carry development flags into production deployments. | Updated `config.py` and `main.py` to automatically force `debug=False` and disable `/docs` and `/redoc` when `APP_ENV` is `prod` or `production`. | Protects production deployments even if `DEBUG` is omitted from environment variables. |

---

## 8. Evaluation & Performance

### 📊 Table A — Candidate Answer Evaluation Criteria

| Dimension | What MockSarthi Evaluates | Applicability |
| :--- | :--- | :--- |
| **Technical Accuracy** | Factual correctness of concepts, APIs, algorithms, and complexity claims. | All technical, coding, and project questions (weighted higher in Technical/Coding). |
| **Conceptual Understanding** | Depth of *why* and *how* rather than rote keyword matching; accepts valid alternative solutions. | All technical, project, and problem-solving questions. |
| **Problem-Solving & Reasoning** | Structured decomposition, edge-case awareness, trade-off justification, and debugging approach. | Coding, Problem-Solving, Scenario-Based, and Project-Based questions. |
| **Completeness** | Coverage of key expected points and hidden Phase 4 evaluation criteria without rewarding filler length. | All question categories. |
| **Communication Clarity** | Structure, coherence, and STAR completeness (`Situation`, `Task`, `Action`, `Result`) for behavioral answers. | All categories (STAR fields populated for HR/Behavioral). |
| **Speaking Delivery** | Speaking pace (WPM), filler word rate, and long pauses from STT timing metadata. | **Voice and Video modes only** (Text answers never receive speaking-delivery scores). |

### 🧪 Table B — Project Evaluation & Benchmarking Status

> **Measured Test Summary (Local PostgreSQL + OpenAI API):**
> - **Non-Live Regression Suite (`pytest -v -k "not test_live_"`):** `74 / 74 passed` in `37.30s` (deterministic scoring, DB persistence, API contracts, JS runtime, and Streamlit `AppTest` UI).
> - **Live OpenAI Integration Suite (`pytest -v -k "test_live_" --durations=0`):** `7 / 8 passed` in `398.40s` (`test_live_question_generation_scenarios` hit `OPENAI_MAX_TOKENS` truncation and returned `502`, demonstrating the truncation safeguard).

| Metric | Measured Data / Observed Status | How It Was Tested / Next Benchmark Step |
| :--- | :--- | :--- |
| **Question Relevance & Generation** | `2 / 2` non-live tests passed; live test hit `max_tokens` (`502` after `180.66s`, 2 attempts) | Verified via `test_question_service.py`; increase `OPENAI_MAX_TOKENS` for multi-question sets and benchmark relevance on a labeled resume+JD dataset. |
| **Evaluation Consistency & Latency** | `11 / 11` non-live tests passed; live E2E evaluation passed in `8.92s` | Verified via `test_evaluation_service.py` (deterministic weights + 11 answer profiles + live OpenAI grading). |
| **Follow-Up Relevance & Latency** | `7 / 7` non-live tests passed; live E2E follow-up passed in `33.50s` | Verified via `test_followup_engine.py` across Technical, Project, Coding, HR, and Behavioral cases. |
| **End-to-End Interview Mode Latency** | Text E2E: `21.60s` · Voice E2E (STT + TTS): `22.35s` · Video E2E: `25.98s` (all `PASSED`) | Measured across multi-turn live OpenAI sessions in `test_text_interview_mode.py`, `test_voice_interview_mode.py`, and `test_video_interview_mode.py`. |
| **JD Analysis & Matching Latency** | `3 / 3` non-live tests passed; live multi-scenario JD E2E passed in `64.25s` | Verified via `test_jd_service.py` (embedding similarity, exact match, and gap report persistence). |
| **Resume Extraction Accuracy** | `11 / 11` PDF & service validation tests passed; gold-set accuracy `Not yet benchmarked` | Verified via `test_pdf_service.py` and `test_resume_service.py`; benchmark field-level F1 against manually annotated resumes. |
| **Session Reliability & Isolation** | `74 / 74` non-live tests passed; live lifecycle & isolation test passed in `35.16s` | Verified state machine, server timer, refresh recovery, and `403` isolation (`test_interview_engine.py`). |
| **Personalization & Benchmarking** | `5 / 5` tests passed (`test_personalization.py` `3/3` in `10.26s`, `test_benchmarking.py` `2/2` in `7.99s`) | Verified deduplicated memory, daily plan budgeting, `AppTest` UI, and role benchmarking; cohort outcome lift `Not yet benchmarked`. |

---

## 9. Project Limitations

| Current Limitation | Practical Impact | Possible Future Improvement |
| :--- | :--- | :--- |
| **No OCR for Scanned PDFs** | Image-only or scanned PDF resumes are detected and rejected with an explicit message. | Integrate an OCR pipeline (e.g., Tesseract or vision-based extraction) for image PDFs. |
| **OpenAI API Cost & Dependency** | Live LLM, embedding, Whisper STT, and TTS features require a funded `OPENAI_API_KEY` and incur per-token/per-minute usage costs. | Add configurable local/open-weights fallback models or response caching for repeated static prompts. |
| **No User Authentication (JWT/OAuth)** | Candidate isolation uses client-supplied `candidate_session_id` checks (`403` on mismatch on Phase 5–17 routes); older Phase 2–4 routes lack `403` enforcement. | Add OAuth2/JWT authentication and enforce user ownership uniformly across every API router. |
| **Amplitude-Based Avatar Lip-Sync** | The SVG AI Avatar animates mouth openness from Web Audio API volume rather than phoneme-level visemes. | Integrate phoneme/viseme timestamps if a TTS provider with viseme metadata is adopted. |
| **WebRTC Requires TURN in Restrictive Networks** | Public STUN (`stun.l.google.com:19302`) may fail behind strict university/corporate NATs or firewalls. | Provision a dedicated TURN server (`WEBRTC_TURN_URL`) and test over HTTPS in the target deployment environment. |
| **Internal Practice Benchmarks Only** | Phase 15 benchmarks reflect configurable internal expectations, not verified company hiring thresholds. | Allow verified institutional or mentor-calibrated rubric imports if needed. |
| **No Live Code Execution Sandbox** | Coding answers are evaluated semantically by the LLM rather than compiled and executed against hidden unit tests. | Integrate an isolated code-runner sandbox (e.g., containerized execution) for Coding rounds. |

---

## 10. Future Scope

| Planned Enhancement | Target Value | Status |
| :--- | :--- | :--- |
| **OAuth2 / JWT Authentication** | True multi-device accounts and uniform `401`/`403` protection across all endpoints (including Phase 2–4 routes). | `Planned` |
| **Sandboxed Code Execution** | Run candidate code against real test cases and measure actual runtime/memory in Coding interviews. | `Planned` |
| **OCR Resume Pipeline** | Support scanned/image-based PDF resumes seamlessly. | `Planned` |
| **Dedicated TURN Infrastructure & HTTPS Verification** | Reliable peer-to-peer WebRTC Video interviews across restrictive campus and corporate networks. | `Planned` |
| **Phoneme-Level Avatar Lip-Sync** | Higher visual realism during Voice and Video interviews. | `Planned` |

---

## 11. Database Architecture

PostgreSQL stores **25 SQLAlchemy models** initialized safely on startup via `init_db()` (`backend/app/database/init_db.py`):
- **Resume & JD:** `resumes`, `job_description_analyses`
- **Questions & Sessions:** `question_sets`, `generated_questions`, `interview_sessions`, `interview_messages`, `interview_answers`, `interview_session_events`
- **Evaluation, Adaptive & Follow-Ups:** `answer_evaluations`, `adaptive_difficulty_states`, `adaptive_decisions`, `followup_questions`, `followup_answers`
- **Voice & Video:** `voice_turns`, `video_session_connections`
- **Recording & Transcripts:** `interview_recordings`, `interview_transcripts`
- **Analytics & Benchmarking:** `analytics_snapshots`, `preparation_roadmap_items`, `simulation_benchmarks`
- **Personalization & Planning:** `candidate_personalization_profiles`, `personalization_memories`, `topic_retention_states`, `preparation_plans`, `preparation_plan_tasks`

---

## 12. Local Setup & Installation (Windows / VS Code)

### ⚙️ Prerequisites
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

## 13. Running Tests

Run all non-live regression tests (requires local PostgreSQL running; skips live OpenAI API calls):
```powershell
.venv\Scripts\pytest.exe -v -k "not test_live_"
```

Run a specific phase test suite (e.g., Phase 17 Personalization + UI `AppTest`):
```powershell
.venv\Scripts\pytest.exe tests\test_personalization.py -v -s
```

Run live OpenAI integration tests (requires a funded `OPENAI_API_KEY` in `.env`):
```powershell
.venv\Scripts\pytest.exe -v -k "test_live_"
```

---

## 14. Deployment Guide & Production Considerations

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

## 15. Privacy & Security

- `.env`, `.streamlit/secrets.toml`, `.venv/`, and `storage/` are excluded via `.gitignore`.
- `OPENAI_API_KEY` and database credentials are never exposed to the frontend.
- Recording and transcript persistence require separate, non-preselected explicit user consent.
- Recordings are stored outside public static directories and accessed via short-lived signed tokens (`RECORDING_SIGNED_URL_TTL_SECONDS`).
- Phase 5–17 session and resource endpoints enforce `candidate_session_id` ownership isolation (`403 Forbidden` on mismatch).

---

## 16. Screenshots

*No static screenshot images are currently committed in this repository. All UI panels can be launched locally using the Run instructions above.*
