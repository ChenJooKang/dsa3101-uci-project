import streamlit as st
import pandas as pd
from datetime import datetime, timedelta, date, time as dtime
from streamlit_calendar import calendar

# from .data import get_balance, get_calendar_events, get_day_events_df, _me_name, get_calendar_capacity
from data import (
    get_balance, 
    get_calendar_events, 
    get_day_events_df, 
    _me_name, 
    get_calendar_capacity,
    get_staff_records
)
from forms import extra_work_form, time_off_form
from helpers import legend, status_icon, fmt_ampm, status_color

def _init_session_defaults():
    """
    Initialize default values in Streamlit session state.

    This function ensures that essential session state variables are set
    before use.
    """
    if "cal_rev" not in st.session_state:
        st.session_state.cal_rev = 0
    if "selected_date" not in st.session_state:
        st.session_state.selected_date = date.today()
    if "selected_action" not in st.session_state:
        st.session_state.selected_action = "— Pick an action —"

def _to_local_date(iso: str):
    """Convert ISO date string to local date object."""
    if not isinstance(iso, str) or not iso.strip():
        return None
    try:
        dt_utc = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt_utc.astimezone().date()
    except Exception:
        try:
            return date.fromisoformat(iso.split("T")[0])
        except Exception:
            return None

def show_calendar_tab(_unused_staff_id: int = 0):
    """Render the Calendar tab for staff users."""

    staff_label = _me_name()
    st.title(f"Calendar 📅 — {staff_label}")
    
    # Initialize session state FIRST
    _init_session_defaults()  


    # KPIs from backend
    bal = get_balance(_unused_staff_id)
    
    # Extract metrics
    claimable = float(bal.get("claimable_hours", 0.0))
    total_non_expired = float(bal.get("total_non_expired_hours", 0.0))
    
    used_non_expired = total_non_expired - claimable
    
    # Calculate pending counts from records
    recs = get_staff_records(_unused_staff_id)  # You'll need to add this import/function
    
    pending_earned = sum(
        float(r.get("hours_earned") or 0.0)
        for r in recs
        if r.get("approval_status") == "Pending" and (r.get("hours_earned") not in (None, "", "0", 0))
    )
    
    pending_claims = sum(
        float(r.get("hours_to_clear_num") or 0.0)
        for r in recs
        if r.get("approval_status") == "Pending" and r.get("request_type") == "Apply for time off"
    )
    
    # Display 5 columns: 3 balance metrics + 2 pending metrics
    col1, col2, col3, col4, col5 = st.columns(5)
    
    col1.metric(
        "🎯 Can Claim Now", 
        f"{claimable:.1f} h",
        help="Currently unclaimed non-expired credits"
    )
    col2.metric(
        "📥 Valid Earned Hours", 
        f"{total_non_expired:.1f} h",
        help="Total non-expired credits"
    )
    col3.metric(
        "📤 Already Used", 
        f"{used_non_expired:.1f} h",
        help="Claimed valid credits"
    )
    col4.metric("⏳ Pending Extra Work", f"{pending_earned:.1f} h")
    col5.metric("⏳ Pending Time-Off", f"{pending_claims:.1f} h")
    
    st.divider()

    cal_options = {
        "initialView": "dayGridMonth",
        "views": {
            "threeMonth": {
                "type": "multiMonthYear",
                "duration": {"months": 3},
                "dateIncrement": {"months": 1}
            }
        },
        "multiMonthMaxColumns": 3,
        "multiMonthMinWidth": 0,
        "initialDate": date.today().isoformat(),
        "timeZone": "local",
        "selectable": True,
        "editable": False,
        "height": 760,
        "headerToolbar": {
            "left": "prev,next today",
            "center": "title",
            "right": "threeMonth,dayGridMonth,dayGridWeek,dayGridDay"
        },
        "titleFormat": {"year": "numeric", "month": "long"},
        "dayMaxEventRows": True
    }

    left, right = st.columns([1, 9], gap="small")
    with left:
        legend(compact=True)
    with right:
        cal_selection = calendar(
            events=get_calendar_events(_unused_staff_id),
            options=cal_options,
            key=f"fullcalendar_{st.session_state.cal_rev}",
        )

    # Persist selected date
    new_date = None
    if isinstance(cal_selection, dict):
        iso = (
            cal_selection.get("dateClick", {}).get("date")
            or cal_selection.get("date")
            or cal_selection.get("start")
            or cal_selection.get("event", {}).get("start")
            or ""
        )
        new_date = _to_local_date(iso)
    elif isinstance(cal_selection, list) and cal_selection:
        item = cal_selection[0]
        if isinstance(item, dict):
            iso = item.get("date") or item.get("start") or item.get("event", {}).get("start") or ""
            new_date = _to_local_date(iso)

    if new_date and new_date != st.session_state.selected_date:
        st.session_state.selected_date = new_date
        st.session_state.selected_action = "— Pick an action —"
        st.rerun()

    # Manual date selection (optional input)
    st.markdown("### 📅 Select a date manually")
    manual_date = st.date_input(
        "Or pick a date manually:",
        value=st.session_state.selected_date,
        key="manual_date_picker"
    )

    # If user changes date manually
    if manual_date != st.session_state.selected_date:
        st.session_state.selected_date = manual_date
        st.session_state.selected_action = "— Pick an action —"
        st.rerun()

    selected_date = st.session_state.selected_date

    # Check capacity for selected date
    capacity_data = get_calendar_capacity()
    fully_booked_dates = set(capacity_data.get("fully_booked_dates", []))
    max_capacity = capacity_data.get("max_capacity", 2)
    date_str = selected_date.strftime("%Y-%m-%d")
    is_fully_booked = date_str in fully_booked_dates
    
    # Header with capacity indicator
    if is_fully_booked:
        st.markdown(f"#### 📍 Selected: **{selected_date.strftime('%d %b %Y')}** 🚫 Fully Booked")
        st.warning(f"This date has reached the maximum capacity of {max_capacity} time-off requests.")
    else:
        st.markdown(f"#### 📍 Selected: **{selected_date.strftime('%d %b %Y')}**")

    # Day details (backend)
    day_df = get_day_events_df(_unused_staff_id, selected_date)
    if day_df is None or day_df.empty:
        st.info("No records on this date yet.")
    else:
        for _, r in day_df.iterrows():
            title = f"{status_icon(r['status'])} {r['type']} · {r['hours']} h · {r['status']}"
            with st.expander(title):
                if r.get("start_time") or r.get("end_time"):
                    st.markdown(f"**Time:** {fmt_ampm(r.get('start_time',''))} – {fmt_ampm(r.get('end_time',''))}")
                st.markdown(f"**Supervisor:** {r['supervisor'] or '—'}")
                if r.get("description"): st.markdown(f"**Description:** {r['description']}")
                if r['type'] == "Extra Work" and r.get("expiry_date"):
                    st.markdown(f"**Info:** Expires {r['expiry_date']}")
    
    st.divider()
    show_actions_fragment(_unused_staff_id, selected_date)

# Create a new fragment function for the actions section
# @st.fragment
# def show_actions_fragment(_unused_staff_id: int, selected_date):
#     st.subheader("✏️ Actions")
#     action = st.selectbox(
#         "Choose an action for this date",
#         ["— Pick an action —", "Record Extra Work", "Apply for Time Off"],
#         key="selected_action"
#     )
#     if action == "Record Extra Work":
#         extra_work_form(_unused_staff_id, selected_date)
#     elif action == "Apply for Time Off":
#         time_off_form(_unused_staff_id, selected_date)
    
@st.fragment
def show_actions_fragment(_unused_staff_id: int, selected_date):
    """Render the actions section for the selected date."""
    
    st.subheader("✏️ Actions")
    action = st.selectbox(
        "Choose an action for this date",
        ["— Pick an action —", "Record Extra Work", "Apply for Time Off"],
        key="selected_action"
    )

    today = date.today()

    if action == "Record Extra Work":
        # Restrict selected_date to today or earlier
        if selected_date > today:
            st.warning("⚠️ Cannot record extra work for a future date.")
            return
        extra_work_form(_unused_staff_id, selected_date)

    elif action == "Apply for Time Off":
        # Restrict selected_date to today or later
        if selected_date < today:
            st.warning("⚠️ Cannot apply for time off for a past date.")
            return
        time_off_form(_unused_staff_id, selected_date)
