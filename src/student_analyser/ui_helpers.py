"""Small Streamlit-specific helpers: session state, caching, formatting, password gate."""

from __future__ import annotations

import os

import streamlit as st

from student_analyser.config import APP_PASSWORD_ENV_VAR
from student_analyser.models import ParsedTerm
from student_analyser.parser import parse_workbook

SESSION_KEYS = [
    "academic_year",
    "class_name",
    "parsed_terms",
    "match_result",
    "combined_df",
    "student_summary",
    "subject_summary",
    "overview",
    "cross_term_issues",
    "analysis_ready",
]


def humanize_subject(code: str | None) -> str:
    if not code:
        return ""
    return code.replace("_", " ").title()


def format_score(value) -> str:
    if value is None:
        return "—"
    try:
        if value != value:  # NaN
            return "—"
        return f"{value:.1f}"
    except TypeError:
        return "—"


def format_percentage(value) -> str:
    if value is None:
        return "—"
    try:
        if value != value:
            return "—"
        return f"{value * 100:.0f}%"
    except TypeError:
        return "—"


def init_session_state() -> None:
    if "analysis_ready" not in st.session_state:
        st.session_state["analysis_ready"] = False
    if "uploader_nonce" not in st.session_state:
        st.session_state["uploader_nonce"] = 0
    for key in SESSION_KEYS:
        if key not in st.session_state:
            st.session_state[key] = None
    if st.session_state.get("academic_year") is None:
        st.session_state["academic_year"] = ""
    if st.session_state.get("class_name") is None:
        st.session_state["class_name"] = ""


def clear_session() -> None:
    for key in SESSION_KEYS:
        st.session_state[key] = None
    st.session_state["analysis_ready"] = False
    st.session_state["academic_year"] = ""
    st.session_state["class_name"] = ""
    # Bumping the nonce changes the uploader widgets' keys, which discards their
    # previously-selected files -- otherwise Streamlit keeps file bytes in the widget's
    # own state even after session_state data is cleared (Section 18: clear-session must
    # remove current data).
    st.session_state["uploader_nonce"] = st.session_state.get("uploader_nonce", 0) + 1


@st.cache_data(show_spinner=False)
def parse_uploaded_file(
    file_bytes: bytes, *, filename: str, term: str, academic_year: str, class_name: str
) -> ParsedTerm:
    """Cached wrapper around parser.parse_workbook, keyed by file bytes + the inputs that
    affect its output. Session-scoped like everything else in Streamlit's per-session cache;
    never shared across users' actual uploaded content beyond the process-wide LRU cache that
    Streamlit itself manages by content hash.
    """
    return parse_workbook(file_bytes, filename=filename, term=term, academic_year=academic_year, class_name=class_name)


def get_configured_password() -> str | None:
    try:
        if APP_PASSWORD_ENV_VAR in st.secrets:
            value = st.secrets[APP_PASSWORD_ENV_VAR]
            if value:
                return str(value)
    except Exception:
        pass
    env_value = os.environ.get(APP_PASSWORD_ENV_VAR)
    return env_value or None


def password_gate() -> bool:
    """Returns True if the app should render. Shows a simple password form otherwise.

    MVP-level protection only, per the spec -- not full school-grade authentication.
    """
    configured = get_configured_password()
    if not configured:
        return True

    if st.session_state.get("_authenticated"):
        return True

    st.title("Student Performance Analyser")
    st.info("This app is password-protected. Enter the access password to continue.")
    with st.form("password_form"):
        entered = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Enter")
    if submitted:
        if entered == configured:
            st.session_state["_authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password.")
    return False
