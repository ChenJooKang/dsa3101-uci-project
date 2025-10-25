import streamlit as st
from views.staff_app.calendar import show_calendar_tab
from views.staff_app.records_view import show_records_tab
from views.staff_app.dashboard import show_dashboard_tab

# ------------------------------
# Main dashboard (after login)
# ------------------------------
def show_main():
    # --- Require authentication ---
    if not st.session_state.get("authenticated"):
        st.session_state["route"] = "login"
        st.rerun()

    # --- Ensure staff_name is available for backend API calls ---
    staff_name = st.session_state.get("staff_name")
    if not staff_name:
        user = st.session_state.get("user", "")
        st.warning(
            "⚠️ No staff name set. Please set st.session_state['staff_name'] (e.g., 'Staff 31') at login."
        )

    # --- Sidebar header and logout ---
    st.sidebar.success(f"👤 {st.session_state.get('user', '').title()} (Staff)")
    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()

    # --- Sidebar navigation ---
    st.sidebar.title("Navigation")
    choice = st.sidebar.radio(
        "Go to:",
        ["Calendar", "All Past Records", "Dashboard Stats"]
    )

    # --- Route to sub-pages ---
    if choice == "Calendar":
        show_calendar_tab(0)        # 0 placeholder — unused now
    elif choice == "All Past Records":
        show_records_tab(0)
    elif choice == "Dashboard Stats":
        show_dashboard_tab(0)

