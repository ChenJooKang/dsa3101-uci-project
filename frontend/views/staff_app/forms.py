# This file handles user interactions, record and apply time off 

import streamlit as st
import math
from datetime import time as dtime
from datetime import datetime, timedelta
import base64
from datetime import datetime
from .helpers import within_working_hours, DATE_FMT, set_notice, show_notice
from .data import create_extra_work, create_timeoff, get_balance, get_staff_supervisors, get_calendar_capacity, send_extra_work
import requests

# Backend endpoints needed (to be integrated into data.py): 
# - POST /api/staff/{id}/extra_work
# - POST /api/staff/{id}/time_off
# - GET /api/supervisors

# ---- Time Picker Helper ----
def _twelve_hour_picker(label, default_h=9, default_m=0, default_period="AM", key_prefix="time"):
    """12-hour picker that returns a correct 24h dtime, respecting AM/PM.
    Also stores st.session_state[f"{key_prefix}_time"] = dtime(hour_24, minute)
    """

    c1, c2, c3 = st.columns([0.4, 0.4, 0.2])
    with c1:
        hour = st.selectbox(f"{label} — Hour",
                            list(range(1, 13)),
                            index=(default_h - 1) % 12,
                            key=f"{key_prefix}_h")
    with c2:
        minute = st.selectbox("Minute",
                              list(range(0, 60)),
                              index=default_m,
                              key=f"{key_prefix}_m")
    with c3:
        period = st.selectbox("AM / PM",
                              ["AM", "PM"],
                              index=(0 if default_period == "AM" else 1),
                              key=f"{key_prefix}_p")

    # --- Convert 12h -> 24h (handles 12 AM / 12 PM edge cases) ---
    if period == "AM" and hour == 12:
        hour_24 = 0
    elif period == "PM" and hour != 12:
        hour_24 = hour + 12
    else:
        hour_24 = hour

    t = dtime(hour_24, minute)
    st.session_state[f"{key_prefix}_time"] = t  
    return t

# ---- for AUTO CAP version ----
def _twelve_hour_end_picker_capped(
    label: str,
    start_dt: datetime,
    remaining_h: float,
    work_end_dt: datetime,
    key_prefix: str = "end",
    minute_step: int = 1,          # keep same minute granularity as your start picker
    default_h: int = 10,
    default_m: int = 0,
    default_period: str = "AM",
):
    """
    End time picker rendered as (Hour, Minute, AM/PM) but with choices filtered so that
    only valid end times are selectable:
      - strictly > start_dt
      - ≤ start_dt + remaining_h
      - ≤ work_end_dt
    Returns a 24h dtime.
    """

    # Bounds
    if remaining_h <= 0:
        # Nothing selectable—render disabled-looking boxes
        c1, c2, c3 = st.columns([0.4, 0.4, 0.2])
        with c1: st.selectbox(f"{label} — Hour", [f"—"], index=0, disabled=True, key=f"{key_prefix}_h_disabled")
        with c2: st.selectbox("Minute", [f"—"], index=0, disabled=True, key=f"{key_prefix}_m_disabled")
        with c3: st.selectbox("AM / PM", [f"—"], index=0, disabled=True, key=f"{key_prefix}_p_disabled")
        return start_dt.time()

    min_end_dt = start_dt + timedelta(minutes=minute_step)                 # must be after start
    max_end_by_credits = start_dt + timedelta(hours=remaining_h)
    max_end_dt = min(max_end_by_credits, work_end_dt)                      # hard cap at 6 PM

    if min_end_dt >= max_end_dt:
        c1, c2, c3 = st.columns([0.4, 0.4, 0.2])
        with c1: st.selectbox(f"{label} — Hour",  [f"No valid"], index=0, disabled=True, key=f"{key_prefix}_h_none")
        with c2: st.selectbox("Minute",           [f"—"],      index=0, disabled=True, key=f"{key_prefix}_m_none")
        with c3: st.selectbox("AM / PM",          [f"—"],      index=0, disabled=True, key=f"{key_prefix}_p_none")
        return start_dt.time()

    def _to_dt(h12: int, m: int, period: str) -> datetime:
        h24 = (h12 % 12) + (12 if period == "PM" else 0)
        if period == "AM" and h12 == 12: h24 = 0
        if period == "PM" and h12 == 12: h24 = 12
        return datetime.combine(start_dt.date(), dtime(h24, m))

    # Which periods are even possible in the allowed range?
    period_options = []
    if _to_dt(11, 59, "AM") >= min_end_dt and _to_dt(12, 0, "AM") <= max_end_dt:  # any AM window overlap
        period_options.append("AM")
    if _to_dt(12, 0, "PM") <= max_end_dt and _to_dt(12, 0, "PM") >= min_end_dt or \
       _to_dt(1, 0,  "PM") <= max_end_dt:  # any PM window overlap
        # More robust: check if [min_end_dt, max_end_dt] intersects any PM time in the day
        if max(min_end_dt, _to_dt(12,0,"PM")) <= min(max_end_dt, _to_dt(11,59,"PM")):
            period_options.append("PM")

    # Choose a period default that's valid
    cur_period = st.session_state.get(f"{key_prefix}_p", default_period)
    if cur_period not in period_options:
        cur_period = period_options[0]

    # Given a period, compute which hours are valid
    def _hour_has_any_minute(h12: int, period: str) -> bool:
        start_of_hour = _to_dt(h12, 0, period)
        end_of_hour   = _to_dt(h12, 59, period)
        latest_start  = max(min_end_dt, start_of_hour)
        earliest_end  = min(max_end_dt, end_of_hour)
        return latest_start <= earliest_end

    hour_options = [h for h in range(1, 13) if _hour_has_any_minute(h, cur_period)]
    # Choose hour default from state or sane default
    cur_hour = st.session_state.get(f"{key_prefix}_h", default_h)
    if cur_hour not in hour_options:
        cur_hour = hour_options[0]

    # For the chosen period+hour, find min/max minutes
    start_of_hour = _to_dt(cur_hour, 0, cur_period)
    end_of_hour   = _to_dt(cur_hour, 59, cur_period)
    min_allowed   = max(min_end_dt, start_of_hour)
    max_allowed   = min(max_end_dt, end_of_hour)

    # Build minute options with the requested step
    def _ceil_to_step(x: int, step: int) -> int:
        return step * math.ceil(x / step)
    min_minute = _ceil_to_step(min_allowed.minute if min_allowed >= start_of_hour else 0, minute_step)
    max_minute = max_allowed.minute if max_allowed <= end_of_hour else 59
    minute_options = list(range(min_minute, max_minute + 1, minute_step)) or [min_minute]

    cur_minute = st.session_state.get(f"{key_prefix}_m", default_m)
    if cur_minute not in minute_options:
        cur_minute = minute_options[0]

    # --- Render the three widgets with *filtered* options (no invalid choices shown)
    c1, c2, c3 = st.columns([0.4, 0.4, 0.2])
    with c1:
        hour = st.selectbox(f"{label} — Hour", hour_options,
                            index=hour_options.index(cur_hour),
                            key=f"{key_prefix}_h")
    with c2:
        minute = st.selectbox("Minute", minute_options,
                              index=minute_options.index(cur_minute),
                              key=f"{key_prefix}_m")
    with c3:
        period = st.selectbox("AM / PM", period_options,
                              index=period_options.index(cur_period),
                              key=f"{key_prefix}_p")

    # Return a proper 24h time
    return _to_dt(hour, minute, period).time()


# ---- FORMS ----
# Replace hardcoded list with get_supervisors() from data.py after backend connection.

# def extra_work_form(staff_id: int, selected_date=None):
#     from datetime import datetime

#     st.markdown("### Record Extra Work")

#     # Time pickers OUTSIDE the form so the message updates live
#     start_t = _twelve_hour_picker("Start time", default_h=18, default_m=0, default_period="PM", key_prefix="ew_start")
#     end_t   = _twelve_hour_picker("End time",   default_h=20, default_m=0, default_period="PM", key_prefix="ew_end")

#     valid = within_working_hours(start_t, end_t, start_hour=0, end_hour=24)
#     duration = (end_t.hour + end_t.minute/60) - (start_t.hour + start_t.minute/60)

#     if valid:
#         st.info(f"🕓 You are recording **{round(duration, 2)} h** of extra work.")
#     else:
#         st.warning("Please ensure **End > Start**.")

#     with st.form("extra_work_form", clear_on_submit=False):
#         desc = st.text_area("Duty / description", key="desc_rec")
#         sup_list = get_staff_supervisors()
#         labels = [
#             (f"{s['supervisor_name']} ({s['supervisor_email']})" if s.get("supervisor_email") else s["supervisor_name"])
#             for s in sup_list
#         ] or ["— No supervisors found —"]
#         choice = st.selectbox("Supervisor", labels, key="sup_rec")
#         selected_sup = sup_list[labels.index(choice)] if sup_list else {"supervisor_name": "", "supervisor_email": ""}
        
#         submitted = st.form_submit_button("Submit Extra Work Record", disabled=not valid, type="primary")

#     if submitted:
#         if not valid:
#             st.toast("❌ End time must be later than Start time.", icon="❌")
#             return
        
#         payload = {
#             "hours_earned": round(duration, 2),
#             "date_earned": selected_date.strftime(DATE_FMT),
#             "leave_description": desc,
#             "supervisor_name": selected_sup.get("supervisor_name", ""),
#             "supervisor_email": selected_sup.get("supervisor_email", ""),
#             "start_time": start_t.strftime("%H:%M:00"),
#             "end_time": end_t.strftime("%H:%M:00"),
#         }

#         res = create_extra_work(payload)
#         if res.get("ok") is False:
#             msg = res.get("message") or res.get("error") or "Failed to record."
#             st.toast(f"{msg}", icon="❌")
#         else:
#             st.toast(f"{res.get('message', 'Submitted successfully!')}", icon="✅")
#             st.session_state.cal_rev += 1
        
#         st.rerun()

# def extra_work_form(staff_id: int, selected_date=None):
#     from datetime import datetime
#     import base64
#     import streamlit as st

#     st.markdown("### Record Extra Work")

#     # Time pickers OUTSIDE the form so the message updates live
#     start_t = _twelve_hour_picker("Start time", default_h=18, default_m=0, default_period="PM", key_prefix="ew_start")
#     end_t   = _twelve_hour_picker("End time",   default_h=20, default_m=0, default_period="PM", key_prefix="ew_end")

#     valid = within_working_hours(start_t, end_t, start_hour=0, end_hour=24)
#     duration = (end_t.hour + end_t.minute/60) - (start_t.hour + start_t.minute/60)

#     if valid:
#         st.info(f"🕓 You are recording **{round(duration, 2)} h** of extra work.")
#     else:
#         st.warning("Please ensure **End > Start**.")

#     with st.form("extra_work_form", clear_on_submit=False):
#         desc = st.text_area("Duty / description", key="desc_rec")

#         # File uploader for attachments
#         uploaded_file = st.file_uploader(
#             "Attach supporting document (optional)",
#             type=["pdf", "png", "jpg", "jpeg", "docx"],
#             key="attachment"
#         )
#         file_content_b64 = None
#         file_name = None
#         if uploaded_file is not None:
#             file_content_b64 = base64.b64encode(uploaded_file.read()).decode("utf-8")
#             file_name = uploaded_file.name

#         # Supervisor selection
#         sup_list = get_staff_supervisors()
#         labels = [
#             (f"{s['supervisor_name']} ({s['supervisor_email']})" if s.get("supervisor_email") else s["supervisor_name"])
#             for s in sup_list
#         ] or ["— No supervisors found —"]
#         choice = st.selectbox("Supervisor", labels, key="sup_rec")
#         selected_sup = sup_list[labels.index(choice)] if sup_list else {"supervisor_name": "", "supervisor_email": ""}

#         submitted = st.form_submit_button("Submit Extra Work Record", disabled=not valid, type="primary")

#     if submitted:
#         if not valid:
#             st.toast("❌ End time must be later than Start time.", icon="❌")
#             return

#         # Build payload
#         payload = {
#             "hours_earned": round(duration, 2),
#             "date_earned": selected_date.strftime(DATE_FMT),
#             "leave_description": desc,
#             "supervisor_name": selected_sup.get("supervisor_name", ""),
#             "supervisor_email": selected_sup.get("supervisor_email", ""),
#             "start_time": start_t.strftime("%H:%M:00"),
#             "end_time": end_t.strftime("%H:%M:00"),
#             "attachment_name": file_name,
#             "attachment_content": file_content_b64,
#         }

#         # Send to backend
#         res = create_extra_work(payload)
#         if res.get("ok") is False:
#             msg = res.get("message") or res.get("error") or "Failed to record."
#             st.toast(f"{msg}", icon="❌")
#         else:
#             st.toast(f"{res.get('message', 'Submitted successfully!')}", icon="✅")
#             st.session_state.cal_rev += 1

#         st.rerun()


# def extra_work_form(staff_id: int, selected_date=None):
#     st.markdown("### Record Extra Work")

#     # Time pickers
#     start_t = _twelve_hour_picker("Start time", default_h=18, default_m=0, default_period="PM", key_prefix="ew_start")
#     end_t   = _twelve_hour_picker("End time", default_h=20, default_m=0, default_period="PM", key_prefix="ew_end")

#     valid = within_working_hours(start_t, end_t, start_hour=0, end_hour=24)
#     duration = (end_t.hour + end_t.minute/60) - (start_t.hour + start_t.minute/60)

#     if valid:
#         st.info(f"🕓 You are recording **{round(duration, 2)} h** of extra work.")
#     else:
#         st.warning("Please ensure **End > Start**.")

    # # ✅ Compulsory confirmation OUTSIDE the form
    # confirm = st.checkbox("I confirm that the information above is correct and I want to submit.", key="confirm_submit")

#     with st.form("extra_work_form", clear_on_submit=False):
#         desc = st.text_area("Duty / description", key="desc_rec")

#         # File uploader NEW!
#         uploaded_file = st.file_uploader("Attach supporting document (optional)", type=["pdf","png","jpg","jpeg","docx"])
#         file_name, file_content_b64 = None, None
#         if uploaded_file is not None:
#             file_name = uploaded_file.name
#             file_bytes = uploaded_file.read()
#             file_content_b64 = base64.b64encode(file_bytes).decode("utf-8")

#         # Supervisor selection
#         sup_list = get_staff_supervisors()
#         labels = [
#             f"{s['supervisor_name']} ({s['supervisor_email']})" if s.get("supervisor_email") else s["supervisor_name"]
#             for s in sup_list
#         ] or ["— No supervisors found —"]
#         choice = st.selectbox("Supervisor", labels, key="sup_rec")
#         selected_sup = sup_list[labels.index(choice)] if sup_list else {"supervisor_name": "", "supervisor_email": ""}
        
#         # Submit button now checks session_state.confirm_submit
#         submitted = st.form_submit_button(
#             "Submit Extra Work Record", 
#             disabled=not valid or not st.session_state.confirm_submit,
#             type="primary"
#         )

#     if submitted:
#         if not valid:
#             st.toast("❌ End time must be later than Start time.", icon="❌")
#             return

#         payload = {
#             "hours_earned": round(duration, 2),
#             "date_earned": selected_date.strftime("%Y-%m-%d"),
#             "leave_description": desc,
#             "supervisor_name": selected_sup.get("supervisor_name", ""),
#             "supervisor_email": selected_sup.get("supervisor_email", ""),
#             "start_time": start_t.strftime("%H:%M:00"),
#             "end_time": end_t.strftime("%H:%M:00"),
#             "attachment_name": file_name,
#             "attachment_content": file_content_b64,
#         }

#         # Send to backend
#         res = create_extra_work(payload)
#   # make sure this sends JSON to Flask
#         if res.get("ok") is False:
#             msg = res.get("message") or res.get("error") or "Failed to record."
#             st.toast(f"{msg}", icon="❌")
#         else:
#             st.toast(f"{res.get('message', 'Submitted successfully!')}", icon="✅")
#             st.session_state.cal_rev += 1

#         st.rerun()

def extra_work_form(staff_id: int, selected_date=None):
    from datetime import datetime
    import base64
    import streamlit as st

    st.markdown("### Record Extra Work")

    # Time pickers OUTSIDE the form so the message updates live
    start_t = _twelve_hour_picker("Start time", default_h=18, default_m=0, default_period="PM", key_prefix="ew_start")
    end_t   = _twelve_hour_picker("End time",   default_h=20, default_m=0, default_period="PM", key_prefix="ew_end")

    valid = within_working_hours(start_t, end_t, start_hour=0, end_hour=24)
    duration = (end_t.hour + end_t.minute/60) - (start_t.hour + start_t.minute/60)

    if valid:
        st.info(f"🕓 You are recording **{round(duration, 2)} h** of extra work.")
    else:
        st.warning("Please ensure **End > Start**.")

    # ✅ Compulsory confirmation OUTSIDE the form
    confirm = st.checkbox("I confirm that the information above is correct and I want to submit.", key="confirm_submit")

    with st.form("extra_work_form", clear_on_submit=False):
        desc = st.text_area("Duty / description", key="desc_rec")

        # File uploader for attachments
        uploaded_file = st.file_uploader(
            "Attach supporting document (optional)",
            type=["pdf", "png", "jpg", "jpeg", "docx"],
            key="attachment"
        )
        # file_content_b64 = None
        # file_name = None
        # if uploaded_file is not None:
        #     file_content_b64 = base64.b64encode(uploaded_file.read()).decode("utf-8")
        #     file_name = uploaded_file.name
        if uploaded_file is not None:
            st.session_state["uploaded_file_name"] = uploaded_file.name
            st.session_state["uploaded_file_content"] = base64.b64encode(uploaded_file.read()).decode("utf-8")

        # Supervisor selection
        sup_list = get_staff_supervisors()
        labels = [
            (f"{s['supervisor_name']} ({s['supervisor_email']})" if s.get("supervisor_email") else s["supervisor_name"])
            for s in sup_list
        ] or ["— No supervisors found —"]
        choice = st.selectbox("Supervisor", labels, key="sup_rec")
        selected_sup = sup_list[labels.index(choice)] if sup_list else {"supervisor_name": "", "supervisor_email": ""}

        submitted = st.form_submit_button(
            "Submit Extra Work Record", 
            disabled=not valid or not st.session_state.confirm_submit,
            type="primary")
        
    if submitted:
        if not valid:
            st.toast("❌ End time must be later than Start time.", icon="❌")
            return

        # Build payload
        payload = {
            "hours_earned": round(duration, 2),
            "date_earned": selected_date.strftime(DATE_FMT),
            "leave_description": desc,
            "supervisor_name": selected_sup.get("supervisor_name", ""),
            "supervisor_email": selected_sup.get("supervisor_email", ""),
            "start_time": start_t.strftime("%H:%M:00"),
            "end_time": end_t.strftime("%H:%M:00"),
            # "attachment_name": file_name,
            # "attachment_content": file_content_b64,
            "attachment_name": st.session_state.get("uploaded_file_name"),
            "attachment_content": st.session_state.get("uploaded_file_content"),
        }
        # st.write(payload)  # Debug: check if file data exists

        # Send to backend
        # res = create_extra_work(payload)
        # if res.get("ok") is False:
        #     msg = res.get("message") or res.get("error") or "Failed to record."
        #     st.toast(f"{msg}", icon="❌")
        # else:
        #     st.toast(f"{res.get('message', 'Submitted successfully!')}", icon="✅")
        #     st.session_state.cal_rev += 1

        # st.rerun()
        url = f"http://localhost:8000/api/staff/{staff_id}/extra_work"

        #use json=payload to send proper JSON
        response = requests.post(url, json=payload)

        if response.status_code in (200, 201):
            st.success(f"Extra work submitted successfully! ID: {response.json().get('id')}")
        else:
            st.error(f"Failed to submit extra work: {response.json()}")
            st.write(payload)  # Debug: check exactly what was sent

        return response.json()

##### --- frontend can show this??? for the above
# for rec in records:
#     st.write(f"Hours: {rec['hours_earned']}")
#     if rec['attachment_path']:
#         st.download_button("Download attachment", open(rec['attachment_path'], "rb").read(), file_name=os.path.basename(rec['attachment_path']))
# ####


def time_off_form(staff_id: int, selected_date=None):
    from datetime import datetime, timedelta, time as dtime

    st.markdown("### 🌴 Apply for Time Off")

    # Ensure a date is selected
    if selected_date is None:
        st.warning("⚠️ Please select a date to continue.")
        return

    # --- NEW: Block past dates ---
    today = datetime.now().date()
    if selected_date < today:
        st.error("🚫 You cannot apply for time-off on past dates. Please choose another date.")
        return
    # ------------------------------
    
    # Cache capacity check per session
    if "capacity_check" not in st.session_state:
        st.session_state.capacity_check = {}
    
    date_str = selected_date.strftime("%Y-%m-%d")
    
    # Only check capacity once per date in this session
    if date_str not in st.session_state.capacity_check:
        capacity_data = get_calendar_capacity()
        fully_booked_dates = set(capacity_data.get("fully_booked_dates", []))
        max_capacity = capacity_data.get("max_capacity", 2)
        is_fully_booked = date_str in fully_booked_dates
        st.session_state.capacity_check[date_str] = {
            "is_fully_booked": is_fully_booked,
            "max_capacity": max_capacity
        }
    
    check = st.session_state.capacity_check[date_str]
    
    if check["is_fully_booked"]:
        st.error(f"🚫 **This date is fully booked.** Maximum {check['max_capacity']} staff can take time-off per day.")
        st.info("Please select a different date or contact your supervisor for exceptions.")
        return
    
    # Time pickers OUTSIDE form for live feedback
    start_t = _twelve_hour_picker("Start time", default_h=9, default_m=0, default_period="AM", key_prefix="start")

    # Balance
    bal = get_balance(staff_id)
    remaining_h = float(bal.get("claimable_hours", 0.0))  # Fixed: use claimable_hours

    # Workday bounds
    work_start_dt = datetime.combine(selected_date, dtime(8, 0))
    work_end_dt   = datetime.combine(selected_date, dtime(18, 0))
    dt_start      = datetime.combine(selected_date, start_t)

    # Auto-capped end-time picker
    end_t = _twelve_hour_end_picker_capped(
        label="End time",
        start_dt=dt_start,
        remaining_h=remaining_h,
        work_end_dt=work_end_dt,
        key_prefix="end",
        minute_step=1,
        default_h=10,
        default_m=0,
        default_period="AM",
    )
    dt_end = datetime.combine(selected_date, end_t)
    claimed_h = max(0.0, (dt_end - dt_start).total_seconds() / 3600.0)

    # Validity checks
    end_after_start = dt_end > dt_start
    within_hours = (dt_start >= work_start_dt) and (dt_end <= work_end_dt)
    exceeds_credits = (claimed_h - remaining_h) > 1e-9

    # Live guidance OUTSIDE form
    st.caption(f"You have **{remaining_h:.2f} h** remaining.")
    if end_after_start:
        st.info(f"🕓 You are requesting **{claimed_h:.2f} h** of time-off.")
    st.caption(
        f"Applications are limited to **{work_start_dt.strftime('%I:%M %p')} – {work_end_dt.strftime('%I:%M %p')}**."
    )
    # ✅ Compulsory confirmation OUTSIDE the form
    confirm = st.checkbox("I confirm that the information above is correct and I want to submit.", key="confirm_submit")

    # Supervisor selection + reason INSIDE form
    with st.form("timeoff_form", clear_on_submit=False):
        sup_list = get_staff_supervisors()
        labels = [
            (f"{s['supervisor_name']} ({s['supervisor_email']})"
             if s.get('supervisor_email') else s['supervisor_name'])
            for s in sup_list
        ] or ["— No supervisors found —"]
        choice = st.selectbox("Supervisor", labels, key="sup_app")
        selected_sup = sup_list[labels.index(choice)] if sup_list else {"supervisor_name": "", "supervisor_email": ""}

        reason = st.text_input("Reason (optional)", key="reason_app")

        submit_disabled = (remaining_h <= 0) or (not within_hours) or (not end_after_start) or exceeds_credits
        submitted = st.form_submit_button("Submit Time-Off Request", disabled=submit_disabled, type="primary")

    # Submit handler
    if submitted:
        payload = {
            "hours_to_clear": f"{round(claimed_h, 2)} Hours",
            "hours_to_clear_num": round(claimed_h, 2),
            "date_to_clear": selected_date.strftime(DATE_FMT),
            "start_date": selected_date.strftime(DATE_FMT),
            "end_date": selected_date.strftime(DATE_FMT),
            "start_time": dt_start.strftime("%H:%M:00"),
            "end_time": dt_end.strftime("%H:%M:00"),
            "supervisor_name": selected_sup.get("supervisor_name", ""),
            "supervisor_email": selected_sup.get("supervisor_email", ""),
            "responder_email": "",
            "leave_description": reason or "",
        }

        res = create_timeoff(payload)
        if res.get("ok") is False:
            msg = res.get("message") or res.get("error") or "Failed to submit request."
            st.toast(f"{msg}", icon="❌")
        else:
            st.toast(f"{res.get('message', 'Submitted successfully! Your time-off is now Pending.')}", icon="✅")
            st.session_state.cal_rev += 1
        
        st.rerun()