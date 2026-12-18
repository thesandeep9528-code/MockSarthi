"""Minimal status panel component for backend and database health."""

import httpx
import streamlit as st


def fetch_backend_health(backend_url: str, timeout: float = 5.0) -> tuple[bool, dict | str]:
    """Call the FastAPI /health endpoint and return (reachable, payload_or_error)."""
    url = f"{backend_url.rstrip('/')}/health"
    try:
        response = httpx.get(url, timeout=timeout)
        response.raise_for_status()
        return True, response.json()
    except httpx.HTTPError as exc:
        return False, f"HTTP request failed: {exc}"
    except Exception as exc:
        return False, f"Unexpected error: {exc}"


def render_status_panel(backend_url: str) -> None:
    """Render backend and PostgreSQL database connection status."""
    st.subheader("System Status")

    if st.button("Refresh Status"):
        st.rerun()

    reachable, result = fetch_backend_health(backend_url)

    if not reachable:
        st.error(f"Backend: Disconnected ({result})")
        st.warning("Database: Unknown (backend is unreachable)")
        return

    st.success(f"Backend: Connected ({result.get('app_name', 'MockSarthi')} - {result.get('environment', 'unknown')})")

    db_info = result.get("database", {})
    if db_info.get("connected"):
        st.success(f"Database: Connected ({db_info.get('detail', 'OK')})")
    else:
        st.error(f"Database: Disconnected ({db_info.get('detail', 'No detail')})")

    if result.get("openai_configured"):
        st.info("OpenAI API Key: Configured (ready for Phase 2)")
    else:
        st.info("OpenAI API Key: Not configured yet (optional in Phase 1)")
