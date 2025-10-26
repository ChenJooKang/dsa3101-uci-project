# import streamlit as st
# import pandas as pd
# from datetime import datetime, date
# from streamlit_calendar import calendar
# import os

# from .data import (
#     get_balance, get_calendar_events, get_day_events_df, _me_name
# )
# from .helpers import legend, DATE_FMT
# from .forms import extra_work_form, time_off_form

# def _init_session_defaults():
#     if "cal_rev" not in st.session_state:
#         st.session_state.cal_rev = 0
#     if "selected_date" not in st.session_state:
#         st.session_state.selected_date = date.today()
#     if "selected_action" not in st.session_state:
#         st.session_state.selected_action = "— Pick an action —"

# def _to_local_date(iso: str):
#     if not isinstance(iso, str) or not iso.strip():
#         return None
#     try:
#         dt_utc = datetime.fromisoformat(iso.replace("Z", "+00:00"))
#         return dt_utc.astimezone().date()
#     except Exception:
#         try:
#             return date.fromisoformat(iso.split("T")[0])
#         except Exception:
#             return None

# def show_staff_view():
#     # Sidebar (profile + logout)
#     user = st.session_state.get("user", "")
#     st.sidebar.success(f"👤 {user.title()} (Staff)")
#     if st.sidebar.button("Logout"):
#         st.session_state.clear()
#         st.rerun()

#     _init_session_defaults()

#     # NOTE: data.py uses st.session_state["staff_name"] via _me_name()
#     # Keep an int staff_id just to satisfy function signatures; the value is unused now.
#     STAFF_ID = 0
#     staff_label = _me_name()

#     st.title(f"🗓️ {staff_label} — Time Off & Extra Work")

#     # KPIs (from backend balance)
#     bal = get_balance(STAFF_ID)
#     c1, c2, c3 = st.columns(3)
#     c1.metric("Earned", f"{bal['earned']:.2f} h")
#     c2.metric("Used", f"{bal['used']:.2f} h")
#     c3.metric("Remaining", f"{bal['remaining']:.2f} h")

#     st.divider()

#     # ---- Calendar ----
#     cal_options = {
#         "initialView": "dayGridMonth",
#         "views": {
#             "threeMonth": {
#                 "type": "multiMonthYear",
#                 "duration": { "months": 3 },
#                 "dateIncrement": { "months": 1 }
#             }
#         },
#         "multiMonthMaxColumns": 3,
#         "multiMonthMinWidth": 0,
#         "initialDate": date.today().isoformat(),
#         "timeZone": "local",
#         "selectable": True,
#         "editable": False,
#         "height": 760,
#         "headerToolbar": {
#             "left": "prev,next today",
#             "center": "title",
#             "right": "threeMonth,dayGridMonth,dayGridWeek,dayGridDay"
#         },
#         "titleFormat": { "year": "numeric", "month": "long" },
#         "dayMaxEventRows": True
#     }

#     left, right = st.columns([1, 9], gap="small")

#     with left:
#         legend(compact=True)

#     with right:
#         cal_selection = calendar(
#             events=get_calendar_events(STAFF_ID),  # pulls from backend via data.py
#             options=cal_options,
#             key=f"fullcalendar_{st.session_state.cal_rev}",
#         )

#     # Persist selected date from clicks
#     new_date = None
#     if isinstance(cal_selection, dict):
#         iso = (
#             cal_selection.get("dateClick", {}).get("date")
#             or cal_selection.get("date")
#             or cal_selection.get("start")
#             or cal_selection.get("event", {}).get("start")
#             or ""
#         )
#         new_date = _to_local_date(iso)
#     elif isinstance(cal_selection, list) and cal_selection:
#         item = cal_selection[0]
#         if isinstance(item, dict):
#             iso = item.get("date") or item.get("start") or item.get("event", {}).get("start") or ""
#             new_date = _to_local_date(iso)

#     if new_date and new_date != st.session_state.selected_date:
#         st.session_state.selected_date = new_date
#         st.session_state.selected_action = "— Pick an action —"
#         st.rerun()

#     selected_date = st.session_state.selected_date
#     st.markdown(f"#### 📍 Selected: **{selected_date.strftime('%d %b %Y')}**")

#     # Day details (from backend via data.py)
#     day_df = get_day_events_df(STAFF_ID, selected_date)
#     if day_df.empty:
#         st.info("No records on this date yet.")
#     else:
#         from .helpers import status_icon, fmt_ampm
#         for _, r in day_df.iterrows():
#             title = f"{status_icon(r['status'])} {r['type']} · {r['hours']} h · {r['status']}"
#             with st.expander(title):
#                 if r.get("start_time") or r.get("end_time"):
#                     st.markdown(f"**Time:** {fmt_ampm(r.get('start_time',''))} – {fmt_ampm(r.get('end_time',''))}")
#                 st.markdown(f"**Supervisor:** {r['supervisor'] or '—'}")
#                 if r.get("description"): st.markdown(f"**Description:** {r['description']}")
#                 if r['type'] == "Extra Work" and r.get("expiry_date"):
#                     st.markdown(f"**Info:** Expires {r['expiry_date']}")

#     st.divider()
#     st.subheader("✏️ Actions")
#     action = st.selectbox(
#         "Choose an action for this date",
#         ["— Pick an action —", "Record Extra Work", "Apply for Time Off"],
#         key="selected_action"
#     )
#     if action == "Record Extra Work":
#         extra_work_form(STAFF_ID, selected_date)
#     elif action == "Apply for Time Off":
#         time_off_form(STAFF_ID, selected_date)


