# uci_supervisor_dashboard.py
import re
import pandas as pd
import datetime as dt
import streamlit as st

st.set_page_config(page_title="UCI Supervisor Dashboard", layout="wide")

USERS = {"supervisor1": {"password": "admin", "name": "Staff 5"}}

if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False
    st.session_state["supervisor_name"] = None

if not st.session_state["logged_in"]:
    st.title("UCI Time-Off — Supervisor Login")
    u = st.text_input("Username")
    p = st.text_input("Password", type="password")
    if st.button("Login"):
        user = USERS.get(u)
        if user and p == user["password"]:
            st.session_state["logged_in"] = True
            st.session_state["supervisor_name"] = user["name"]
            st.toast(f"Welcome {user['name']}")
            st.rerun()
        else:
            st.error("Invalid username or password.")
    st.stop()

st.sidebar.success(f"{st.session_state['supervisor_name']} (Supervisor)")
if st.sidebar.button("Logout"):
    for k in ["logged_in", "supervisor_name", "df"]:
        st.session_state.pop(k, None)
    st.rerun()

AUTO_REJECT_AFTER_DAYS = 7

CSV_PATH = "OTS Smaple Data.csv"

def dparse(s):
    """Safe date parser (DD/MM supported)."""
    return pd.to_datetime(s, errors="coerce", dayfirst=True)

def make_id(email: str, name: str) -> str:
    base = str(email or name).lower()
    if "@" in base:
        base = base.split("@", 1)[0]
    return re.sub(r"[^a-z0-9]", "", base)

@st.cache_data
def load_dataset(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")

    # Clean & title-case headers for nicer UI
    df.columns = [re.sub(r"\s+", " ", c.strip()).title() for c in df.columns]

    # Hours (guard for missing columns)
    if "Number Of Hours Earn" in df.columns:
        df["Number Of Hours Earn"] = pd.to_numeric(df["Number Of Hours Earn"], errors="coerce").fillna(0.0)
    else:
        df["Number Of Hours Earn"] = 0.0
    if "Number Of Hours To Clear" in df.columns:
        df["Number Of Hours To Clear"] = pd.to_numeric(df["Number Of Hours To Clear"], errors="coerce").fillna(0.0)
    else:
        df["Number Of Hours To Clear"] = 0.0

    # Dates (keep originals and parsed)
    for col in ["Start Of Off", "End Of Off", "Date When Off Is Earn", "Created", "Expiry Date"]:
        if col in df.columns:
            df[col] = dparse(df[col])
        else:
            df[col] = pd.NaT

    # Status normalisation
    if "Off Approved/Rejected" in df.columns:
        st_norm = df["Off Approved/Rejected"].astype(str).str.lower().str.strip()
        df["Off Approved/Rejected"] = st_norm.replace({"approve": "approved", "reject": "rejected"})
    else:
        df["Off Approved/Rejected"] = "approved"
    df["Status_Norm"] = df["Off Approved/Rejected"].astype(str).str.lower()

    # Derived IDs
    email_col = "Responder_Email_Any" if "Responder_Email_Any" in df.columns else None
    name_col = "Staff_Name_Any" if "Staff_Name_Any" in df.columns else None
    df["Employee_Id"] = df.apply(lambda x: make_id(x.get(email_col, ""), x.get(name_col, "")), axis=1)

    # Start/End fallbacks for calendar/list
    start_raw = df["Start Of Off"].where(df["Start Of Off"].notna(), df["Date When Off Is Earn"]).where(
        lambda s: s.notna(), df["Created"]
    )
    end_raw = df["End Of Off"].where(df["End Of Off"].notna(), df["Date When Off Is Earn"]).where(
        lambda s: s.notna(), df["Created"]
    )
    df["Start_D"] = pd.to_datetime(start_raw, errors="coerce", dayfirst=True).dt.date
    df["End_D"] = pd.to_datetime(end_raw, errors="coerce", dayfirst=True).dt.date

    # Auto-reject pending > 7 days
    if df["Created"].notna().any():
        pend_mask = df["Status_Norm"].eq("pending") & df["Created"].notna()
        age_days = (pd.Timestamp.today().normalize() - df.loc[pend_mask, "Created"]).dt.days
        df.loc[pend_mask & (age_days > AUTO_REJECT_AFTER_DAYS), "Status_Norm"] = "auto_rejected"
        df.loc[pend_mask & (age_days > AUTO_REJECT_AFTER_DAYS), "Off Approved/Rejected"] = "auto_rejected"

    return df

# Single source of truth in session
if "df" not in st.session_state:
    st.session_state["df"] = load_dataset(CSV_PATH)
df = st.session_state["df"]

tab_dash, tab_cal, tab_approve, tab_bal, tab_hist = st.tabs(
    ["Dashboard", "Calendar / List", "Pending Approvals", "Team Balances", "History"]
)

with tab_dash:
    st.subheader("Supervisor Overview")

    total_pending = (df["Status_Norm"] == "pending").sum()
    total_approved = (df["Status_Norm"] == "approved").sum()
    total_rejected = df["Status_Norm"].isin(["rejected", "auto_rejected"]).sum()
    expiring = ((df["Expiry Date"] - pd.Timestamp.today()).dt.days <= 7).fillna(False).sum()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pending Approvals", total_pending)
    c2.metric("Approved", total_approved)
    c3.metric("Rejected", total_rejected)
    c4.metric("Expiring ≤ 7 days", expiring)

    st.markdown("#### Recent activity")
    recent = df.sort_values("Created", ascending=False).head(8)
    show_cols = [c for c in ["Staff_Name_Any", "Request Type", "Number Of Hours Earn",
                             "Number Of Hours To Clear", "Off Approved/Rejected", "Created"] if c in df.columns]
    st.dataframe(recent[show_cols], use_container_width=True, hide_index=True)

def daterange(start: dt.date, end: dt.date):
    for n in range((end - start).days + 1):
        yield start + dt.timedelta(days=n)

with tab_cal:
    st.subheader("Team Calendar / List")

    colA, colB, colC = st.columns([1.1, 1.1, 1.5])
    with colA:
        view_mode = st.segmented_control("View", ["Calendar", "List"], key="view_mode")
    # default to current month window
    today = dt.date.today()
    default_start = today.replace(day=1)
    next_month = (default_start.replace(day=28) + dt.timedelta(days=7)).replace(day=1)
    default_end = next_month - dt.timedelta(days=1)
    with colB:
        start_date = st.date_input("Start", default_start, key="f_start")
    with colC:
        end_date = st.date_input("End", default_end, key="f_end")

    status_filter = st.multiselect(
        "Statuses", ["approved", "pending"],
        default=["approved", "pending"], key="f_status"
    )

    # Filtered view
    view_df = df[
        (df["Start_D"] <= end_date) &
        (df["End_D"] >= start_date) &
        (df["Status_Norm"].isin(status_filter))
    ].copy()

    if view_mode == "Calendar":
        # Rich calendar if available; otherwise fallback table with quota greying
        try:
            from streamlit_calendar import calendar

            def to_iso(d: dt.date):
                return dt.datetime.combine(d, dt.time()).isoformat() if pd.notna(d) else None

            events = []
            for _, r in view_df.iterrows():
                title = f"{r.get('Staff_Name_Any', 'Unknown')} — {r.get('Request Type', '')}"
                start_iso = to_iso(r["Start_D"])
                end_iso = to_iso(r["End_D"] + dt.timedelta(days=1))  # inclusive end
                color = "#22c55e" if r["Status_Norm"] == "approved" else "#f59e0b"
                events.append({"title": title, "start": start_iso, "end": end_iso, "allDay": True, "color": color})

            options = {
                "initialView": "dayGridMonth",
                "headerToolbar": {
                    "left": "prev,next today",
                    "center": "title",
                    "right": "dayGridMonth,timeGridWeek,listWeek"  # FullCalendar's own List view toggle
                },
                "firstDay": 1,
                "height": "auto",
            }

            st.caption("Green = approved, Amber = pending. Use toolbar to switch Month / Week / List.")
            calendar(events=events, options=options)

        except Exception:
            rows = []
            for d in daterange(start_date, end_date):
                day_df = view_df[(view_df["Start_D"] <= d) & (view_df["End_D"] >= d)]
                names = [f"{x.get('Staff_Name_Any','?')} ({x['Status_Norm']})" for _, x in day_df.iterrows()]
                approved_cnt = (day_df["Status_Norm"] == "approved").sum()
                over = "Over quota" if approved_cnt >= max_concurrent else ""
                rows.append({"Date": d.strftime("%a %d %b"), "Who’s Off": ", ".join(names), "Note": over})
            table = pd.DataFrame(rows)

            def style_row(row):
                return (["background-color:#e5e7eb"] * len(row)) if "Over quota️" in row["Note"] else ([""] * len(row))
            st.info("Tip: `pip install streamlit-calendar` for a richer calendar.")
            st.dataframe(table.style.apply(style_row, axis=1), use_container_width=True, hide_index=True)
            st.caption(f"Grey rows indicate daily quota reached ({max_concurrent}).")

    else:
        list_cols = [c for c in ["Staff_Name_Any", "Request Type", "Number Of Hours Earn",
                                 "Number Of Hours To Clear", "Start_D", "End_D", "Off Approved/Rejected"] if c in view_df.columns]
        pretty = view_df[list_cols].rename(columns={
            "Staff_Name_Any": "Employee",
            "Number Of Hours Earn": "Earned (h)",
            "Number Of Hours To Clear": "Used (h)",
            "Start_D": "From",
            "End_D": "To",
            "Off Approved/Rejected": "Status",
        })
        st.dataframe(pretty, use_container_width=True, hide_index=True)

        with st.expander("Daily headcount in this period"):
            daily = []
            for d in daterange(start_date, end_date):
                approved_n = ((view_df["Start_D"] <= d) & (view_df["End_D"] >= d) & (view_df["Status_Norm"]=="approved")).sum()
                pending_n = ((view_df["Start_D"] <= d) & (view_df["End_D"] >= d) & (view_df["Status_Norm"]=="pending")).sum()
                daily.append({"Date": d.strftime("%a %d %b"), "Approved": approved_n, "Pending": pending_n})
            st.dataframe(pd.DataFrame(daily), use_container_width=True, hide_index=True)

with tab_approve:
    st.subheader("Pending Approvals")
    df = st.session_state["df"]  # source of truth
    pending = df[df["Status_Norm"] == "pending"]

    if pending.empty:
        st.success("No pending requests.")
    else:
        for idx, row in pending.iterrows():  # idx is true index in session df
            with st.container(border=True):
                c1, c2, c3 = st.columns([3, 1, 1])
                c1.markdown(
                    f"**{row.get('Staff_Name_Any','?')}** — {row.get('Request Type','')}  \n"
                    f"{row['Start_D']} → {row['End_D']}  \n"
                    f"Earned: {row['Number Of Hours Earn']:.1f}h | Used: {row['Number Of Hours To Clear']:.1f}h"
                )
                _ = c1.text_input("Remark (optional)", key=f"rmk_{idx}", label_visibility="collapsed")

                # near-expiry flag
                exp_days = None
                if pd.notna(row["Expiry Date"]):
                    exp_days = int((row["Expiry Date"] - pd.Timestamp.today()).days)
                    if exp_days <= 7:
                        c2.error(f"Near expiry ({exp_days}d)")

                if c2.button("Approve", key=f"approve_{idx}"):
                    if exp_days is not None and exp_days <= 7 and pd.notna(row["Expiry Date"]):
                        st.session_state["df"].loc[idx, "Expiry Date"] = row["Expiry Date"] + pd.Timedelta(days=7)
                    st.session_state["df"].loc[idx, "Off Approved/Rejected"] = "approved"
                    st.session_state["df"].loc[idx, "Status_Norm"] = "approved"
                    st.toast(f"Approved {row.get('Staff_Name_Any','?')}", icon="✅")
                    st.rerun()

                if c3.button("Reject", key=f"reject_{idx}"):
                    st.session_state["df"].loc[idx, "Off Approved/Rejected"] = "rejected"
                    st.session_state["df"].loc[idx, "Status_Norm"] = "rejected"
                    st.toast(f"Rejected {row.get('Staff_Name_Any','?')}")
                    st.rerun()

with tab_bal:
    st.subheader("Team Balances")

    # Supervisor's own balance
    me = st.session_state.get("supervisor_name", "")
    my_df = df[(df.get("Staff_Name_Any", pd.Series([], dtype=str)) == me) & (df["Status_Norm"] == "approved")]
    if not my_df.empty:
        my_earned = my_df["Number Of Hours Earn"].sum()
        my_used = my_df["Number Of Hours To Clear"].sum()
        my_left = my_earned - my_used
        st.markdown(f"### {me}'s Balance")
        c1, c2, c3 = st.columns(3)
        c1.metric("Time Earned (h)", f"{my_earned:.1f}")
        c2.metric("Time Used (h)", f"{my_used:.1f}")
        c3.metric("Remaining (h)", f"{my_left:.1f}")
        st.divider()

    approved = df[df["Status_Norm"] == "approved"].copy()
    if approved.empty:
        st.info("No approved records yet.")
    else:
        balances = (
            approved.groupby(["Employee_Id", "Staff_Name_Any"], as_index=False)[
                ["Number Of Hours Earn", "Number Of Hours To Clear"]
            ]
            .sum()
            .rename(columns={
                "Employee_Id": "Employee ID",
                "Staff_Name_Any": "Employee",
                "Number Of Hours Earn": "Earned (h)",
                "Number Of Hours To Clear": "Used (h)",
            })
        )
        # Sort Employee ID numerically if possible
        def sort_key(x):
            m = re.findall(r"\d+", str(x or ""))
            return int(m[0]) if m else float("inf")
        balances = balances.sort_values("Employee ID", key=lambda s: s.map(sort_key))
        balances["Left (h)"] = balances["Earned (h)"] - balances["Used (h)"]
        st.dataframe(balances, use_container_width=True, hide_index=True)

with tab_hist:
    st.subheader("Approval / Rejection History")
    hist = df[df["Status_Norm"].isin(["approved", "rejected", "auto_rejected"])].copy()
    if hist.empty:
        st.info("No approvals or rejections.")
    else:
        hist_view = hist[[
            c for c in ["Staff_Name_Any", "Request Type", "Number Of Hours Earn",
                        "Number Of Hours To Clear", "Off Approved/Rejected",
                        "Start_D", "End_D", "Expiry Date", "Created"] if c in hist.columns
        ]].rename(columns={"Staff_Name_Any":"Employee", "Start_D":"From", "End_D":"To"})
        st.dataframe(hist_view, use_container_width=True, hide_index=True)
