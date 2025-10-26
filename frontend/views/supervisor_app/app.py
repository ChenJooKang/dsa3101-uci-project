#main app 
import streamlit as st
from helpers import (
    api_login, api_logout, get_fullview, normalize_records, _ss
)
import pandas as pd
import dashboard, pending, team, calendar_view as cal, history, supervisor_own
st.set_page_config(page_title="UCI — Supervisor Portal", page_icon="🗂️", layout="wide")
import os

# ensure session defaults
_ss("backend_url", "http://localhost:8000"); _ss("http_session", None)
_ss("logged_in", False); _ss("username", None); _ss("role", None)
_ss("main_view", "📊 Dashboard"); _ss("remarks", {})
from datetime import date; _ss("cal_mode", "Month"); _ss("cal_ref", date.today()); _ss("max_off_per_day", 2)

st.sidebar.subheader("🔗 Backend & Login")
st.sidebar.text_input("Backend URL", key="backend_url")
if not st.session_state.logged_in:
    with st.sidebar.form("login_form"):
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        do = st.form_submit_button("Login")
        if do:
            ok, msg = api_login(u, p)
            if ok:
                st.sidebar.success(msg); st.rerun()
            else:
                st.sidebar.error(msg)
else:
    st.sidebar.success(f"Logged in as **{st.session_state.username}** (role: {st.session_state.role})")
    if st.sidebar.button("Logout"):
        api_logout(); st.rerun()
        
raw_rows = get_fullview() or []
RAW = normalize_records(raw_rows)
TEAM = sorted(RAW.get("Employee", pd.Series([], dtype=str)).dropna().unique().tolist())

st.title("Supervisor Portal")
nav = st.segmented_control("Navigate", ["📊 Dashboard","⏳ Pending Approvals","👥 Team Overview","📅 Calendar","📋 History","👤 My Stats"], key="main_view")

if nav == "📊 Dashboard":          dashboard.render(RAW)
elif nav == "⏳ Pending Approvals": pending.render(RAW)
elif nav == "👥 Team Overview":     team.render(RAW)
elif nav == "📅 Calendar":          cal.render(RAW)
elif nav == "📋 History":           history.render(RAW)
else:                               supervisor_own.render(RAW, TEAM)

