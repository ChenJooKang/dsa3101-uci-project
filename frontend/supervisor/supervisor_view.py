# uci_supervisor_dashboard.py
import os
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

st.sidebar.header("⚙️ BU Configuration")
min_unit = st.sidebar.selectbox("Minimum claimable unit", ["0.5h", "1h", "2h"], index=1)
max_concurrent = st.sidebar.slider("Max concurrent time-offs / day", 1, 10, 2)
default_expiry_months = st.sidebar.slider("Default expiry (months)", 1, 6, 3)
AUTO_REJECT_AFTER_DAYS = 7

CSV_PATH = "OTS Smaple Data.csv"
RUNTIME_PATH = "runtime_state.csv"

def dparse(s, dayfirst=True):
    return pd.to_datetime(s, errors="coerce", dayfirst=dayfirst)

def make_id(email: str, name: str) -> str:
    base = str(email or name).lower()
    if "@" in base:
        base = base.split("@", 1)[0]
    return re.sub(r"[^a-z0-9]", "", base)

def normalise_headers(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [re.sub(r"\s+", " ", c.strip()).title() for c in df.columns]
    return df

def pretty_status(s: str) -> str:
    mapping = {
        "approved": "Approved",
        "rejected": "Rejected",
        "auto_rejected": "Auto Rejected",
        "pending": "Pending",
    }
    return mapping.get(str(s).lower().strip(), s)

def nice_date(d):
    return d.strftime("%Y-%m-%d") if pd.notna(d) else "—"

@st.cache_data
def load_dataset(path: str, default_expiry_months: int) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8")
    df = normalise_headers(df)

    # Hours (robust)
    df["Number Of Hours Earn"] = pd.to_numeric(df.get("Number Of Hours Earn"), errors="coerce").fillna(0.0)
    df["Number Of Hours To Clear"] = pd.to_numeric(df.get("Number Of Hours To Clear"), errors="coerce").fillna(0.0)

    # Parse core dates
    df["Start Of Off"] = dparse(df.get("Start Of Off"))
    df["End Of Off"] = dparse(df.get("End Of Off"))
    df["Date When Off Is Earn"] = dparse(df.get("Date When Off Is Earn"))
    df["Created"] = dparse(df.get("Created"))
    df["Expiry Date"] = dparse(df.get("Expiry Date"))

    # Claim window (no fallback)
    df["Start_D"] = df["Start Of Off"].dt.date
    df["End_D"] = df["End Of Off"].dt.date

    # Status (internal lowercase)
    status = df.get("Off Approved/Rejected", "approved").astype(str).str.lower().str.strip()
    df["Off Approved/Rejected"] = status.replace({"approve": "approved", "reject": "rejected"})
    df["Status_Norm"] = df["Off Approved/Rejected"]

    # IDs
    email_col = "Responder_Email_Any" if "Responder_Email_Any" in df.columns else None
    name_col = "Staff_Name_Any" if "Staff_Name_Any" in df.columns else None
    df["Employee_Id"] = df.apply(lambda x: make_id(x.get(email_col, ""), x.get(name_col, "")), axis=1)

    # Default expiry fallback (only if missing)
    earn_col, created_col = "Date When Off Is Earn", "Created"
    if "Expiry Date" not in df.columns:
        df["Expiry Date"] = pd.NaT
    m1 = df["Expiry Date"].isna() & df[earn_col].notna()
    df.loc[m1, "Expiry Date"] = df.loc[m1, earn_col] + pd.DateOffset(months=default_expiry_months)
    m2 = df["Expiry Date"].isna() & df[created_col].notna()
    df.loc[m2, "Expiry Date"] = df.loc[m2, created_col] + pd.DateOffset(months=default_expiry_months)

    # Ensure audit fields
    for col in ["Supervisor Remark", "Actioned By", "Actioned At"]:
        if col not in df.columns:
            df[col] = pd.NA
    return df

def load_runtime_or_source(default_expiry_months: int) -> pd.DataFrame:
    if os.path.exists(RUNTIME_PATH):
        df = pd.read_csv(RUNTIME_PATH)
        df = normalise_headers(df)
        # Reparse dates
        for col in ["Start Of Off", "End Of Off", "Date When Off Is Earn", "Created", "Expiry Date", "Actioned At"]:
            if col in df.columns:
                df[col] = dparse(df[col])
        # Claim window (no fallback)
        df["Start_D"] = pd.to_datetime(df.get("Start Of Off"), errors="coerce").dt.date
        df["End_D"] = pd.to_datetime(df.get("End Of Off"), errors="coerce").dt.date
        # status_norm guard
        if "Status_Norm" not in df.columns:
            df["Status_Norm"] = df.get("Off Approved/Rejected", "approved").astype(str).str.lower()
        for col in ["Supervisor Remark", "Actioned By", "Actioned At"]:
            if col not in df.columns:
                df[col] = pd.NA
        return df
    return load_dataset(CSV_PATH, default_expiry_months)

if "df" not in st.session_state:
    st.session_state["df"] = load_runtime_or_source(default_expiry_months)
df = st.session_state["df"]

today = pd.Timestamp.today().normalize()

if "Created" not in df.columns:
    df["Created"] = pd.NaT
df["Created"] = pd.to_datetime(df["Created"], errors="coerce")

if "Title" in df.columns and df["Created"].isna().any():
    parsed_title = pd.to_datetime(df["Title"], errors="coerce", dayfirst=True)
    df.loc[df["Created"].isna() & parsed_title.notna(), "Created"] = parsed_title

pend_mask = df["Status_Norm"].eq("pending") & df["Created"].notna()
age_days = (today - df.loc[pend_mask, "Created"]).dt.days
old_pending = pend_mask & (age_days > AUTO_REJECT_AFTER_DAYS)

if old_pending.any():
    df.loc[old_pending, ["Status_Norm", "Off Approved/Rejected"]] = ["auto_rejected", "auto_rejected"]
    if "Supervisor Remark" not in df.columns:
        df["Supervisor Remark"] = pd.NA
    df.loc[old_pending, "Supervisor Remark"] = (
        df.loc[old_pending, "Supervisor Remark"].astype(str).replace("nan", "").str.strip()
    )
    df.loc[old_pending, "Supervisor Remark"] = df.loc[old_pending, "Supervisor Remark"].apply(
        lambda x: (x + " | " if x else "") + "Auto-rejected (pending > 7 days)"
    )
    df.loc[old_pending, "Actioned By"] = "System"
    df.loc[old_pending, "Actioned At"] = pd.Timestamp.now()
    st.session_state["df"] = df
    df.to_csv(RUNTIME_PATH, index=False)
    st.toast(f"Auto-rejected {old_pending.sum()} overdue requests (> 7 days).")

if st.sidebar.button("Apply default expiry to missing"):
    m1 = df["Expiry Date"].isna() & df["Date When Off Is Earn"].notna()
    df.loc[m1, "Expiry Date"] = df.loc[m1, "Date When Off Is Earn"] + pd.DateOffset(months=default_expiry_months)
    m2 = df["Expiry Date"].isna() & df["Created"].notna()
    df.loc[m2, "Expiry Date"] = df.loc[m2, "Created"] + pd.DateOffset(months=default_expiry_months)
    st.session_state["df"] = df
    df.to_csv(RUNTIME_PATH, index=False)
    st.toast("Default expiry applied and saved.", icon="🗓️")
    st.rerun()

tab_dash, tab_cal, tab_approve, tab_bal, tab_hist = st.tabs(
    ["📊 Dashboard", "🗓️ Calendar / List", "⏳ Pending Approvals", "💼 Team Balances", "🧾 History"]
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

    st.markdown("#### Recent Activity")
    recent = df.sort_values("Created", ascending=False).head(10)
    show_cols = [c for c in [
        "Staff_Name_Any", "Request Type", "Number Of Hours Earn", "Number Of Hours To Clear",
        "Off Approved/Rejected", "Supervisor Remark", "Actioned By", "Actioned At", "Created"
    ] if c in df.columns]
    if "Off Approved/Rejected" in recent.columns:
        recent = recent.copy()
        recent["Off Approved/Rejected"] = recent["Off Approved/Rejected"].apply(pretty_status)
    st.dataframe(recent[show_cols], use_container_width=True, hide_index=True)

def daterange(start: dt.date, end: dt.date):
    for n in range((end - start).days + 1):
        yield start + dt.timedelta(days=n)

with tab_cal:
    st.subheader("Team Calendar / List")

    colA, colB, colC = st.columns([1.1, 1.1, 1.5])
    with colA:
        view_mode = st.segmented_control("View", ["Calendar", "List"], key="view_mode")
    today = dt.date.today()
    default_start = today.replace(day=1)
    next_month = (default_start.replace(day=28) + dt.timedelta(days=7)).replace(day=1)
    default_end = next_month - dt.timedelta(days=1)
    with colB:
        start_date = st.date_input("Start", default_start)
    with colC:
        end_date = st.date_input("End", default_end)

    status_filter = st.multiselect("Statuses", ["approved", "pending"], default=["approved", "pending"])
    view_df = df[
        (df["Start_D"] <= end_date) & (df["End_D"] >= start_date) & (df["Status_Norm"].isin(status_filter))
    ].copy()

    if view_mode == "Calendar":
        try:
            from streamlit_calendar import calendar

            def to_iso(d):
                return dt.datetime.combine(d, dt.time()).isoformat() if pd.notna(d) else None

            events = []
            for _, r in view_df.iterrows():
                title = f"{r.get('Staff_Name_Any','Unknown')} — {r.get('Request Type','')}"
                start_iso = to_iso(pd.to_datetime(r["Start_D"]))
                end_iso = to_iso(pd.to_datetime(r["End_D"]) + pd.Timedelta(days=1))  # inclusive end
                color = "#22c55e" if r["Status_Norm"] == "approved" else "#f59e0b"
                events.append({"title": title, "start": start_iso, "end": end_iso, "allDay": True, "color": color})

            options = {
                "initialView": "dayGridMonth",
                "headerToolbar": {"left": "prev,next today", "center": "title", "right": "dayGridMonth,timeGridWeek,listWeek"},
                "firstDay": 1,
                "height": "auto",
            }
            st.caption("Green = approved, Amber = pending. Use toolbar to switch Month / Week / List.")
            calendar(events=events, options=options)
        except Exception:
            rows = []
            for d in daterange(start_date, end_date):
                day_df = view_df[(view_df["Start_D"] <= d) & (view_df["End_D"] >= d)]
                names = [f"{x.get('Staff_Name_Any','?')} ({pretty_status(x['Status_Norm'])})" for _, x in day_df.iterrows()]
                approved_cnt = (day_df["Status_Norm"] == "approved").sum()
                over = "Over quota" if approved_cnt >= max_concurrent else ""
                rows.append({"Date": d.strftime("%a %d %b"), "Who’s Off": ", ".join(names), "Note": over})
            st.info("Tip: `pip install streamlit-calendar` for a richer calendar.")
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        cols = ["Staff_Name_Any", "Request Type", "Number Of Hours Earn", "Number Of Hours To Clear",
                "Start_D", "End_D", "Off Approved/Rejected"]
        pretty = view_df[[c for c in cols if c in view_df.columns]].rename(
            columns={"Staff_Name_Any": "Employee", "Number Of Hours Earn": "Earned (h)",
                     "Number Of Hours To Clear": "Used (h)", "Start_D": "From", "End_D": "To",
                     "Off Approved/Rejected": "Status"})
        if "From" in pretty.columns:
            pretty["From"] = pretty["From"].apply(lambda d: nice_date(pd.to_datetime(d, errors="coerce")))
        if "To" in pretty.columns:
            pretty["To"] = pretty["To"].apply(lambda d: nice_date(pd.to_datetime(d, errors="coerce")))
        if "Status" in pretty.columns:
            pretty["Status"] = pretty["Status"].apply(pretty_status)
        st.dataframe(pretty, use_container_width=True, hide_index=True)

        with st.expander("Daily headcount in this period"):
            daily = []
            for d in daterange(start_date, end_date):
                approved_n = ((view_df["Start_D"] <= d) & (view_df["End_D"] >= d) & (view_df["Status_Norm"] == "approved")).sum()
                pending_n = ((view_df["Start_D"] <= d) & (view_df["End_D"] >= d) & (view_df["Status_Norm"] == "pending")).sum()
                daily.append({"Date": d.strftime("%a %d %b"), "Approved": approved_n, "Pending": pending_n})
            st.dataframe(pd.DataFrame(daily), use_container_width=True, hide_index=True)

with tab_approve:
    st.subheader("Pending Approvals")
    pending = df[df["Status_Norm"] == "pending"]

    if pending.empty:
        st.success("No pending requests.")
    else:
        for idx, row in pending.iterrows():
            with st.container(border=True):
                c1, c2, c3 = st.columns([3, 1, 1])

                start_display = nice_date(pd.to_datetime(row.get("Start_D"), errors="coerce"))
                end_display = nice_date(pd.to_datetime(row.get("End_D"), errors="coerce"))

                c1.markdown(
                    f"**{row.get('Staff_Name_Any','?')}** — {row.get('Request Type','')}  \n"
                    f"{start_display} → {end_display}  \n"
                    f"Earned: {row['Number Of Hours Earn']:.1f}h | Used: {row['Number Of Hours To Clear']:.1f}h"
                )
                remark = c1.text_area("Remark (optional)", key=f"rmk_{idx}", label_visibility="collapsed")

                # Clearer expiry messaging
                exp_days = None
                if pd.notna(row["Expiry Date"]):
                    exp_days = int((row["Expiry Date"] - pd.Timestamp.today()).days)
                    if exp_days < 0:
                        c2.error(f"Expired {-exp_days}d ago")
                    elif 0 <= exp_days <= 7:
                        c2.warning(f"Expires in {exp_days}d")

                if c2.button("✅ Approve", key=f"a_{idx}"):
                    df.loc[idx, ["Supervisor Remark", "Actioned By", "Actioned At"]] = [
                        remark, st.session_state["supervisor_name"], pd.Timestamp.now()
                    ]
                    if exp_days is not None and 0 <= exp_days <= 7 and pd.notna(row["Expiry Date"]):
                        df.loc[idx, "Expiry Date"] = row["Expiry Date"] + pd.Timedelta(days=7)
                    df.loc[idx, ["Off Approved/Rejected", "Status_Norm"]] = ["approved", "approved"]
                    df.to_csv(RUNTIME_PATH, index=False)
                    st.toast(f"Approved {row.get('Staff_Name_Any','?')}", icon="✅")
                    st.rerun()

                if c3.button("❌ Reject", key=f"r_{idx}"):
                    df.loc[idx, ["Supervisor Remark", "Actioned By", "Actioned At"]] = [
                        remark, st.session_state["supervisor_name"], pd.Timestamp.now()
                    ]
                    df.loc[idx, ["Off Approved/Rejected", "Status_Norm"]] = ["rejected", "rejected"]
                    df.to_csv(RUNTIME_PATH, index=False)
                    st.toast(f"Rejected {row.get('Staff_Name_Any','?')}", icon="⚠️")
                    st.rerun()

# ==============================================================
# Team Balances
# ==============================================================
with tab_bal:
    st.subheader("Team Balances")

    me = st.session_state.get("supervisor_name", "")
    my_df = df[(df.get("Staff_Name_Any", pd.Series([], dtype=str)) == me) & (df["Status_Norm"] == "approved")]
    if not my_df.empty:
        my_earned = my_df["Number Of Hours Earn"].sum()
        my_used = my_df["Number Of Hours To Clear"].sum()
        my_left = my_earned - my_used
        st.markdown(f"### 👤{me}'s Balance")
        c1, c2, c3 = st.columns(3)
        c1.metric("Earned (h)", f"{my_earned:.1f}")
        c2.metric("Used (h)", f"{my_used:.1f}")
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
        if "Actioned At" in hist.columns:
            hist["Actioned At"] = pd.to_datetime(hist["Actioned At"], errors="coerce")
        if hist["Actioned At"].notna().any():
            hist = hist.sort_values("Actioned At", ascending=False)
        else:
            hist = hist.sort_values("Created", ascending=False)

        cols = [
            "Staff_Name_Any", "Request Type", "Number Of Hours Earn",
            "Number Of Hours To Clear", "Off Approved/Rejected",
            "Supervisor Remark", "Actioned By", "Actioned At",
            "Start_D", "End_D", "Expiry Date", "Created"
        ]
        hist_view = hist[[c for c in cols if c in hist.columns]].rename(
            columns={
                "Staff_Name_Any": "Employee",
                "Start_D": "From",
                "End_D": "To",
                "Off Approved/Rejected": "Status",
            }
        )
        if "From" in hist_view.columns:
            hist_view["From"] = pd.to_datetime(hist_view["From"], errors="coerce").apply(nice_date)
        if "To" in hist_view.columns:
            hist_view["To"] = pd.to_datetime(hist_view["To"], errors="coerce").apply(nice_date)
        if "Status" in hist_view.columns:
            hist_view["Status"] = hist_view["Status"].apply(pretty_status)
        st.dataframe(hist_view, use_container_width=True, hide_index=True)
        st.caption("Sorted by latest approval/rejection date (most recent first).")
