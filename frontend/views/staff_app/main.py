# views/staff_app/main.py
import streamlit as st

from views.staff_app.calendar import show_calendar_tab
# Records view module name differs across branches; try both.
try:
    from views.staff_app.records_view import show_records_tab
except ImportError:
    from views.staff_app.records import show_records_tab  # fallback

from views.staff_app.dashboard import show_dashboard_tab

# ------------------------------
# Main dashboard (after login)
# ------------------------------
def show_main():
    """Render the main staff portal with tabs."""
    
    # --- Require authentication ---
    if not st.session_state.get("authenticated"):
        st.session_state["route"] = "login"
        st.rerun()

    # --- Ensure staff_name is available for backend API calls ---
    staff_name = st.session_state.get("staff_name")
    if not staff_name:
        st.warning("⚠️ No staff name set. Set st.session_state['staff_name'] at login (e.g., 'Staff 31').")

    # --- Sidebar (no navigation here). Only show Logout when standalone ---
    if not st.session_state.get("embedded", False):
        st.sidebar.success(f"👤 {st.session_state.get('user', '').title()} (Staff)")
        if st.sidebar.button("Logout", key="logout_staff_view"):
            # Keep it simple; portal handles unified logout elsewhere
            st.session_state.clear()
            st.rerun()

    # --- Main title + tabs navigation ---
    st.title("Staff Portal")
    st.markdown("### Select a view")

    tabs = st.tabs(["📅 Calendar", "📜 All Past Records", "📊 Dashboard Stats"])

    with tabs[0]:
        show_calendar_tab(0)        # placeholder arg kept for compatibility

    with tabs[1]:
        show_records_tab(0)

    with tabs[2]:
        show_dashboard_tab(0)
