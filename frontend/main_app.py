import streamlit as st
import sys
from pathlib import Path

# --- Add view folders to import path ---
BASE_DIR = Path(__file__).resolve().parent
VIEWS_DIR = BASE_DIR / "views"
sys.path.extend([
    str(VIEWS_DIR / "staff_app"),
    str(VIEWS_DIR / "supervisor_app"),
    str(VIEWS_DIR / "management"),
])

# --- Import each role interface ---
import main as staff_app              # staff_app/main.py
import app as supervisor_app          # supervisor_app/app.py
import management2 as management_app  # management/management2.py


# --- Setup session (temporary placeholder for now) ---
if "staff_id" not in st.session_state:
    st.session_state.staff_id = "staff_5"
if "roles" not in st.session_state:
    # You can change this to reflect actual login logic
    st.session_state.roles = ["Staff", "Supervisor", "Management"]

# --- Helper: Check user roles ---
def has_role(role):
    return role in st.session_state.roles


# --- Unified Portal ---
def main():
    st.set_page_config(page_title="UCI Time-Off Portal", layout="wide")

    st.title("UCI Time-Off Management Portal")
    st.caption("Unified Interface for Staff, Supervisors, and Management")

    st.write(f"👤 **Logged in as:** {st.session_state.staff_id}")
    st.write("🔑 **Roles:** " + ", ".join(st.session_state.roles))
    st.divider()

    # Create tabs for each role
    staff_tab, supervisor_tab, management_tab = st.tabs(
        ["👤 Staff", "🧑‍💼 Supervisor", "🏢 Management"]
    )

    with staff_tab:
        if has_role("Staff"):
            st.subheader("Staff View")
            # Call your staff app’s main entrypoint
            staff_app.main()
        else:
            st.warning("You do not have access to the Staff view.")

    with supervisor_tab:
        if has_role("Supervisor"):
            st.subheader("Supervisor View")
            supervisor_app.main()
        else:
            st.warning("You do not have access to the Supervisor view.")

    with management_tab:
        if has_role("Management"):
            st.subheader("Management View")
            management_app.main()
        else:
            st.warning("You do not have access to the Management view.")


if __name__ == "__main__":
    main()
