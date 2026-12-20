"""Streamlit frontend entry point for MockSarthi."""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
from dotenv import load_dotenv

from frontend.components.analytics_panel import render_analytics_panel
from frontend.components.hiring_drive_panel import render_hiring_drive_panel
from frontend.components.interview_panel import render_interview_panel
from frontend.components.jd_panel import render_jd_panel
from frontend.components.question_panel import render_question_panel
from frontend.components.resume_panel import render_resume_panel
from frontend.components.status_panel import render_status_panel

load_dotenv(dotenv_path=PROJECT_ROOT / ".env", override=False)

try:
    _secret_backend_url = st.secrets.get("BACKEND_URL")
except Exception:
    _secret_backend_url = None

BACKEND_URL = _secret_backend_url or os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="MockSarthi", page_icon="🎯", layout="centered")
st.title("MockSarthi — Your AI Interview Companion")
st.caption("GenAI-Powered Interview Preparation — Resume, JD, Text, Voice & Video Simulations")

render_status_panel(BACKEND_URL)
render_resume_panel(BACKEND_URL)
render_jd_panel(BACKEND_URL)
render_question_panel(BACKEND_URL)
render_hiring_drive_panel(BACKEND_URL)
render_interview_panel(BACKEND_URL)
render_analytics_panel(BACKEND_URL)
