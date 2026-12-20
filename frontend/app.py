"""Streamlit SaaS entry point for MockSarthi."""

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

st.set_page_config(
    page_title="MockSarthi — AI Interview Companion",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle SaaS styling: Deep Navy sidebar (#111827), Indigo (#6366F1), Teal (#14B8A6), Slate borders (#E2E8F0)
st.markdown(
    """
    <style>
      [data-testid="stSidebar"] {
        background-color: #111827;
        color: #E2E8F0;
      }
      [data-testid="stSidebar"] * {
        color: #E2E8F0;
      }
      [data-testid="stSidebar"] .stTextInput input {
        background-color: #1F2937;
        color: #FFFFFF;
        border: 1px solid #374151;
      }
      [data-testid="stSidebar"] div[role="radiogroup"] label {
        padding: 6px 10px;
        border-radius: 8px;
        margin-bottom: 2px;
      }
      [data-testid="stSidebar"] div[role="radiogroup"] label:hover {
        background-color: #1F2937;
      }
      .ms-header-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 16px;
      }
      .ms-brand-pill {
        display: inline-block;
        background: linear-gradient(135deg, #6366F1, #14B8A6);
        color: #FFFFFF;
        font-weight: 700;
        font-size: 12px;
        padding: 3px 10px;
        border-radius: 999px;
        margin-bottom: 6px;
      }
      div.stButton > button[kind="primary"] {
        background-color: #6366F1;
        border-color: #6366F1;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

if "mocksarthi_session_id" not in st.session_state:
    st.session_state["mocksarthi_session_id"] = "streamlit-local-session"

PAGES = [
    "Dashboard & System Status",
    "Resume Intelligence",
    "Job Description Analysis",
    "Question Generator",
    "AI Interview (Text / Voice / Video)",
    "5-Round Hiring Simulation",
    "Analytics & Personalization",
    "All-in-One Workspace",
]

with st.sidebar:
    st.markdown('<span class="ms-brand-pill">MOCKSARTHI AI</span>', unsafe_allow_html=True)
    st.markdown("### AI Interview Companion")
    selected_page = st.radio("Navigation", PAGES, index=0, key="ms_nav_page")

    st.divider()
    st.markdown("#### Candidate Profile")
    session_input = st.text_input(
        "Candidate Session ID",
        value=st.session_state["mocksarthi_session_id"],
        key="ms_sidebar_session_id",
        help="Isolates your resumes, interviews, recordings, analytics, and personalization.",
    )
    if session_input.strip() and session_input.strip() != st.session_state["mocksarthi_session_id"]:
        st.session_state["mocksarthi_session_id"] = session_input.strip()
        st.rerun()

    st.caption(f"Backend: `{BACKEND_URL}`")

st.markdown(
    f"""
    <div class="ms-header-card">
      <div style="font-size:20px; font-weight:700; color:#0F172A;">{selected_page}</div>
      <div style="font-size:13px; color:#64748B; margin-top:2px;">
        MockSarthi — Resume &amp; JD Intelligence, Shared Text/Voice/Video Interview Engine, 5-Round Hiring Simulation, and Continuous Personalization
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if selected_page == "Dashboard & System Status":
    render_status_panel(BACKEND_URL)
    st.info(
        "Use the left sidebar to navigate between Resume Intelligence, JD Analysis, "
        "Question Generator, Text/Voice/Video AI Interview, 5-Round Hiring Simulation, "
        "and Analytics & Personalization."
    )
elif selected_page == "Resume Intelligence":
    render_resume_panel(BACKEND_URL)
elif selected_page == "Job Description Analysis":
    render_jd_panel(BACKEND_URL)
elif selected_page == "Question Generator":
    render_question_panel(BACKEND_URL)
elif selected_page == "AI Interview (Text / Voice / Video)":
    render_interview_panel(BACKEND_URL)
elif selected_page == "5-Round Hiring Simulation":
    render_hiring_drive_panel(BACKEND_URL)
    if st.session_state.get("active_interview_id"):
        render_interview_panel(BACKEND_URL)
elif selected_page == "Analytics & Personalization":
    render_analytics_panel(BACKEND_URL)
elif selected_page == "All-in-One Workspace":
    render_status_panel(BACKEND_URL)
    render_resume_panel(BACKEND_URL)
    render_jd_panel(BACKEND_URL)
    render_question_panel(BACKEND_URL)
    render_hiring_drive_panel(BACKEND_URL)
    render_interview_panel(BACKEND_URL)
    render_analytics_panel(BACKEND_URL)
