import streamlit as st
import mysql.connector
from mysql.connector import Error
from views.staff_app.main import show_main

st.set_page_config(page_title="UCI Time-Off", layout="wide")

# --------------------- DB CONFIG ---------------------
DB_CONFIG = {
    'host': 'localhost',
    'port': 5003,
    'user': 'root',
    'password': 'password',
    'database': 'uci'
}

def get_db_connection():
    """Connect to MySQL (returns connection or None)."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        if conn.is_connected():
            return conn
    except Error as e:
        print(f"Database connection error: {e}")
        return None


# --------------------- HELPERS ---------------------
def _normalize_staff_name(s: str) -> str:
    """
    Accepts 'staff 5', 'Staff 5', or just '5' and returns 'Staff 5'.
    Defaults to 'Staff 31' if blank or invalid.
    """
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
    """Fetch all unique staff names from the database."""
    conn = get_db_connection()
    if not conn:
        return []  # fail safe if DB down

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT staff_name FROM time_off_records WHERE staff_name IS NOT NULL;")
        names = [r[0].strip() for r in cursor.fetchall() if r[0]]
        cursor.close()
        conn.close()
        return sorted(set(names))
    except Error as e:
        print(f"Error fetching staff names: {e}")
        return []


def hide_sidebar():
    st.markdown("<style>section[data-testid='stSidebar']{display:none;}</style>", unsafe_allow_html=True)


# --------------------- LOGIN PAGE ---------------------
def login_page():
    hide_sidebar()
    st.title("🔐 UCI Time-Off Login")

    st.caption("Login using your Staff ID (e.g., 'Staff 5' or just '5').")

    u = st.text_input("Username (e.g., 'Staff 5' or just '5')").strip()
    p = st.text_input("Password", type="password")

    if st.button("Login"):
        staff_name = _normalize_staff_name(u)
        valid_staff = fetch_valid_staff_names()

        if not valid_staff:
            st.error("Unable to fetch staff names from the database. Please check your DB connection.")
            return

        if staff_name not in valid_staff:
            st.error(f"'{staff_name}' is not a registered staff name.")
            return

        if p != "123":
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


# --------------------- ROUTER ---------------------
if not st.session_state.get("authenticated"):
    login_page()
else:
    show_main()
