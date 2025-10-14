# This file handles user interactions, record and apply time off 

import streamlit as st
import math
from datetime import time as dtime
from datetime import datetime, timedelta
from .helpers import within_working_hours, DATE_FMT, set_notice, show_notice
from .data import create_extra_work, create_timeoff, get_balance, timeoff_count_on, DAILY_TIMEOFF_LIMIT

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
# def _twelve_hour_end_picker_capped(
#     label: str,
#     start_dt: datetime,
#     remaining_h: float,
#     work_end_dt: datetime,
#     key_prefix: str = "end",
#     minute_step: int = 1,          # keep same minute granularity as your start picker
#     default_h: int = 10,
#     default_m: int = 0,
#     default_period: str = "AM",
# ):
#     """
#     End time picker rendered as (Hour, Minute, AM/PM) but with choices filtered so that
#     only valid end times are selectable:
#       - strictly > start_dt
#       - ≤ start_dt + remaining_h
#       - ≤ work_end_dt
#     Returns a 24h dtime.
#     """

#     # Bounds
#     if remaining_h <= 0:
#         # Nothing selectable—render disabled-looking boxes
#         c1, c2, c3 = st.columns([0.4, 0.4, 0.2])
#         with c1: st.selectbox(f"{label} — Hour", [f"—"], index=0, disabled=True, key=f"{key_prefix}_h_disabled")
#         with c2: st.selectbox("Minute", [f"—"], index=0, disabled=True, key=f"{key_prefix}_m_disabled")
#         with c3: st.selectbox("AM / PM", [f"—"], index=0, disabled=True, key=f"{key_prefix}_p_disabled")
#         return start_dt.time()

#     min_end_dt = start_dt + timedelta(minutes=minute_step)                 # must be after start
#     max_end_by_credits = start_dt + timedelta(hours=remaining_h)
#     max_end_dt = min(max_end_by_credits, work_end_dt)                      # hard cap at 6 PM

#     if min_end_dt >= max_end_dt:
#         c1, c2, c3 = st.columns([0.4, 0.4, 0.2])
#         with c1: st.selectbox(f"{label} — Hour",  [f"No valid"], index=0, disabled=True, key=f"{key_prefix}_h_none")
#         with c2: st.selectbox("Minute",           [f"—"],      index=0, disabled=True, key=f"{key_prefix}_m_none")
#         with c3: st.selectbox("AM / PM",          [f"—"],      index=0, disabled=True, key=f"{key_prefix}_p_none")
#         return start_dt.time()

#     def _to_dt(h12: int, m: int, period: str) -> datetime:
#         h24 = (h12 % 12) + (12 if period == "PM" else 0)
#         if period == "AM" and h12 == 12: h24 = 0
#         if period == "PM" and h12 == 12: h24 = 12
#         return datetime.combine(start_dt.date(), dtime(h24, m))

#     # Which periods are even possible in the allowed range?
#     period_options = []
#     if _to_dt(11, 59, "AM") >= min_end_dt and _to_dt(12, 0, "AM") <= max_end_dt:  # any AM window overlap
#         period_options.append("AM")
#     if _to_dt(12, 0, "PM") <= max_end_dt and _to_dt(12, 0, "PM") >= min_end_dt or \
#        _to_dt(1, 0,  "PM") <= max_end_dt:  # any PM window overlap
#         # More robust: check if [min_end_dt, max_end_dt] intersects any PM time in the day
#         if max(min_end_dt, _to_dt(12,0,"PM")) <= min(max_end_dt, _to_dt(11,59,"PM")):
#             period_options.append("PM")

#     # Choose a period default that's valid
#     cur_period = st.session_state.get(f"{key_prefix}_p", default_period)
#     if cur_period not in period_options:
#         cur_period = period_options[0]

#     # Given a period, compute which hours are valid
#     def _hour_has_any_minute(h12: int, period: str) -> bool:
#         start_of_hour = _to_dt(h12, 0, period)
#         end_of_hour   = _to_dt(h12, 59, period)
#         latest_start  = max(min_end_dt, start_of_hour)
#         earliest_end  = min(max_end_dt, end_of_hour)
#         return latest_start <= earliest_end

#     hour_options = [h for h in range(1, 13) if _hour_has_any_minute(h, cur_period)]
#     # Choose hour default from state or sane default
#     cur_hour = st.session_state.get(f"{key_prefix}_h", default_h)
#     if cur_hour not in hour_options:
#         cur_hour = hour_options[0]

#     # For the chosen period+hour, find min/max minutes
#     start_of_hour = _to_dt(cur_hour, 0, cur_period)
#     end_of_hour   = _to_dt(cur_hour, 59, cur_period)
#     min_allowed   = max(min_end_dt, start_of_hour)
#     max_allowed   = min(max_end_dt, end_of_hour)

#     # Build minute options with the requested step
#     def _ceil_to_step(x: int, step: int) -> int:
#         return step * math.ceil(x / step)
#     min_minute = _ceil_to_step(min_allowed.minute if min_allowed >= start_of_hour else 0, minute_step)
#     max_minute = max_allowed.minute if max_allowed <= end_of_hour else 59
#     minute_options = list(range(min_minute, max_minute + 1, minute_step)) or [min_minute]

#     cur_minute = st.session_state.get(f"{key_prefix}_m", default_m)
#     if cur_minute not in minute_options:
#         cur_minute = minute_options[0]

#     # --- Render the three widgets with *filtered* options (no invalid choices shown)
#     c1, c2, c3 = st.columns([0.4, 0.4, 0.2])
#     with c1:
#         hour = st.selectbox(f"{label} — Hour", hour_options,
#                             index=hour_options.index(cur_hour),
#                             key=f"{key_prefix}_h")
#     with c2:
#         minute = st.selectbox("Minute", minute_options,
#                               index=minute_options.index(cur_minute),
#                               key=f"{key_prefix}_m")
#     with c3:
#         period = st.selectbox("AM / PM", period_options,
#                               index=period_options.index(cur_period),
#                               key=f"{key_prefix}_p")

#     # Return a proper 24h time
#     return _to_dt(hour, minute, period).time()


# ---- FORMS ----

# Replace hardcoded list with get_supervisors() from data.py after backend connection.
def extra_work_form(staff_id: int, selected_date=None):
    from datetime import datetime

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

    with st.form("extra_work_form", clear_on_submit=False):
        desc = st.text_area("Duty / description", key="desc_rec")
        supervisor_rec = st.selectbox("Supervisor", ["Jane Doe", "John Tan", "Mary Lim"], key="sup_rec")

        submitted = st.form_submit_button("Submit Extra Work Record", disabled=not valid)

    if submitted:
        if not valid:
            set_notice("extra", "error", "End time must be later than Start time.")
            st.rerun()

        payload = {
            "staff_id": staff_id,
            "date_done": selected_date.strftime(DATE_FMT),
            "hours": round(duration, 2),
            "description": desc,
            "supervisor": supervisor_rec,
            "start_time": start_t.strftime("%H:%M"),
            "end_time": end_t.strftime("%H:%M"),
        }
        res = create_extra_work(payload)
        if res["ok"]:
            set_notice("extra", "success", f"Submitted successfully! Recorded as Pending (expires {res['expiry_date']}).")
            st.session_state.cal_rev += 1
        else:
            set_notice("extra", "error", "Failed to record.")
        st.rerun()

    show_notice("extra", in_form=False)


# Replace hardcoded list with get_supervisors() from data.py after backend connection.
# error message shwon when exceed remaining credits version
def time_off_form(staff_id: int, selected_date=None):
    from datetime import datetime, timedelta  # local import to avoid file-level clashes

    st.markdown("### Apply for Time Off")

    # --- Time pickers OUTSIDE the form so messages update live on change ---
    start_t = _twelve_hour_picker("Start time", default_h=9,  default_m=0, default_period="AM", key_prefix="start")
    end_t   = _twelve_hour_picker("End time",   default_h=10, default_m=0, default_period="AM", key_prefix="end")

    # --- Balance & basic computations ---
    bal = get_balance(staff_id)
    remaining_h = float(bal.get("remaining", 0.0))

    dt_start = datetime.combine(selected_date, start_t)
    dt_end   = datetime.combine(selected_date, end_t)
    claimed_h = max(0.0, (dt_end - dt_start).total_seconds() / 3600.0)

    end_after_start = dt_end > dt_start
    within_hours = within_working_hours(start_t, end_t)  # 8:00–18:00 gate
    exceeds_credits = (claimed_h - remaining_h) > 1e-9

    # Latest allowable end time based on remaining credits
    latest_allowable_end = (dt_start + timedelta(hours=remaining_h)).time()

    # --- Guidance (live) ---
    st.caption(f"You have **{remaining_h:.2f} h** remaining.")
    st.caption(
        f"If you start at **{dt_start.strftime('%I:%M %p')}**, "
        f"the latest allowable end is **{latest_allowable_end.strftime('%I:%M %p')}**."
    )
    booked = timeoff_count_on(selected_date)
    st.caption(f"Time-off booked for this date: **{booked}/{DAILY_TIMEOFF_LIMIT}**")

    # --- NEW: show the requested duration ---
    if end_after_start:
        st.info(f"🕓 You are requesting **{claimed_h:.2f} h** of time-off.")

    # --- Show BOTH messages when needed (no elif) ---
    if not end_after_start or not within_hours:
        st.warning("Please choose within **8:00 AM–6:00 PM** and ensure **End > Start**.")
    if remaining_h > 0 and end_after_start and exceeds_credits:
        st.error(
            f"Selected duration **{claimed_h:.2f} h** exceeds your remaining credits "
            f"(**{remaining_h:.2f} h**). Set end time to **{latest_allowable_end.strftime('%I:%M %p')}** or earlier."
        )

    # --- Non-time inputs + submit inside the form ---
    with st.form("timeoff_form", clear_on_submit=False):
        supervisor_app = st.selectbox("Supervisor", ["Jane Doe", "John Tan", "Mary Lim"], key="sup_app")
        reason = st.text_input("Reason (optional)", key="reason_app")

        submit_disabled = (remaining_h <= 0) or (not within_hours) or (not end_after_start) or exceeds_credits
        submitted = st.form_submit_button("Submit Time-Off Request", disabled=submit_disabled)

    # --- On submit: revalidate and save ---
    if submitted:
        # Recompute defensively (use the picker-combined values if present)
        dt_start = datetime.combine(selected_date, st.session_state.get("start_time", start_t) or start_t)
        dt_end   = datetime.combine(selected_date, st.session_state.get("end_time",   end_t)   or end_t)
        claimed_h = max(0.0, (dt_end - dt_start).total_seconds() / 3600.0)

        end_after_start = dt_end > dt_start
        within_hours = within_working_hours(dt_start.time(), dt_end.time())
        exceeds_credits = (claimed_h - remaining_h) > 1e-9

        if (remaining_h <= 0) or (not within_hours) or (not end_after_start) or exceeds_credits:
            set_notice("timeoff", "error", "Invalid request: check working hours, order, and remaining credits.")
            st.rerun()

        payload = {
            "staff_id": staff_id,
            "date": selected_date.strftime(DATE_FMT),
            "duration_hours": round(claimed_h, 2),
            "reason": reason,
            "supervisor": supervisor_app,
            "start_time": dt_start.strftime("%H:%M"),
            "end_time": dt_end.strftime("%H:%M"),
        }
        res = create_timeoff(payload)
        if res["ok"]:
            set_notice("timeoff", "success", "Submitted successfully! Your time-off request is now Pending.")
            st.session_state.cal_rev += 1
        else:
            if res.get("error") == "LIMIT":
                set_notice("timeoff", "error", res.get("message", "This date is fully booked."))
            else:
                set_notice("timeoff", "error", "Failed to submit request.")
        st.rerun()

    show_notice("timeoff", in_form=False)


# ---- form for AUTO CAP version ----
# def time_off_form(staff_id: int, selected_date=None):
#     from datetime import datetime, timedelta

#     st.markdown("### 🌴 Apply for Time Off")

#     # Start time (your existing 12h picker)
#     start_t = _twelve_hour_picker("Start time", default_h=9, default_m=0, default_period="AM", key_prefix="start")

#     # Balance & bounds
#     bal = get_balance(staff_id)
#     remaining_h = float(bal.get("remaining", 0.0))

#     work_start_dt = datetime.combine(selected_date, dtime(8, 0))
#     work_end_dt   = datetime.combine(selected_date, dtime(18, 0))
#     dt_start      = datetime.combine(selected_date, start_t)

#     # NEW: End time with same Hour/Minute/AM-PM look, but only valid choices
#     end_t = _twelve_hour_end_picker_capped(
#         label="End time",
#         start_dt=dt_start,
#         remaining_h=remaining_h,
#         work_end_dt=work_end_dt,
#         key_prefix="end",
#         minute_step=1,          # make it match your start picker granularity
#         default_h=10,
#         default_m=0,
#         default_period="AM",
#     )

#     dt_end = datetime.combine(selected_date, end_t)

#     # ---- (the rest of your logic: captions, warnings, submit, save) ----
#     def _hours(a, b): return max(0.0, (b - a).total_seconds() / 3600.0)
#     claimed_h        = max(0.0, _hours(dt_start, dt_end))
#     end_after_start  = dt_end > dt_start
#     within_hours     = (dt_start >= work_start_dt) and (dt_end <= work_end_dt)

#     st.caption(f"You have **{remaining_h:.2f} h** remaining.")
#     latest_by_credits = (dt_start + timedelta(hours=remaining_h))
#     st.caption(
#         f"If you start at **{dt_start.strftime('%I:%M %p')}**, the credits cap is "
#         f"**{latest_by_credits.strftime('%I:%M %p')}**, and working-hours cap is "
#         f"**{work_end_dt.strftime('%I:%M %p')}**."
#     )
#     booked = timeoff_count_on(selected_date)
#     st.caption(f"Time-off booked for this date: **{booked}/{DAILY_TIMEOFF_LIMIT}**")

#     if not end_after_start or not within_hours:
#         st.warning("Please choose within **8:00 AM–6:00 PM** and ensure **End > Start**.")

#     with st.form("timeoff_form", clear_on_submit=False):
#         supervisor_app = st.selectbox("Supervisor", ["Jane Doe", "John Tan", "Mary Lim"], key="sup_app")
#         reason = st.text_input("Reason (optional)", key="reason_app")

#         submit_disabled = (remaining_h <= 0) or (not end_after_start) or (not within_hours)
#         submitted = st.form_submit_button("Submit Time-Off Request", disabled=submit_disabled)

#     if submitted:
#         # revalidate + save (same as before)
#         payload = {
#             "staff_id": staff_id,
#             "date": selected_date.strftime(DATE_FMT),
#             "duration_hours": round(claimed_h, 2),
#             "reason": reason,
#             "supervisor": supervisor_app,
#             "start_time": dt_start.strftime("%H:%M"),
#             "end_time": dt_end.strftime("%H:%M"),
#         }
#         res = create_timeoff(payload)
#         if res["ok"]:
#             set_notice("timeoff", "success", "Submitted successfully! Your time-off request is now Pending.")
#             st.session_state.cal_rev += 1
#         else:
#             if res.get("error") == "LIMIT":
#                 set_notice("timeoff", "error", res.get("message", "This date is fully booked."))
#             else:
#                 set_notice("timeoff", "error", "Failed to submit request.")
#         st.rerun()

#     show_notice("timeoff", in_form=False)
