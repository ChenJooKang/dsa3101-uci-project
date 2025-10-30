# combined.py — Unified portal for Staff / Supervisor / Management

import os
import sys
import importlib
from pathlib import Path
import streamlit as st

# ------------------------------------------------------------
# Import path setup (works without __init__.py)
# ------------------------------------------------------------
BASE = Path(__file__).resolve().parent                  # .../frontend
VIEWS = BASE / "views"
sys.path[:0] = [
    str(BASE),                                          # frontend/
    str(VIEWS),                                         # frontend/views
    str(VIEWS / "staff_app"),
    str(VIEWS / "supervisor_app"),
    str(VIEWS / "management"),
]

# ------------------------------------------------------------
# Shared helpers
# ------------------------------------------------------------
from helpers import ensure_state, api_login, resolve_role_from_backend, api_logout
from helpers import COLOR_PALETTE, status_color, today, parse_date, add_months
from helpers import days_until, legend, status_icon, fmt_ampm, fmt1, fmt_date, fetch_fullview_df, build_team_list, fmt_pct

ensure_state()
st.set_page_config(page_title="UCI Time-Off — Unified Portal", page_icon="🗂️", layout="wide")

# ------------------------------------------------------------
# Utilities
# ------------------------------------------------------------
def _import(name: str):
    """Import (or reload) a module by dotted name; return None on failure."""
    try:
        if name in sys.modules:
            return importlib.reload(sys.modules[name])
        return importlib.import_module(name)
    except Exception as e:
        st.error(f"Failed to import module `{name}`")
        st.exception(e)
        return None

def _find_callable(mod, candidates):
    if not mod:
        return None, None
    for c in candidates:
        fn = getattr(mod, c, None)
        if callable(fn):
            return fn, c
    return None, None

def _prepare_role_state():
    """Prime flags so sub-views skip their own login/page_config/side logout."""
    st.session_state["embedded"] = True
    st.session_state["authenticated"] = True
    st.session_state["logged_in"] = True
    user = st.session_state.get("username") or "Staff 10"
    st.session_state.setdefault("user", user)
    st.session_state.setdefault(
        "staff_name",
        user if str(user).lower().startswith("staff") else "Staff 10"
    )
    st.session_state["role"] = st.session_state.get("role") or "staff"

def _portal_logout():
    """Single source of truth: log out from portal."""
    try:
        api_logout()  # best-effort backend logout + local cleanup
    except Exception:
        pass
    # ensure a clean slate (helpers already reseeded backend_url etc.)
    st.session_state.clear()
    st.session_state["embedded"] = False
    st.success("Signed out.")
    st.rerun()

# ------------------------------------------------------------
# Header + Sidebar Login
# ------------------------------------------------------------
def header():
    left, _, right = st.columns([5, 1, 4])
    with left:
        st.title("UCI Time-Off Portal")
        st.caption("Unified interface · Staff · Supervisor · Management")
    with right:
        with st.popover("Settings ⚙️"):
            st.text_input(
                "Backend URL",
                key="backend_url_settings",                      # unique key
                value=st.session_state.backend_url,
                help="e.g., http://localhost:8000",
            )
            if st.button("Save", key="settings_save_btn"):
                val = (st.session_state.get("backend_url_settings") or "").strip()
                if val:
                    st.session_state.backend_url = val
                st.success("Saved.")
                st.rerun()

def login_panel():
    st.sidebar.subheader("Connect to Backend")
    st.sidebar.text_input(
        "Backend URL",
        key="backend_url_sidebar",                               # unique key
        value=st.session_state.backend_url,
        help="e.g., http://localhost:8000",
    )
    # sync canonical backend_url if edited here
    v = (st.session_state.get("backend_url_sidebar") or "").strip()
    if v and v != st.session_state.backend_url:
        st.session_state.backend_url = v

    st.sidebar.subheader("Login")
    u = st.sidebar.text_input("Username", key="login_username")
    p = st.sidebar.text_input("Password", type="password", key="login_password")

    if not st.session_state.logged_in:
        if st.sidebar.button("Login", key="login_btn"):
            ok, msg = False, ""
            try:
                ok, msg = api_login(u, p)
            except Exception as e:
                ok, msg = False, f"Login error: {e}"

            if ok:
                st.sidebar.success(msg or "Logged in.")
                try:
                    role = resolve_role_from_backend()
                except Exception:
                    role = None
                st.session_state.role = role or st.session_state.get("role") or "staff"
                st.session_state.username = u or st.session_state.get("username") or "user"
                st.session_state.logged_in = True
                st.rerun()
            else:
                st.sidebar.error(msg or "Login failed.")
    else:
        st.sidebar.success(
            f"Logged in as **{st.session_state.get('username') or 'user'}** "
            f"(role: {st.session_state.get('role') or 'unknown'})"
        )
        # Only ONE logout in the whole app — the portal’s
        if st.sidebar.button("Logout", key="portal_logout_btn"):
            _portal_logout()

# ------------------------------------------------------------
# Tabs
# ------------------------------------------------------------
def render_tabs():
    _prepare_role_state()  # mark embedded + seed flags
    role = (st.session_state.get("role") or "").lower()

    # Decide which tabs to show
    tab_names = []
    if role in ("staff", "supervisor", "admin"):
        tab_names.append("👤 Staff")
    if role in ("supervisor", "admin"):
        tab_names.append("🧑‍💼 Supervisor")
    if role == "admin":
        tab_names.append("🏢 Management")

    if not tab_names:
        st.warning("Your account has no permitted views.")
        return

    tabs = st.tabs(tab_names)

    # --- Staff tab (index depends on role) ---
    if "👤 Staff" in tab_names:
        with tabs[tab_names.index("👤 Staff")]:
            st.caption("Loading Staff…")
            mod = _import("views.staff_app.login")
            fn, name = _find_callable(mod, ["render_staff_view", "render", "show_main", "main"])
            if fn:
                try:
                    # Hint to staff view: if not actual staff, please be read-only
                    st.session_state["staff_view_readonly"] = (role != "staff")
                    fn()
                    st.caption("Staff rendered.")
                except Exception as e:
                    st.error(f"Staff view error (entrypoint `{name}`):")
                    st.exception(e)
            else:
                st.warning("Staff module has no callable entrypoint (expected `render_staff_view()`).")

    # --- Supervisor tab ---
    if "🧑‍💼 Supervisor" in tab_names:
        with tabs[tab_names.index("🧑‍💼 Supervisor")]:
            st.caption("Loading Supervisor…")
            mod = _import("views.supervisor_app.app")
            fn, name = _find_callable(mod, ["render_supervisor_view", "render", "main", "show"])
            if fn:
                try:
                    fn()
                    st.caption("Supervisor rendered.")
                except Exception as e:
                    st.error(f"Supervisor view error (entrypoint `{name}`):")
                    st.exception(e)
            else:
                st.warning("Supervisor module has no callable entrypoint (expected `render_supervisor_view()`).")

    # --- Management tab ---
    if "🏢 Management" in tab_names:
        with tabs[tab_names.index("🏢 Management")]:
            st.caption("Loading Management…")
            mod = _import("views.management.management_connected")
            fn, name = _find_callable(mod, ["render_management_view", "render", "main", "show"])
            if fn:
                try:
                    fn()
                    st.caption("Management rendered.")
                except Exception as e:
                    st.error(f"Management view error (entrypoint `{name}`):")
                    st.exception(e)
            else:
                st.warning("Management module has no callable entrypoint (expected `render_management_view()`).")

# ------------------------------------------------------------
# Main
# ------------------------------------------------------------
def main():
    header()
    login_panel()

    if not st.session_state.logged_in:
        st.info("Please sign in from the sidebar to continue.")
        return

    st.write(
        f"**Signed in:** {st.session_state.get('username') or 'User'}"
        f" · **Backend:** `{st.session_state.backend_url}`"
        f" · **Role:** `{st.session_state.get('role') or 'unknown'}`"
    )
    st.divider()

    render_tabs()

if __name__ == "__main__":
    main()
