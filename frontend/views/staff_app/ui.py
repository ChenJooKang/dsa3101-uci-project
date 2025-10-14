import streamlit as st
import pandas as pd
from datetime import datetime, date
from streamlit_calendar import calendar

from .data import (
    ensure_db, seed_data, get_balance, get_calendar_events, get_day_events_df,
)
from .helpers import legend, DATE_FMT
from .forms import extra_work_form, time_off_form

# Replace later with: Same layout, but all data calls (from data.py) become backend queries.

def _init_session_defaults():
    if "cal_rev" not in st.session_state:
        st.session_state.cal_rev = 0
    if "selected_date" not in st.session_state:
        st.session_state.selected_date = date.today()
    if "selected_action" not in st.session_state:
        st.session_state.selected_action = "— Pick an action —"

def _to_local_date(iso: str):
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

# ---- migrate to dashboard view but i'm keeping the code here first jic ----
def _all_records_table(staff_id: int):
    db = st.session_state.db
    rows = []
    for e in db["earned"]:
        if e["staff_id"] != staff_id: 
            continue
        rows.append({
            "Type": "Hours Earned",
            "Date": e["date"],
            "Status": e.get("status", ""),
            "Expiry Date": e.get("expiry_date"),
            "Supervisor": e.get("supervisor", ""),
            "Hours": e.get("hours", ""),
            "Description": e.get("description", ""),
        })
    for c in db["claims"]:
        if c["staff_id"] != staff_id: 
            continue
        rows.append({
            "Type": "Time Off",
            "Date": c["date"],
            "Status": c.get("status", ""),
            "Expiry Date": None,
            "Supervisor": c.get("supervisor", ""),
            "Hours": c.get("duration_hours", ""),
            "Description": c.get("reason", ""),
        })

    with st.expander("Show all records"):
        if not rows:
            st.caption("No records yet.")
            return
        df = pd.DataFrame(rows)

        f1, f2, f3 = st.columns([1, 1, 1])
        with f1:
            type_filter = st.multiselect("Type", sorted(df["Type"].dropna().unique().tolist()), default=[])
        with f2:
            status_filter = st.multiselect("Status", sorted(df["Status"].dropna().unique().tolist()), default=[])
        with f3:
            supervisor_filter = st.multiselect("Supervisor", sorted([s for s in df["Supervisor"].dropna().unique().tolist() if s]), default=[])

        cdr1, cdr2 = st.columns(2)
        with cdr1:
            # Date range (defaults to min/max in data)
            min_d = pd.to_datetime(df["Date"]).min().date()
            max_d = pd.to_datetime(df["Date"]).max().date()
            date_range = st.date_input("Date range", (min_d, max_d))
        with cdr2:
            text_search = st.text_input("Search Description (contains)", "")

        filt = df.copy()
        if type_filter:
            filt = filt[filt["Type"].isin(type_filter)]
        if status_filter:
            filt = filt[filt["Status"].isin(status_filter)]
        if supervisor_filter:
            filt = filt[filt["Supervisor"].isin(supervisor_filter)]
        if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
            start_d, end_d = date_range
            if start_d and end_d:
                filt = filt[
                    (pd.to_datetime(filt["Date"]).dt.date >= start_d)
                    & (pd.to_datetime(filt["Date"]).dt.date <= end_d)
                ]
        if text_search.strip():
            mask = filt["Description"].fillna("").str.contains(text_search, case=False, na=False)
            filt = filt[mask]

        disp = filt.copy()
        disp["Date"] = pd.to_datetime(disp["Date"]).dt.strftime("%Y-%m-%d")
        disp["Expiry Date"] = disp["Expiry Date"].apply(lambda x: x.strftime("%Y-%m-%d") if pd.notnull(x) else "")
        disp = disp.sort_values(by=["Date", "Type"], ascending=[False, True])
        st.dataframe(disp[["Type", "Date", "Status", "Expiry Date", "Supervisor", "Hours", "Description"]],
                     hide_index=True, use_container_width=True)

def show_staff_view():
    # Sidebar (profile + logout)
    user = st.session_state.get("user", "")
    st.sidebar.success(f"👤 {user.title()} (Staff)")
    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()

    ensure_db()
    _init_session_defaults()

    STAFF_ID = 1103
    seed_data(STAFF_ID)

    st.title("🗓️ Staff Calendar — Time Off & Extra Work")

    bal = get_balance(STAFF_ID)
    c1, c2, c3 = st.columns(3)
    c1.metric("Earned", f"{bal['earned']} h")
    c2.metric("Used", f"{bal['used']} h")
    c3.metric("Remaining", f"{bal['remaining']} h")

    st.divider()
    # legend()
    # st.divider()

    # ---- Calendar ----
    cal_options = {
        "initialView": "dayGridMonth",
        "views": {
            "threeMonth": {
                "type": "multiMonthYear",
                "duration": { "months": 3 },
                "dateIncrement": { "months": 1 }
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
        "titleFormat": { "year": "numeric", "month": "long" },
        "dayMaxEventRows": True
    }

    left, right = st.columns([1, 9], gap="small")

    with left:
        # compact legend
        legend(compact=True)

    with right:
        cal_selection = calendar(
            events=get_calendar_events(STAFF_ID),
            options=cal_options,
            key=f"fullcalendar_{st.session_state.cal_rev}",
        )

    # Persist selected date from clicks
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

    selected_date = st.session_state.selected_date
    st.markdown(f"#### 📍 Selected: **{selected_date.strftime('%d %b %Y')}**")

    # Day details
    day_df = get_day_events_df(STAFF_ID, selected_date)
    if day_df.empty:
        st.info("No records on this date yet.")
    else:
        from .helpers import status_icon, fmt_ampm
        for _, r in day_df.iterrows():
            title = f"{status_icon(r['status'])} {r['type']} · {r['hours']} h · {r['status']}"
            with st.expander(title):
                if r.get("start_time") or r.get("end_time"):
                    st.markdown(f"**Time:** {fmt_ampm(r.get('start_time',''))} – {fmt_ampm(r.get('end_time',''))}")
                st.markdown(f"**Supervisor:** {r['supervisor'] or '—'}")
                if r.get("description"): st.markdown(f"**Description:** {r['description']}")
                if r['type'] == "Extra Work" and r.get("expiry_date"):
                    st.markdown(f"**Info:** Expires {r['expiry_date']}")
    
    # migrated to dashboard view 
    # _all_records_table(STAFF_ID)

    st.divider()
    st.subheader("✏️ Actions")
    action = st.selectbox("Choose an action for this date",
                          ["— Pick an action —", "Record Extra Work", "Apply for Time Off"],
                          key="selected_action")
    if action == "Record Extra Work":
        extra_work_form(STAFF_ID, selected_date)
    elif action == "Apply for Time Off":
        time_off_form(STAFF_ID, selected_date)
