# views/staff_app/login.py — API-only (no MySQL), portal-safe

from datetime import date
import streamlit as st
from helpers import ensure_state, api_get, logout_and_rerun  # uses shared helpers

ensure_state()
EMBEDDED = bool(st.session_state.get("embedded", False))

# Only set page config in standalone mode
if not EMBEDDED:
    st.set_page_config(page_title="UCI Time-Off", layout="wide")

# Robust import of the staff main UI
try:
    from main import show_main          # running inside views/staff_app/
except Exception:
    from views.staff_app.main import show_main  # imported via combined.py

# --------------------- Helpers ---------------------
def _normalize_staff_name(s: str) -> str:
    """Normalize staff name input to standard format 'Staff XX'."""

    s = (s or "").strip()
    if not s:
        return "Staff 31"
    if s.isdigit():
        return f"Staff {int(s)}"
    s = s.title()
    if not s.startswith("Staff "):
        parts = s.split()
        if parts and parts[-1].isdigit():
            return f"Staff {int(parts[-1])}"
        return "Staff 31"
    return s

def fetch_valid_staff_names() -> list[str]:
    """Fetch staff names from backend API (no direct DB)."""

    try:
        data = api_get("/api/staff/names")  # ensure backend route exists
        if isinstance(data, list) and data:
            return sorted({str(x).strip() for x in data if isinstance(x, str) and x})
    except Exception as e:
        print(f"API error fetching staff names: {e}")
    return []

def hide_sidebar():
    """Hide the Streamlit sidebar (used in standalone login page)."""

    st.markdown(
        "<style>section[data-testid='stSidebar']{display:none;}</style>",
        unsafe_allow_html=True
    )

# --------------------- Login (standalone only) ---------------------
def login_page():
    """Render the login page for staff users."""

    hide_sidebar()
    st.title("🔐 UCI Time-Off Login")
    st.caption("Login using your Staff ID (e.g., 'Staff 5' or just '5').")

    u = st.text_input("Username (e.g., 'Staff 5' or just '5')", key="staff_login_user").strip()
    p = st.text_input("Password", type="password", key="staff_login_pass")

    if st.button("Login", key="staff_login_btn"):
        staff_name = _normalize_staff_name(u)
        valid_staff = fetch_valid_staff_names()

        if not valid_staff:
            st.error("Unable to fetch staff names from the backend. Check backend URL/connectivity.")
            return

        if staff_name not in valid_staff:
            st.error(f"'{staff_name}' is not a registered staff name.")
            return

        if p != "123":  # demo only
            st.error("Invalid password. Please try again.")
            return

        # ✅ Successful login
        st.session_state.update({
            "authenticated": True,
            "user": staff_name.lower(),
            "role": "staff",
            "route": "staff",
            "staff_name": staff_name,
            "user_email": f"{staff_name.lower().replace(' ', '')}@example.com",
        })
        st.success(f"Welcome, {staff_name}!")
        st.rerun()

# --------------------- Pure renderer used by portal ---------------------
def render_staff_view():
    """Render staff UI only (no page_config/login)."""
    try:
        show_main()
    except Exception as e:
        # Friendly error instead of raw traceback exploding the whole tab
        st.error("Staff view failed while rendering. See details below.")
        st.exception(e)

# --------------------- Standalone router ---------------------
def main():
    """Main entry point for standalone staff view (with login)."""
    
    # Show logout ONLY when NOT embedded (portal already shows one)
    if not EMBEDDED:
        with st.sidebar:
            if st.session_state.get("Authenticated"):
                st.markdown(f"### 👤 {st.session_state.get('staff_name', 'Staff')}")
                if st.button("Logout", key="staff_logout_btn"):
                    logout_and_rerun()

    if not st.session_state.get("Authenticated"):
        login_page()
    else:
        render_staff_view()

if __name__ == "__main__" or (not EMBEDDED):
    main()
