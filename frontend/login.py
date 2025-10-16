import streamlit as st
from views.staff_app.main import show_main #to import from a new folder

st.set_page_config(page_title="UCI Time-Off", layout="wide") #to set the name of the tab

# to replace with real backend auth (Flask/FastAPI) later
USERS = {
    "alice": {"password": "123", "role": "staff"},
    "bob":   {"password": "123", "role": "staff"},
}

def hide_sidebar():
    st.markdown("<style>section[data-testid='stSidebar']{display:none;}</style>",
                unsafe_allow_html=True)

def login_page():
    hide_sidebar()
    st.title("🔐 UCI Time-Off Login")
    u = st.text_input("Username")
    p = st.text_input("Password", type="password")
    if st.button("Login"):
        rec = USERS.get(u.strip().lower())
        if rec and p == rec["password"]:
            st.session_state.update({
                "authenticated": True,
                "user": u.strip().lower(),
                "role": rec["role"],
                "route": "staff"
            })
            st.rerun()
        else:
            st.error("Invalid credentials.")

if not st.session_state.get("authenticated"):
    login_page()
else:
    show_main()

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
