# ==================================================
# Supervisor Portal (works standalone or via combined.py)
# ==================================================
from __future__ import annotations

import streamlit as st
import pandas as pd
from datetime import date

from helpers import (
    api_get, api_login, api_logout, get_fullview, normalize_records, _ss, logout_and_rerun
)

# --- SAFE IMPORTS for sibling modules (no __init__.py needed) ---
try:
    # When imported as views.supervisor_app.app (combined portal)
    from views.supervisor_app import (
        dashboard as sv_dashboard,
        pending as sv_pending,
        team as sv_team,
        calendar_view as sv_cal,
        history as sv_history,
        supervisor_own as sv_own,
    )
except Exception:
    # Fallback when running app.py directly
    import importlib.util, os, sys
    _DIR = os.path.dirname(__file__)
    if _DIR not in sys.path:
        sys.path.insert(0, _DIR)

    def _load(mod_name: str):
        p = os.path.join(_DIR, f"{mod_name}.py")
        spec = importlib.util.spec_from_file_location(mod_name, p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore
        return mod

    sv_dashboard   = _load("dashboard")
    sv_pending     = _load("pending")
    sv_team        = _load("team")
    sv_cal         = _load("calendar_view")
    sv_history     = _load("history")
    sv_own         = _load("supervisor_own")


def _logout_and_rerun():
    try:
        api_logout()
    except Exception:
        pass
    st.success("✅ You have logged out.")
    st.rerun()
    
def _as_df(data) -> pd.DataFrame:
    """Coerce API output (list/dict/None) into a DataFrame."""
    if data is None:
        return pd.DataFrame()
    if isinstance(data, pd.DataFrame):
        return data
    if isinstance(data, dict):
        return pd.DataFrame([data])
    if isinstance(data, list):
        # Prefer your project-wide normalizer if items are dict-like
        if data and isinstance(data[0], dict):
            try:
                return normalize_records(data)
            except Exception:
                return pd.DataFrame(data)
        # fallback for list of scalars
        return pd.DataFrame({"value": data})
    return pd.DataFrame()

def _ensure_base_state():
    """Seed session keys if missing (safe when embedded)."""
    _ss("backend_url", "http://localhost:8000")
    _ss("http_session", None)
    _ss("logged_in", False)
    _ss("username", None)
    _ss("role", None)
    _ss("main_view", "📊 Dashboard")
    _ss("remarks", {})
    _ss("cal_mode", "Month")
    _ss("cal_ref", date.today())
    _ss("max_off_per_day", 2)

def _fetch_data() -> pd.DataFrame:
    """
    Fetch supervisor fullview data from backend.
    Always return a pandas DataFrame (never a list/dict/None).
    """
    try:
        data = get_fullview()  # usually returns list[dict]
        df = normalize_records(data)
        if df is not None and not df.empty:
            return df
    except Exception as e:
        print(f"⚠️ _fetch_data error: {e}")

    # Fallback: return an empty DataFrame instead of list
    return pd.DataFrame()


def _render_body():
    RAW = _fetch_data()
    RAW = RAW.copy()
    RAW = RAW.where(pd.notna(RAW), None)
    # right before your tab switch (or immediately after computing `nav`)
    intent = st.session_state.pop("nav_intent", None)
    if intent == "pending":
        nav = "⏳ Pending Approvals"  # make sure this matches your actual tab label

    st.title("Supervisor Portal")
    nav = st.segmented_control(
        "Navigate",
        ["📊 Dashboard", "⏳ Pending Approvals", "👥 Team Overview", "📅 Calendar", "📋 History", "👤 My Stats"],
        key="sv_main_view",
    )

    if nav == "📊 Dashboard":
        # Call the supervisor dashboard entrypoint
        # We added an alias `render()` in supervisor_app/dashboard.py
        sv_dashboard.render(RAW)

    elif nav == "⏳ Pending Approvals":
        sv_pending.render(RAW)

    elif nav == "👥 Team Overview":
        sv_team.render(RAW)

    elif nav == "📅 Calendar":
        sv_cal.render(RAW)

    elif nav == "📋 History":
        sv_history.render(RAW)

    else:
        sv_own.render(RAW)


def render_supervisor_view():
    """
    Entrypoint for the unified portal. Do NOT call set_page_config here.
    Skips sidebar login/logout when embedded.
    """
    _ensure_base_state()
    EMBEDDED = bool(st.session_state.get("embedded", False))
    role = (st.session_state.get("role") or "").lower()

    # Only supervisors and admins can view this tab in the portal
    if role not in ("supervisor", "admin"):
        st.error("🚫 Access denied: Supervisor view requires supervisor/admin role.")
        return

    # When embedded, combined.py handles auth + logout UI
    _render_body()


def main():
    """
    Standalone mode (streamlit run views/supervisor_app/app.py)
    Provides its own page config + sidebar login/logout.
    """
    st.set_page_config(page_title="UCI — Supervisor Portal", page_icon="🗂️", layout="wide")
    _ensure_base_state()

    # Sidebar: backend URL + login
    st.sidebar.subheader("🔗 Backend & Login")

    if "backend_url_input" not in st.session_state:
        st.session_state.backend_url_input = st.session_state.backend_url

    st.sidebar.text_input("Backend URL", key="backend_url_input")

    if not st.session_state.logged_in:
        with st.sidebar.form("login_form"):
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            do = st.form_submit_button("Login")

            if do:
                ok, msg = api_login(u, p)
                if ok:
                    st.sidebar.success(msg)
                    st.session_state.backend_url = st.session_state.backend_url_input
                    st.rerun()
                else:
                    st.sidebar.error(msg)
    else:
        if not st.session_state.get("embedded", False):   # hide logout when embedded in portal
            st.sidebar.success(f"Logged in as {st.session_state.username}")
            if st.button("Logout", key="logout_supervisor_view"):
                logout_and_rerun()


    # Access control
    if not st.session_state.logged_in:
        st.warning("Please log in to access the Supervisor Portal.")
        st.stop()

    role = (st.session_state.get("role") or "").lower()
    if role not in ("supervisor", "admin"):
        st.error("🚫 Access denied: This portal is for supervisors/admins only.")
        st.stop()

    _render_body()


# If launched directly: run standalone; combined.py will call render_supervisor_view()
if __name__ == "__main__":
    main()
