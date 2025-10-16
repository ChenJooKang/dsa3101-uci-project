import streamlit as st
from views.staff_app.ui import show_staff_view  
from views.staff_app.calendar import show_calendar_tab
from views.staff_app.records_view import show_records_tab
from views.staff_app.data import ensure_db, seed_data, get_balance
from views.staff_app.dashboard import show_dashboard_tab

# st.set_page_config(page_title="UCI Time-Off", layout="wide")

# # ------------------------------
# # Example hardcoded users (replace with backend later)
# # ------------------------------
# USERS = {
#     "alice": {"password": "123", "role": "staff"},
#     "bob":   {"password": "123", "role": "staff"},
# }

# # ------------------------------
# # Utility to hide the sidebar on login page
# # ------------------------------
# def hide_sidebar():
#     st.markdown("<style>section[data-testid='stSidebar']{display:none;}</style>",
#                 unsafe_allow_html=True)

# # ------------------------------
# # Login page
# # ------------------------------
# def login_page():
#     hide_sidebar()
#     st.title("🔐 UCI Time-Off Login")
#     username = st.text_input("Username")
#     password = st.text_input("Password", type="password")
#     if st.button("Login"):
#         rec = USERS.get(username.strip().lower())
#         if rec and password == rec["password"]:
#             st.session_state.update({
#                 "authenticated": True,
#                 "user": username.strip().lower(),
#                 "role": rec["role"],
#                 "route": "staff"
#             })
#             st.experimental_rerun()
#         else:
#             st.error("Invalid credentials.")

# ------------------------------
# Main dashboard (after login)
# ------------------------------
def show_main():
    ensure_db()
    STAFF_ID = 1103
    seed_data(STAFF_ID)

    st.sidebar.success(f"👤 {st.session_state.get('user', '').title()} (Staff)")
    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()

    # Sidebar navigation
    st.sidebar.title("Navigation")
    choice = st.sidebar.radio("Go to:", ["📅 Calendar", "📋 All Past Records", "📊 Dashboard Stats"])

    # Balance summary
    # bal = get_balance(STAFF_ID)
    # c1, c2, c3 = st.columns(3)
    # c1.metric("Earned", f"{bal['earned']} h")
    # c2.metric("Used", f"{bal['used']} h")
    # c3.metric("Remaining", f"{bal['remaining']} h")
    # st.divider()

    # Show selected tab
    if choice == "📅 Calendar":
        show_calendar_tab(STAFF_ID)
    elif choice == "📋 All Past Records":
        show_records_tab(STAFF_ID)
    elif choice == "📊 Dashboard Stats":
        show_dashboard_tab(STAFF_ID)




# # login.py
# import streamlit as st
# from views.frontend_calendar import render_staff  # ← import from the new folder

# st.set_page_config(page_title="UCI Time-Off", layout="wide")

# # Hide sidebar ONLY on the login page
# def hide_sidebar():
#     st.markdown(
#         "<style>section[data-testid='stSidebar']{display:none;}</style>",
#         unsafe_allow_html=True,
#     )

# # Mock users
# USERS = {
#     "alice": {"password": "123", "role": "staff"},
#     "bob":   {"password": "123", "role": "staff"},
# }

# def ensure_db():
#     if "db" not in st.session_state:
#         st.session_state.db = {"earned": [], "claims": [], "next_id": 1}

# def login_page():
#     hide_sidebar()
#     st.title("🔐 UCI Time-Off Login")
#     u = st.text_input("Username")
#     p = st.text_input("Password", type="password")
#     if st.button("Login"):
#         rec = USERS.get(u.strip().lower())
#         if rec and p == rec["password"]:
#             st.session_state.authenticated = True
#             st.session_state.user = u.strip().lower()   # <-- save username
#             st.session_state.role = rec["role"]
#             st.session_state.route = "staff"            # <-- route to staff
#             ensure_db()
#             st.rerun()
#         else:
#             st.error("Invalid credentials.")

# # ---- Simple router ----
# route = st.session_state.get("route", "login") \
#         if not st.session_state.get("authenticated") \
#         else st.session_state.get("route", "staff")

# if route == "login":
#     login_page()
# else:
#     # authenticated staff view
#     if not st.session_state.get("authenticated"):
#         st.session_state.route = "login"
#         st.rerun()
#     render_staff()
