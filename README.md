# 🎯 MockSarthi — Your AI Interview Companion

**A full-stack Generative AI interview preparation platform built for students, freshers, and internship applicants—featuring a React + TypeScript SaaS frontend (plus legacy Streamlit UI), FastAPI + PostgreSQL backend, Resume Intelligence with OpenAI Vision OCR fallback, JD Hybrid Matching, a Shared AI Interview Engine across Text, Voice, and WebRTC Video modes, 5-Round Company Hiring Simulations, Rubric-Based Evaluation, Adaptive Difficulty, Contextual Follow-Ups, Consent-Gated Recording, Analytics, Benchmarking, and Continuous Personalization.**

## 🌐 Live Deployment Links

| Service | Platform | Live URL |
| :--- | :--- | :--- |
| **React SaaS Frontend** | Vercel | https://dist-seven-snowy-18.vercel.app |
| **FastAPI Backend API** | Render | https://mocksarthi.onrender.com |
| **Backend Health Check** | Render | https://mocksarthi.onrender.com/health |
| **PostgreSQL Database** | Neon | Managed Serverless PostgreSQL *(connected to Render)* |

> *Note: Render's free tier spins down after 15 minutes of inactivity; the first request may take ~30–50 seconds to wake up.*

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

**MockSarthi** is a full-stack Generative AI interview preparation platform designed to help **college students, freshers, and internship applicants** practice realistic technical, coding, project-based, HR, behavioral, and multi-round company hiring interviews.

### The Problem It Solves
Students preparing for internships and entry-level engineering roles often rely on static question banks or generic chatbots that:
- Reject scanned/image-based PDF resumes or ignore the candidate's actual projects and target Job Description (JD).
- Ask disconnected questions without probing technical claims, trade-offs, or missing details.
- Fail to simulate realistic multi-round hiring pipelines (Online Assessment → Technical → GenAI → Project Deep Dive → HR/Managerial).
- Lack adaptive difficulty, structured rubric evaluation, and cross-session learning memory.

### How Generative AI & Three Interview Modes Work Together
MockSarthi pairs **deterministic Python state management** with **OpenAI structured LLM outputs, Vision OCR, embeddings, Whisper STT, and TTS** behind a **single Shared AI Interview Engine** and a **9-page React + TypeScript SaaS dashboard** (`frontend-web/`) across three communication modes:
- 💬 **Text Mode:** Chat-style interface with server-side timer, pause/resume, coding specs, and Simulation vs. Practice feedback visibility.
- 🎙️ **Voice Mode:** Browser microphone capture over WebSockets, OpenAI Whisper speech-to-text (English & Hinglish support), and OpenAI text-to-speech interviewer responses.
- 🎥 **Video Mode:** Two-person browser call layout using WebRTC peer connections, live candidate webcam, and a switchable SVG AI Avatar / real-time Canvas Voice Visualizer—available for both individual interviews and **Rounds 2–5 of the 5-Round Hiring Simulation**.

---

## 2. Key Features

> **Status Legend:** ✅ `Implemented` = Verified in backend/UI tests (live OpenAI calls require `OPENAI_API_KEY`) · 🟡 `Partially Implemented` = Core logic verified, live external/browser/auth scope limited · 🗓️ `Planned` = Future roadmap.

| Feature | Description | How It Works / Value Provided | Status |
| :--- | :--- | :--- | :--- |
| **React + TypeScript SaaS Frontend** | Modern 9-page web application (`frontend-web/`) alongside preserved Streamlit UI (`frontend/`). | Built with React, TypeScript, Vite, Tailwind CSS, Lucide icons, and React Router (`Dashboard`, `Resume`, `JD Analysis`, `AI Interview`, `History`, `Analytics`, `Personalization`, `Planner`, `Settings`). | ✅ `Implemented` |
| **Resume Intelligence & Vision OCR** | PDF upload, validation, text extraction, Vision OCR fallback, and structured profiling. | PyMuPDF extracts page-aware text; scanned/image PDFs automatically fall back to OpenAI Vision OCR (up to 5 pages, 180 DPI) before structured `CandidateProfile` extraction. | ✅ `Implemented` *(up to 5 pages for OCR)* |
| **JD Intelligence & Matching** | Extracts JD requirements and compares them against a saved resume. | Combines exact skill matching, OpenAI embedding cosine similarity, and LLM reasoning to compute a weighted Job Fit Score (0–100) and gap report. | ✅ `Implemented` |
| **Personalized Question Generation** | Generates non-duplicate, role- and resume-grounded questions. | Uses category-specific prompts, lexical + semantic deduplication, coding specs, and Phase 17 personalization context (`avoid_repeating_questions`). | ✅ `Implemented` |
| **Multi-Round Hiring Simulation** | Structured 5-round company recruitment workflow. | Orchestrates **R1 Online Assessment**, **R2 Technical 1**, **R3 GenAI Technical**, **R4 Project Deep Dive**, and **R5 HR/Managerial** with sequential locking and per-round `Video Call` / `Voice` / `Text` selection (R2–R5 default to Video Call in realistic preset). | ✅ `Implemented` |
| **Shared Interview Modes (Text / Voice / Video)** | Unified interview engine across typing, speech, and webcam video. | A single `InterviewController` manages state (`CREATED`, `IN_PROGRESS`, `PAUSED`, `COMPLETED`, `CANCELLED`), bounded context, and pacing across all 3 modes. | 🟡 `Partially Implemented` *(live TURN/HTTPS WebRTC not tested in prod)* |
| **Answer Evaluation Engine** | Multi-dimensional, rubric-backed answer scoring and feedback. | Evaluates 5 core dimensions plus coding/STAR fields using category-specific weights and hidden evaluation criteria; deterministic `0` for empty answers. | ✅ `Implemented` |
| **Adaptive Difficulty** | Dynamic `Easy ↔ Medium ↔ Hard` adjustment per category. | Uses a rolling window of reliable evaluations per category (`>= 85` step up, `< 60` step down) without jumping tiers or altering fixed modes. | ✅ `Implemented` |
| **Contextual Follow-Up Engine** | Human-like probing based on the candidate's actual answer. | Decides whether to ask a `Deep-dive`, `Cross-question`, `Clarification`, `Why/How`, `Challenge`, or `Correction probe` within strict per-session limits. | ✅ `Implemented` |
| **AI Avatar & Voice Visualizer** | Visual interviewer presence in Voice and Video modes. | Switchable SVG AI Avatar (Web Audio `AnalyserNode` amplitude-driven mouth animation) and Canvas Voice Visualizer synced to TTS playback state. | ✅ `Implemented` *(amplitude-based lip-sync)* |
| **Consent-Gated Recording & Transcripts** | Private audio/video recording and speaker-labeled transcripts. | Separate explicit opt-in consent; browser `MediaRecorder` uploads to private local or S3 storage accessed via short-lived HMAC-signed URLs. | ✅ `Implemented` |
| **Performance Analytics & Readiness** | Historical trends, recurring mistakes, and readiness labels. | Excludes failed/low-confidence evaluations; detects recurring mistakes (`>= 2` occurrences) and gates readiness (`Insufficient Evidence` → `Interview Ready`). | ✅ `Implemented` |
| **Role-Specific Benchmarking** | Compares session performance against configurable role baselines. | Evaluates 6 internal practice profiles (`Python Developer`, `Backend Developer`, `GenAI Engineer`, `AI/ML Intern`, `Data Analyst`, `Software Developer`). | ✅ `Implemented` *(internal practice baselines)* |
| **Personalization Memory & Recommendations** | Cross-session memory, topic retention, and next-practice ranking. | Upserts deduplicated PostgreSQL memories (`strength`, `weakness`, `mistake`, `project`, `preference`) and tracks `Improving` / `Needs Reassessment` topics. | ✅ `Implemented` |
| **Daily Preparation Plan** | Time-budgeted daily study and mock interview planner. | Schedules weak/reassessment/JD-gap tasks within `daily_minutes`, avoids recently completed tasks, and tracks task completion status. | ✅ `Implemented` |
| **Interview History & Comparison** | Side-by-side comparison of past sessions, recordings, and transcripts. | Compares comparable sessions with explicit warnings when category or difficulty differs, and plays/deletes saved recordings. | ✅ `Implemented` |
| **Authentication & User Isolation** | Multi-user isolation across sessions and resources. | Session-scoped routes enforce `candidate_session_id` (`403 Forbidden` on mismatch); full OAuth2/JWT accounts are not yet implemented and older resume/JD/question routes lack `403` checks. | 🟡 `Partially Implemented` |

---

## 3. System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (React + TypeScript + Vite + Tailwind | Legacy Streamlit Preserved)"]
        UI["9 SaaS Pages (Dashboard, Resume, JD, Interview, History, Analytics, Personalization, Planner, Settings)"]
        DriveUI["5-Round Hiring Simulation UI (Per-Round Video/Voice/Text)"]
        VoiceUI["Web Audio API & MediaRecorder Mic Capture"]
        VideoUI["WebRTC PeerConnection + SVG Avatar / Voice Visualizer"]
        RecUI["Consent-Gated MediaRecorder Widget"]
    end

    subgraph Backend["FastAPI Backend (backend/app)"]
        API["15 REST & WebSocket Routers (/api/v1/*)"]
        Controller["Shared Interview Controller"]
        Hiring["Multi-Round Hiring Drive Service"]
        ResumeJD["Resume (PyMuPDF + Vision OCR) & JD Hybrid Matching"]
        QGen["Question Generation & Personalization Context"]
        EvalAdapt["Answer Evaluation, Adaptive Difficulty & Follow-Ups"]
        AnalyticsBench["Analytics, Readiness, Benchmarking & Daily Planner"]
        MediaSvc["Voice STT/TTS, WebRTC Signaling & Private Storage"]
    end

    subgraph External["Persistence & External Services"]
        PG["PostgreSQL (27 SQLAlchemy Tables)"]
        OpenAI["OpenAI API (Chat, Vision OCR, Embeddings, Whisper STT, TTS)"]
        Storage["Private Storage (Local Disk / Optional S3)"]
        ICE["STUN / TURN Servers (WebRTC ICE)"]
    end

    UI -->|"HTTP / JSON (Vite Proxy)"| API
    DriveUI -->|"Round Start / Advance"| API
    VoiceUI -->|"Audio / WebSocket"| API
    VideoUI <-->|"SDP & ICE Signaling"| API
    VideoUI <-->|"Peer Media / ICE"| ICE
    RecUI -->|"Consented Media Upload"| API

    API --> Controller
    API --> Hiring
    API --> ResumeJD
    API --> QGen
    API --> AnalyticsBench
    API --> MediaSvc

    Hiring -->|"Reuses"| Controller
    Hiring -->|"Lazy Round Qs"| QGen
    Controller --> EvalAdapt
    Controller -->|"On COMPLETED"| AnalyticsBench
    QGen -->|"Personalization Context"| AnalyticsBench

    ResumeJD --> OpenAI
    QGen --> OpenAI
    EvalAdapt --> OpenAI
    MediaSvc --> OpenAI
    MediaSvc --> Storage

    Controller --> PG
    Hiring --> PG
    ResumeJD --> PG
    QGen --> PG
    EvalAdapt --> PG
    AnalyticsBench --> PG
    MediaSvc --> PG
```

### 🧩 Architecture Component Summary

| Layer | Responsibility | Key Modules |
| :--- | :--- | :--- |
| **React SaaS Frontend (`frontend-web/`)** | Production-style 9-page UI, collapsible Deep Navy sidebar, native WebRTC, Web Audio, `MediaRecorder`, and SVG/Canvas visuals. | `frontend-web/src/pages/*`, `frontend-web/src/components/*` |
| **Legacy Frontend (`frontend/`)** | Original Streamlit interface preserved during transition. | `frontend/app.py`, `frontend/components/*` |
| **API Layer (`backend/app/api/`)** | Request validation, CORS, exception handling, 15 REST routers, and Voice/Video WebSockets. | `backend/app/api/routes/*`, `backend/app/main.py` |
| **Shared Interview & Hiring Layer** | Transport-independent interview state machine, turn management, bounded context, and 5-round hiring drive orchestration. | `backend/app/services/interview/controller.py`, `hiring_drive_service.py` |
| **GenAI & Intelligence Services** | PDF/Vision OCR, JD matching, question generation, evaluation, adaptive difficulty, follow-ups, STT/TTS, analytics, benchmarking, and personalization. | `backend/app/services/*`, `backend/app/prompts/*` |
| **Persistence & Storage** | 27 PostgreSQL tables via SQLAlchemy + private local/S3 file storage with signed playback URLs. | `backend/app/models/*`, `backend/app/database/*` |

---

## 4. Interview Workflow

| Step | Stage | User Action | System Action |
| :---: | :--- | :--- | :--- |
| **1** | **Resume Upload** | Uploads a text-based or scanned PDF resume (or selects a saved one). | Validates PDF header/size, extracts text with PyMuPDF (or falls back to OpenAI Vision OCR for image PDFs), and builds a structured `CandidateProfile`. |
| **2** | **JD Analysis (Optional)** | Pastes a target Job Description, company, and role. | Extracts required/preferred skills, computes embedding + exact match + LLM reasoning, and generates a Fit Score (0–100) and gap report. |
| **3** | **Interview or 5-Round Setup** | Chooses Individual Interview (`Text`/`Voice`/`Video`) or **5-Round Hiring Simulation** (`Realistic: R1 Text OA + R2–R5 Video Call`). | Generates non-duplicate, personalized questions grounded in resume, JD, and personalization memory (generated lazily per round in 5-round mode). |
| **4** | **Interview Start** | Joins Text chat, Voice mic, or Video Call (and optionally grants separate recording/transcript consent). | `InterviewController` transitions session to `IN_PROGRESS`, starts server-side timer, initializes WebRTC signaling (in Video), and delivers Q1 + TTS audio. |
| **5** | **Answer Submission** | Submits typed answer or speaks into microphone (reviewed via Whisper STT). | Persists answer, runs rubric evaluation, updates category difficulty (if `Adaptive`), and checks contextual follow-up rules. |
| **6** | **Completion & Round Sync** | Ends or completes the session (and clicks `Sync & Unlock Next` in 5-round drives). | Auto-stops any active recording, marks session `COMPLETED`, triggers personalization refresh, scores the round, and unlocks the next round. |
| **7** | **Analytics & Next Plan** | Inspects History, Analytics, Personalization, and Preparation Planner pages. | Updates readiness, recurring mistakes, topic retention (`Improving` / `Needs Reassessment`), next-practice priorities, and daily preparation tasks. |

---

## 5. GenAI Implementation

| GenAI Component | Technology / Approach Used | Responsibility in MockSarthi |
| :--- | :--- | :--- |
| **LLM Integration** | OpenAI Python SDK (`Chat Completions`, `gpt-4o-mini` configurable) | Powers structured resume parsing, JD extraction/reasoning, question generation, interviewer turns, answer evaluation, and contextual follow-ups. |
| **Vision OCR Fallback** | PyMuPDF (`get_pixmap` 180 DPI) + OpenAI Vision (`image_url`) | Automatically transcribes scanned/image-only PDF resumes (up to 5 pages) verbatim when selectable text is below threshold. |
| **Prompt Engineering** | Modular prompt builders in `backend/app/prompts/` | Isolates system/user prompts from business logic with category-specific guides and strict anti-hallucination rules. |
| **Structured Outputs** | Pydantic v2 schemas validated against OpenAI JSON outputs | Guarantees typed, validated responses; malformed or incomplete LLM responses are rejected rather than silently stored. |
| **Hybrid Semantic Matching** | OpenAI Embeddings (`text-embedding-3-small`) + cosine similarity + exact match + LLM | Prevents false-positive skill matching by distinguishing directly demonstrated skills from weak semantic overlap or missing skills. |
| **Contextual Questioning** | Bounded conversation window + personalization context | Passes recent turns (`INTERVIEW_CONTEXT_WINDOW_TURNS`), weak topics, reassessment topics, and `avoid_repeating_questions` without sending unbounded history. |
| **Answer Evaluation** | Question-type evaluation strategies + deterministic Python score weighting | Separates LLM qualitative/dimension scoring from deterministic Python validation, weight checks (sum = 100), and empty-answer handling. |
| **Personalization & Planning** | Deterministic Python scoring & PostgreSQL memory/retention | Avoids unnecessary LLM calls for routine prioritization, retention tracking, round progression, and daily plan budgeting. |
| **Speech Processing** | OpenAI Whisper (`whisper-1`) STT & OpenAI TTS (`tts-1`) | Transcribes English/Hinglish candidate speech with reviewable transcripts and synthesizes natural interviewer audio. |

---

## 6. Tech Stack

| Technology | Category | Purpose | Why It Was Selected |
| :--- | :--- | :--- | :--- |
| **React 19 + TypeScript** | Frontend UI | Production SaaS web app (`frontend-web/`) across 9 dedicated pages | Component modularity, strict type safety, and native browser media/WebRTC state management without script-rerun limitations. |
| **Vite + Tailwind CSS v4** | Build & Styling | Fast dev/build tooling, `/api` + WS proxy, and utility-first SaaS design system | Sub-2s production builds and consistent `#111827` / `#6366F1` / `#14B8A6` design tokens. |
| **React Router + Lucide React** | Navigation & Icons | 9-route SPA navigation, collapsible sidebar, and clean SaaS iconography | Standard client-side routing with crisp, lightweight vector icons. |
| **Python 3.11+ & FastAPI** | Backend API | 15 REST routers, WebSockets, OpenAPI docs (disabled in prod), dependency injection | High performance, async WebSocket support for Voice/Video signaling, and native Pydantic integration. |
| **Uvicorn** | ASGI Server | Serves the FastAPI backend | Lightweight, production-ready ASGI server. |
| **PostgreSQL + SQLAlchemy** | Database & ORM | Persistent storage across 27 normalized tables | Strong ACID transactions, relational integrity, and JSON column support for structured profiles/evaluations. |
| **Pydantic** | Validation | Config management, API schemas, and LLM output validation | Enforces strict contracts at API and LLM boundaries. |
| **OpenAI Python SDK** | GenAI & Speech | Chat Completions, Vision OCR, Embeddings, Whisper STT, and TTS | Official SDK with structured output support and configurable models. |
| **PyMuPDF (`fitz`)** | PDF Processing | Page-aware text extraction and PNG rendering for Vision OCR fallback | Fast extraction with page metadata and rasterization for scanned PDFs. |
| **Streamlit (Legacy)** | Legacy UI | Original rapid-prototype UI preserved in `frontend/` | Kept intact during migration for backward compatibility and `AppTest` regression coverage. |
| **Pytest** | Testing | Unit, API (`TestClient`), DB, Node.js JS runtime, and `AppTest` verification | Comprehensive automated regression testing across backend and media logic. |
| **Browser Web APIs** | Client Media | `MediaDevices`, Web Audio API, `MediaRecorder`, WebRTC (`RTCPeerConnection`) | Standards-based browser mic/camera capture, audio visualization, and peer signaling without heavy plugins. |

---

## 7. Development Challenges & Solutions

| Challenge | Problem Encountered | Root Cause | Solution Implemented | Why the Solution Works |
| :--- | :--- | :--- | :--- | :--- |
| **1. Scanned / Image-Only PDF Resumes** | Candidates uploading Canva/image-exported PDFs received `422` errors with 0 extractable text. | PyMuPDF's `get_text()` only reads embedded text layers, not rasterized images or vector drawings. | Added `ocr_eligible` detection in `pdf_service.py` and automatic OpenAI Vision OCR fallback (`extract_text_via_openai_vision_ocr`) in `resume_service.py`. | Renders pages via PyMuPDF at 180 DPI and transcribes verbatim text without requiring native Tesseract binaries. |
| **2. Multi-Modal & Multi-Round Parity** | Text, Voice, Video, and 5-Round Hiring Drives risked diverging in state, timers, or evaluation rules. | Separate loops per mode/round duplicate state and break analytics consistency. | Built a single `InterviewController` shared by all 3 modes and wrapped it with `hiring_drive_service.py` for 5-round progression + per-round mode selection (Rounds 2–5 Video Call). | One source of truth controls session states, sequencing, timers, and evaluations across every mode and round. |
| **3. Migrating Real-Time Media from Streamlit to React** | Streamlit reruns scripts on interactions and required HTML/JS iframe hacks for WebRTC, Web Audio, and `MediaRecorder`. | Stateful media streams (`MediaStream`, `RTCPeerConnection`, `WebSocket`) belong in a persistent SPA lifecycle. | Built native React TypeScript components (`VoiceInterviewPanel`, `VideoInterviewPanel`, `AiVisualPanel`, `RecordingControls`) wired directly to existing FastAPI WebSockets. | Eliminates iframe/rerun resets while reusing 100% of the existing FastAPI backend. |
| **4. Idempotent Continuous Personalization** | Re-running post-interview personalization could double-count mistakes or duplicate memory rows. | Without tracking processed sessions and unique topic keys, repeated calls increment counters or insert duplicates. | Added `UniqueConstraint(candidate_session_id, memory_category, topic_key)` and `processed_session_ids` tracking in `personalization_service.py`. | Guarantees `on_interview_completed` is idempotent and safe against duplicate triggers. |
| **5. Production Security Defaults** | Keeping `DEBUG=true` and Swagger `/docs` enabled in production exposes internal schema/error details. | Static `.env` defaults can accidentally carry development flags into production deployments. | Updated `config.py` and `main.py` to force `debug=False` and disable `/docs` and `/redoc` when `APP_ENV` is `prod` or `production`. | Protects production deployments even if `DEBUG` is omitted from environment variables. |

---

## 8. Evaluation & Performance

### 📊 Table A — Candidate Answer Evaluation Criteria

| Dimension | What MockSarthi Evaluates | Applicability |
| :--- | :--- | :--- |
| **Technical Accuracy** | Factual correctness of concepts, APIs, algorithms, and complexity claims. | All technical, coding, and project questions (weighted higher in Technical/Coding). |
| **Conceptual Understanding** | Depth of *why* and *how* rather than rote keyword matching; accepts valid alternative solutions. | All technical, project, and problem-solving questions. |
| **Problem-Solving & Reasoning** | Structured decomposition, edge-case awareness, trade-off justification, and debugging approach. | Coding, Problem-Solving, Scenario-Based, and Project-Based questions. |
| **Completeness** | Coverage of key expected points and hidden evaluation criteria without rewarding filler length. | All question categories. |
| **Communication Clarity** | Structure, coherence, and STAR completeness (`Situation`, `Task`, `Action`, `Result`) for behavioral answers. | All categories (STAR fields populated for HR/Behavioral). |
| **Speaking Delivery** | Speaking pace (WPM), filler word rate, and long pauses from STT timing metadata. | **Voice and Video modes only** (Text answers never receive speaking-delivery scores). |

### 🧪 Table B — Project Evaluation & Benchmarking Status

> **Measured Build & Test Summary (Local PostgreSQL + Vite + OpenAI API):**
> - **Backend Non-Live Regression Suite (`pytest -v -k "not test_live_"`):** `77 / 77 passed` in `42.57s` (includes PDF + Vision OCR, JD matching, evaluation, adaptive difficulty, follow-ups, text/voice/video signaling, recording/S3, analytics, benchmarking, personalization, and 5-round hiring drives).
> - **React TypeScript Production Build (`npm --prefix frontend-web run build`):** `Passed` in `1.40s` (`tsc -b && vite build`, zero TypeScript errors).
> - **Live OpenAI Integration Suite (`pytest -v -k "test_live_" --durations=0`):** `7 / 8 passed` in `398.40s` (`test_live_question_generation_scenarios` hit `OPENAI_MAX_TOKENS` truncation and returned `502`, demonstrating the truncation safeguard).

| Metric | Measured Data / Observed Status | How It Was Tested / Next Benchmark Step |
| :--- | :--- | :--- |
| **Question Relevance & Generation** | `2 / 2` non-live tests passed; live test hit `max_tokens` (`502` after `180.66s`, 2 attempts) | Verified via `test_question_service.py`; increase `OPENAI_MAX_TOKENS` for multi-question sets and benchmark relevance on a labeled dataset. |
| **Evaluation Consistency & Latency** | `11 / 11` non-live tests passed; live E2E evaluation passed in `8.92s` | Verified via `test_evaluation_service.py` (deterministic weights + 11 answer profiles + live OpenAI grading). |
| **Follow-Up Relevance & Latency** | `7 / 7` non-live tests passed; live E2E follow-up passed in `33.50s` | Verified via `test_followup_engine.py` across Technical, Project, Coding, HR, and Behavioral cases. |
| **End-to-End Interview Mode Latency** | Text E2E: `21.60s` · Voice E2E (STT + TTS): `22.35s` · Video E2E: `25.98s` (all `PASSED`) | Measured across multi-turn live OpenAI sessions in `test_text_interview_mode.py`, `test_voice_interview_mode.py`, and `test_video_interview_mode.py`. |
| **Multi-Round Hiring Simulation** | `2 / 2` tests passed in `8.28s` (`test_hiring_drive.py`) | Verified 5-round creation, lock enforcement (`409`), per-round `text`/`voice`/`video` launch, advancement, report, and `403` isolation. |
| **Resume Extraction & Vision OCR** | `12 / 12` PDF, service & Vision OCR fallback tests passed in `1.51s`; gold-set accuracy `Not yet benchmarked` | Verified via `test_pdf_service.py` and `test_resume_service.py`; benchmark field-level F1 against manually annotated resumes. |
| **Session Reliability & Isolation** | `77 / 77` non-live tests passed; live lifecycle & isolation test passed in `35.16s` | Verified state machine, server timer, refresh recovery, and `403` isolation (`test_interview_engine.py`). |
| **Personalization & Benchmarking** | `5 / 5` tests passed (`test_personalization.py` `3/3` in `10.26s`, `test_benchmarking.py` `2/2` in `7.99s`) | Verified deduplicated memory, daily plan budgeting, `AppTest` UI, and role benchmarking; cohort outcome lift `Not yet benchmarked`. |

---

## 9. Project Limitations

| Current Limitation | Practical Impact | Possible Future Improvement |
| :--- | :--- | :--- |
| **Vision OCR Page Cap & API Dependency** | Scanned PDF OCR processes up to 5 pages and requires a configured `OPENAI_API_KEY`. | Add local Tesseract OCR option or configurable higher page limits. |
| **OpenAI API Cost & Dependency** | Live LLM, Vision OCR, embedding, Whisper STT, and TTS features require a funded `OPENAI_API_KEY`. | Add configurable local/open-weights fallback models or prompt caching. |
| **No User Authentication (JWT/OAuth)** | Candidate isolation uses client-supplied `candidate_session_id` checks (`403` on mismatch on session-scoped routes); older resume/JD/question routes lack `403` enforcement. | Add OAuth2/JWT authentication and enforce user ownership uniformly across every API router. |
| **Amplitude-Based Avatar Lip-Sync** | The SVG AI Avatar animates mouth openness from Web Audio API volume rather than phoneme-level visemes. | Integrate phoneme/viseme timestamps if a TTS provider with viseme metadata is adopted. |
| **WebRTC Requires TURN in Restrictive Networks** | Public STUN (`stun.l.google.com:19302`) may fail behind strict university/corporate NATs or firewalls. | Provision a dedicated TURN server (`WEBRTC_TURN_URL`) and test over HTTPS in the target deployment environment. |
| **Internal Practice Benchmarks Only** | Role benchmarks reflect configurable internal expectations, not verified company hiring thresholds. | Allow verified institutional or mentor-calibrated rubric imports if needed. |
| **No Live Code Execution Sandbox** | Coding answers are evaluated semantically by the LLM rather than compiled and executed against hidden unit tests. | Integrate an isolated code-runner sandbox for Coding rounds. |

---

## 10. Future Scope

| Planned Enhancement | Target Value | Status |
| :--- | :--- | :--- |
| **OAuth2 / JWT Authentication** | True multi-device accounts and uniform `401`/`403` protection across all endpoints. | 🗓️ `Planned` |
| **Sandboxed Code Execution** | Run candidate code against real test cases and measure actual runtime/memory in Coding rounds. | 🗓️ `Planned` |
| **Dedicated TURN Infrastructure & HTTPS Verification** | Reliable peer-to-peer WebRTC Video interviews across restrictive campus and corporate networks. | 🗓️ `Planned` |
| **Phoneme-Level Avatar Lip-Sync** | Higher visual realism during Voice and Video interviews. | 🗓️ `Planned` |
| **React E2E Browser Automation (Playwright)** | Automated UI/media smoke coverage across all 9 React SaaS routes. | 🗓️ `Planned` |

---

## 11. Database Architecture

PostgreSQL stores **27 SQLAlchemy models** initialized safely on startup via `init_db()` (`backend/app/database/init_db.py`):
- **Resume & JD:** `resumes`, `job_description_analyses`
- **Questions & Sessions:** `question_sets`, `generated_questions`, `interview_sessions`, `interview_messages`, `interview_answers`, `interview_session_events`
- **Multi-Round Hiring Drives:** `hiring_drives`, `hiring_rounds`
- **Evaluation, Adaptive & Follow-Ups:** `answer_evaluations`, `adaptive_difficulty_states`, `adaptive_decisions`, `followup_questions`, `followup_answers`
- **Voice & Video:** `voice_turns`, `video_session_connections`
- **Recording & Transcripts:** `interview_recordings`, `interview_transcripts`
- **Analytics & Benchmarking:** `analytics_snapshots`, `preparation_roadmap_items`, `simulation_benchmarks`
- **Personalization & Planning:** `candidate_personalization_profiles`, `personalization_memories`, `topic_retention_states`, `preparation_plans`, `preparation_plan_tasks`

---

## 12. Local Setup & Installation (Windows / VS Code)

### ⚙️ Prerequisites
- Python 3.11+ (tested on Python 3.14)
- Node.js 20+ and npm (tested on Node v24.16.0 / npm 11.13.0) for `frontend-web/`
- PostgreSQL 15+ running locally
- An OpenAI API key (required for live LLM, Vision OCR, embedding, STT, and TTS features)

### 1. Clone & Create Python Virtual Environment
```powershell
git clone https://github.com/thesandeep9528-code/MockSarthi.git
cd MockSarthi
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install Backend & Frontend Dependencies
```powershell
pip install -r requirements.txt
npm --prefix frontend-web install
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
Tables (all 27) are created automatically and safely on backend startup via `init_db()`.

### 5. Run Backend & Frontend
Terminal 1 (FastAPI Backend — required):
```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 (React SaaS Frontend — recommended):
```powershell
npm --prefix frontend-web run dev -- --host 127.0.0.1 --port 5173
```

Terminal 3 (Optional Legacy Streamlit Frontend):
```powershell
.venv\Scripts\python.exe -m streamlit run frontend/app.py
```

---

## 13. Running Tests

Run all backend non-live regression tests (requires local PostgreSQL running; skips live OpenAI API calls):
```powershell
.venv\Scripts\pytest.exe -v -k "not test_live_"
```

Run the React + TypeScript production build check:
```powershell
npm --prefix frontend-web run build
```

Run multi-round hiring simulation tests:
```powershell
.venv\Scripts\pytest.exe tests\test_hiring_drive.py -v
```

Run live OpenAI integration tests (requires a funded `OPENAI_API_KEY` in `.env`):
```powershell
.venv\Scripts\pytest.exe -v -k "test_live_"
```

---

## 14. Deployment Guide & Production Considerations

MockSarthi is a **multi-service application** and cannot be deployed as a single standalone script. Production deployment requires:

1. **FastAPI Backend** (e.g., Render, Railway, Fly.io, AWS ECS/EC2):
   ```bash
   uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT
   ```
   - Health check endpoint: `GET /health`
   - Set `APP_ENV=production` (automatically enforces `DEBUG=false` and disables `/docs` and `/redoc`).
   - Set `CORS_ORIGINS` to your deployed frontend origin(s).
2. **React SaaS Frontend (`frontend-web/`)** (e.g., Vercel, Netlify, Cloudflare Pages, Nginx):
   - Build command: `npm --prefix frontend-web run build` (outputs `frontend-web/dist/`)
   - Set `VITE_BACKEND_URL` to your deployed FastAPI HTTPS URL (used by `api.ts` for REST and `wss://` WebSockets).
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

- `.env`, `.streamlit/secrets.toml`, `.venv/`, `node_modules/`, `frontend-web/dist/`, and `storage/` are excluded via `.gitignore`.
- `OPENAI_API_KEY` and database credentials are never exposed to either frontend.
- Recording and transcript persistence require separate, non-preselected explicit user consent.
- Recordings are stored outside public static directories and accessed via short-lived signed tokens (`RECORDING_SIGNED_URL_TTL_SECONDS`).
- Session, recording, analytics, benchmark, personalization, and hiring-drive endpoints enforce `candidate_session_id` ownership isolation (`403 Forbidden` on mismatch).

---

## 16. Screenshots

*No static screenshot images are currently committed in this repository. Both the React SaaS UI (`http://127.0.0.1:5173`) and legacy Streamlit UI (`http://127.0.0.1:8501`) can be launched locally using the Run instructions above.*
