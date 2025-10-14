# no backend dependencies here, just UI support

import streamlit as st
from datetime import datetime, date, time as dtime
from dateutil.relativedelta import relativedelta

# ---- Colors & Status map (used by calendar + legend) ----
COLOR_PALETTE = {
    "approved": "#58D68D",      # green
    "pending": "#F4D03F",       # yellow
    "rejected": "#E74C3C",      # red
    "expired": "#B2BABB",       # grey
    "earned": "#5DADE2",        # blue
    "expiring_soon": "#F39C12", # orange
    "fully_booked": "#AF7AC5",  # purple
}

STATUS_MAP = {
    "Approved":      {"color": COLOR_PALETTE["approved"],      "icon": "✅"},
    "Pending":       {"color": COLOR_PALETTE["pending"],       "icon": "⏳"},
    "Rejected":      {"color": COLOR_PALETTE["rejected"],      "icon": "❌"},
    "Expired":       {"color": COLOR_PALETTE["expired"],       "icon": "⌛"},
    "Earned":        {"color": COLOR_PALETTE["earned"],        "icon": "💼"},
    "ExpiringSoon":  {"color": COLOR_PALETTE["expiring_soon"], "icon": "🕓"},
    "FullyBooked":   {"color": COLOR_PALETTE["fully_booked"],  "icon": "🚫"},
}

def status_color(status: str) -> str:
    return STATUS_MAP.get(status, STATUS_MAP["Pending"])["color"]

def status_icon(status: str) -> str:
    return STATUS_MAP.get(status, STATUS_MAP["Pending"])["icon"]

def legend(compact: bool = False):
    st.markdown("**Legend**")
    for name, d in STATUS_MAP.items():
        st.markdown(f"{d['icon']} **{name}**", unsafe_allow_html=True)
        st.markdown(
            f"<div style='height:6px;background:{d['color']};margin-bottom:4px;'></div>",
            unsafe_allow_html=True,
        )

# ---- Dates / formatting ----
DATE_FMT = "%Y-%m-%d"

def today():
    return datetime.today().date()

def parse_date(s: str):
    return datetime.strptime(s, DATE_FMT).date()

def add_months(d: date, months=3) -> date:
    return (datetime.combine(d, dtime()) + relativedelta(months=months)).date()

def days_until(d: date) -> int:
    return (d - today()).days

def within_working_hours(start_t: dtime, end_t: dtime, start_hour=8, end_hour=18):
    start_ok = (start_t.hour*60 + start_t.minute) >= start_hour*60
    end_ok   = (end_t.hour*60   + end_t.minute)   <= end_hour*60
    return start_ok and end_ok and (datetime.combine(today(), end_t) > datetime.combine(today(), start_t))

def fmt_ampm(hhmm: str) -> str:
    if not hhmm:
        return ""
    try:
        h, m = map(int, hhmm.split(":")[:2])
        t = dtime(h, m)
        return t.strftime("%I:%M %p").lstrip("0")
    except Exception:
        return hhmm

# ---- Persistent notices (success/error with dismiss) ----
def set_notice(scope: str, kind: str, msg: str):
    st.session_state[f"_notice_{scope}"] = {"kind": kind, "msg": msg}

def clear_notice(scope: str):
    st.session_state.pop(f"_notice_{scope}", None)

def show_notice(scope: str, *, in_form: bool = False):
    key = f"_notice_{scope}"
    note = st.session_state.get(key)
    if not note:
        return
    kind, msg = note.get("kind", "info"), note.get("msg", "")
    placeholder = st.empty()
    getattr(placeholder, kind if kind in {"success","error","warning","info"} else "info")(msg)
    if not in_form:
        cols = st.columns([0.85, 0.15])
        with cols[1]:
            if st.button("Dismiss", key=f"dismiss_{scope}"):
                clear_notice(scope)
                st.rerun()

