# management_dashboard.py
# UCI TIME-OFF MANAGEMENT DASHBOARD (STREAMLIT + Flask API)

import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
from datetime import datetime, timedelta

import requests

BASE_URL = "http://localhost:8000"


########################################
# Session state + auth helper functions
########################################

def init_session():
    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
    if "user_role" not in st.session_state:
        st.session_state.user_role = None
    if "username" not in st.session_state:
        st.session_state.username = None
    if "admin_config" not in st.session_state:
        # frontend defaults; Admin tab can update + push to backend
        st.session_state.admin_config = {
            "expiry_months": 3,
            "notify_days": 14,
            "min_hours": 1,
            "max_staff_day": 3,
        }

init_session()


def attempt_login(username, password):
    """
    POST to Flask /login (HTML handler) and then hit a protected API to confirm.
    NOTE: This does NOT carry Flask session cookies across requests,
    but we'll mimic your previous logic and just treat 200 as OK.
    """
    try:
        # Try to login
        login_res = requests.post(
            f"{BASE_URL}/login",
            data={"username": username, "password": password},
            timeout=5,
        )

        if login_res.status_code != 200 or "Welcome" not in login_res.text:
            return False, "Invalid username or password."

        # Sanity ping to any admin/supervisor-only endpoint to confirm backend is alive
        stats_res = requests.get(f"{BASE_URL}/api/management/statistics", timeout=5)

        if stats_res.status_code == 200:
            return True, None
        else:
            return False, "Login ok but could not access protected API."

    except Exception as e:
        return False, f"Backend connection error: {e}"


def show_login_screen():
    st.title("🔐 UCI Time-Off Manager — Login")
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        ok, err = attempt_login(username, password)
        if ok:
            st.session_state.logged_in = True
            st.session_state.username = username
            st.session_state.user_role = "admin"  # TODO: replace with real role from backend once exposed
            st.success("✅ Login successful!")
            st.rerun()
        else:
            st.error(f"❌ {err}")


def show_logout_sidebar():
    with st.sidebar:
        st.markdown(f"### 👤 Logged in as: **{st.session_state.username or 'Manager'}**")
        if st.button("Logout"):
            st.session_state.logged_in = False
            st.session_state.user_role = None
            st.session_state.username = None
            st.success("You have logged out.")
            st.rerun()


###########################
# API fetch helper methods
###########################

@st.cache_data(ttl=30)
def api_get_management_statistics():
    """
    /api/management/statistics -> {
      "approved_count": 579,
      "pending_count": 20,
      "rejected_count": 12,
      "utilisation_rate": "94.8"
    }
    """
    try:
        r = requests.get(f"{BASE_URL}/api/management/statistics", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    # fallback
    return {
        "approved_count": 0,
        "pending_count": 0,
        "rejected_count": 0,
        "utilisation_rate": 0.0,
    }


@st.cache_data(ttl=30)
def api_get_overview_df():
    """
    /api/management/overview returns list[ dict(...) ] where each row looks like:
    {
      "approval_status": "Approved",
      "claim_status": "Expired Unused",
      "date_earned": "2024-08-07",
      "expiry_date": "2024-11-07",
      "hours_earned": "53.50",
      "hours_used": "0.00",
      "remaining_hours": "53.50",
      "staff_name": "Staff 1",
      "supervisor_name": "Staff 5",
      "leave_description": "time off- migration 53.5hrs"
    }
    We convert to DataFrame + normalize types.
    """
    try:
        r = requests.get(f"{BASE_URL}/api/management/overview", timeout=5)
        r.raise_for_status()
        data = r.json()
        if isinstance(data, dict) and "data" in data:
            data = data["data"]
    except Exception:
        data = []

    df = pd.DataFrame(data)

    # standardize column names
    if df.columns.dtype == object and all(isinstance(c, str) for c in df.columns):
        df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")
    else:
        df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]


    # guarantee some cols exist
    must_have_cols = [
        "staff_name",
        "supervisor_name",
        "approval_status",
        "claim_status",
        "leave_description",
        "hours_earned",
        "hours_used",
        "remaining_hours",
        "date_earned",
        "expiry_date",
        "start_date",
        "end_date",
        "created_date",
        "hours_to_clear_num",
    ]
    for c in must_have_cols:
        if c not in df.columns:
            df[c] = np.nan

    # parse numerics
    for col in ["hours_earned", "hours_used", "remaining_hours", "hours_to_clear_num"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # parse dates
    for col in ["date_earned", "expiry_date", "start_date", "end_date", "created_date"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    # approval_status fallback
    df["approval_status"] = df["approval_status"].fillna("Unknown")

    return df


@st.cache_data(ttl=30)
def api_get_staff_summary(view="active"):
    """
    /api/management/staff_summary?view=active
    /api/management/staff_summary?view=historical

    Expected rows per record (guess):
    {
      "staff_name": "...",
      "date_earned": "2024-09-01",
      "hours_earned": 8,
      "hours_used": 4,
      "hours_remaining": 4,
      "expiry_date": "2024-12-01",
      "days_to_expiry": 45
    }
    """
    try:
        r = requests.get(
            f"{BASE_URL}/api/management/staff_summary",
            params={"view": view},
            timeout=5,
        )
        r.raise_for_status()
        data = r.json()
    except Exception:
        data = []

    df = pd.DataFrame(data)

    # normalize col names
    # --- normalize column names safely ---
    if hasattr(df.columns, "dtype") and df.columns.dtype == object and all(isinstance(c, str) for c in df.columns):
        df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")
    else:
        df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]


    for c in [
        "staff_name",
        "date_earned",
        "hours_earned",
        "hours_used",
        "hours_remaining",
        "expiry_date",
        "days_to_expiry",
    ]:
        if c not in df.columns:
            df[c] = np.nan

    df["hours_earned"] = pd.to_numeric(df["hours_earned"], errors="coerce").fillna(0)
    df["hours_used"] = pd.to_numeric(df["hours_used"], errors="coerce").fillna(0)
    df["hours_remaining"] = pd.to_numeric(df["hours_remaining"], errors="coerce").fillna(0)

    df["date_earned"] = pd.to_datetime(df["date_earned"], errors="coerce")
    df["expiry_date"] = pd.to_datetime(df["expiry_date"], errors="coerce")

    # derive fallback days_to_expiry if not provided
    today = pd.Timestamp.today().normalize()
    if "days_to_expiry" in df.columns:
        df["days_to_expiry"] = pd.to_numeric(df["days_to_expiry"], errors="coerce")
    else:
        df["days_to_expiry"] = (df["expiry_date"] - today).dt.days

    return df


@st.cache_data(ttl=30)
def api_get_timeoff_trends():
    """
    /api/management/timeoff_trends
    Example row you shared:
    {
      "day_of_week": "Monday",
      "total_hours_taken": 1680.0,
      "unique_staff": 20,
      "week_of_month": 1
    }
    """
    try:
        r = requests.get(f"{BASE_URL}/api/management/timeoff_trends", timeout=5)
        r.raise_for_status()
        data = r.json()
    except Exception:
        data = []

    df = pd.DataFrame(data)
    if df.empty:
        return df


    # --- normalize columns safely ---
    if hasattr(df, "columns") and len(df.columns) > 0:
        try:
            if df.columns.dtype == object and all(isinstance(c, str) for c in df.columns):
                df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")
            else:
                df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]
        except Exception:
            # fallback if df.columns itself is weird
            df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]


    # enforce numeric
    for col in ["total_hours_taken", "unique_staff", "week_of_month"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # make sure day_of_week ordering is stable
    weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if "day_of_week" in df.columns:
        df["day_of_week"] = pd.Categorical(df["day_of_week"], categories=weekday_order, ordered=True)

    return df


@st.cache_data(ttl=30)
def api_get_timeoff_density():
    """
    /api/management/timeoff_density
    Example:
    {
        "month_name": "August",
        "month_number": 8,
        "total_hours_taken": 290.0,
        "unique_staff": 10,
        "year": 2024
    }
    """
    try:
        r = requests.get(f"{BASE_URL}/api/management/timeoff_density", timeout=5)
        r.raise_for_status()
        data = r.json()
    except Exception:
        data = []

    df = pd.DataFrame(data)
    # --- normalize column names safely ---
    if hasattr(df.columns, "dtype") and df.columns.dtype == object and all(isinstance(c, str) for c in df.columns):
        df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")
    else:
        df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]


    # Make a timestamp column for plotting x-axis as time
    # We'll assume "year" and "month_number" exist
    if not df.empty:
        if "year" in df.columns and "month_number" in df.columns:
            df["month_ts"] = pd.to_datetime(
                df["year"].astype(int).astype(str)
                + "-"
                + df["month_number"].astype(int).astype(str)
                + "-01",
                errors="coerce",
            )

    # numeric conversions
    for col in ["total_hours_taken", "unique_staff"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    return df


@st.cache_data(ttl=30)
def api_get_expiry_timeline(window_days=14):
    """
    /api/management/expiry_timeline?window=30
    Expect something like per-month summary:
    [
      {
        "expiry_month": "2024-11-01",
        "total_hours_expiring": 120.0,
        "at_risk_hours": 45.0
      }, ...
    ]
    """
    try:
        r = requests.get(
            f"{BASE_URL}/api/management/expiry_timeline",
            params={"window": window_days},
            timeout=5,
        )
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print("⚠️ API error:", e)
        data = []

    # --- debug print to inspect backend format ---
    print("DEBUG expiry_timeline raw:", type(data), data[:2] if isinstance(data, list) else data)

    df = pd.DataFrame(data or [])

    # ✅ SAFELY NORMALIZE COLUMN NAMES
    if hasattr(df, "columns") and len(df.columns) > 0:
        try:
            if df.columns.dtype == object and all(isinstance(c, str) for c in df.columns):
                df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")
            else:
                df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]
        except Exception:
            df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]

    # ✅ ensure required columns exist
    for c in ["expiry_month", "total_hours_expiring", "at_risk_hours"]:
        if c not in df.columns:
            df[c] = np.nan

    df["expiry_month"] = pd.to_datetime(df["expiry_month"], errors="coerce")
    df["total_hours_expiring"] = pd.to_numeric(df["total_hours_expiring"], errors="coerce").fillna(0)
    df["at_risk_hours"] = pd.to_numeric(df["at_risk_hours"], errors="coerce").fillna(0)

    return df



@st.cache_data(ttl=30)
def api_get_stats_block():
    """
    /api/management/stats
    {
      "approval_rate": 95.4,
      "avg_utilisation": 79.2,
      "pending_requests": 18,
      "total_hours_taken": 3995.0
    }
    """
    try:
        r = requests.get(f"{BASE_URL}/api/management/stats", timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception:
        return {
            "approval_rate": 0.0,
            "avg_utilisation": 0.0,
            "pending_requests": 0,
            "total_hours_taken": 0.0,
        }


def api_get_mappings():
    """
    /api/management/mappings
    returns { "Supervisor A": ["Staff 1","Staff 2"], "Supervisor B":[...] }
    We'll just use the keys for BU dropdown fallback.
    """
    try:
        r = requests.get(f"{BASE_URL}/api/management/mappings", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


def api_get_config():
    """
    /api/management/config  (GET):
    [
      {
        "config_key": "company_wide_settings",
        "config_value": "{'expiry_months':3, 'notify_days':14...}",
        "updated_at": "2025-10-24 12:00:00"
      },
      ...
    ]
    We'll try to parse the 'company_wide_settings' row.
    """
    try:
        r = requests.get(f"{BASE_URL}/api/management/config", timeout=5)
        if r.status_code != 200:
            return None
        rows = r.json()
        # we expect list of dicts; find company_wide_settings
        for row in rows:
            if row.get("config_key") == "company_wide_settings":
                # config_value might be a stringified dict
                val = row.get("config_value", {})
                if isinstance(val, str):
                    # VERY simple safe-ish eval: try ast.literal_eval
                    import ast
                    try:
                        val = ast.literal_eval(val)
                    except Exception:
                        val = {}
                return val
        return None
    except Exception:
        return None


def api_save_config(payload: dict):
    """
    POST to /api/management/config with {config_key, config_value}
    Returns 200 if ok.
    """
    try:
        r = requests.post(f"{BASE_URL}/api/management/config", json=payload, timeout=5)
        return r.status_code, r.text
    except Exception as e:
        return None, str(e)


#########################################
# Guard: require auth before dashboard
#########################################

if not st.session_state.logged_in:
    show_login_screen()
    st.stop()

#########################################
# PAGE CHROME
#########################################

st.set_page_config(page_title="UCI Time-Off Manager Dashboard", layout="wide")
st.title("👔 UCI Time-Off Management Dashboard")
st.write("Monitor, approve, and analyze time-off usage across all staff teams.")
show_logout_sidebar()


#########################################
# KPI HEADER (top row)
#########################################

stats = api_get_management_statistics()

st.subheader("📌 Key Performance Indicators")

col1, col2, col3, col4 = st.columns(4)
col1.metric("✅ Approved", int(stats.get("approved_count", 0)))
col2.metric("🕒 Pending", int(stats.get("pending_count", 0)))
col3.metric("❌ Rejected", int(stats.get("rejected_count", 0)))

util_val = stats.get("utilisation_rate", 0)
try:
    util_val = float(util_val)
except Exception:
    util_val = 0.0
col4.metric("📈 Avg Utilisation Rate", f"{util_val:.1f}%")


#########################################
# TABS
#########################################

tabs = st.tabs([
    "🧾 Requests Overview",
    "📅 Team Balance",
    "📊 Management Analytics",
    "⚙️ Admin Configuration",
])

##########################################################
# TAB 1: REQUESTS OVERVIEW
##########################################################
with tabs[0]:
    st.subheader("🧾 All Time-Off / Credit Records")

    overview_df = api_get_overview_df().copy()

    # --- FILTER CONTROLS ---
    with st.expander("Filter Options", expanded=True):
        col1, col2 = st.columns(2)

        with col1:
            supervisors = (
                ["All"]
                + sorted(
                    overview_df["supervisor_name"]
                    .dropna()
                    .astype(str)
                    .unique()
                    .tolist()
                )
            )
            supervisor_sel = st.selectbox(
                "Filter by Supervisor",
                supervisors,
                key="filter_supervisor",
            )

            staff_names = (
                ["All"]
                + sorted(
                    overview_df["staff_name"]
                    .dropna()
                    .astype(str)
                    .unique()
                    .tolist()
                )
            )
            staff_sel = st.selectbox(
                "Filter by Staff",
                staff_names,
                key="filter_staff",
            )

        with col2:
            status_options = sorted(
                overview_df["approval_status"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )
            status_default = status_options  # select all by default
            status_filter = st.multiselect(
                "Filter by Status",
                status_options,
                default=status_default,
                key="filter_status",
            )

            # choose a date column for range filtering
            # prefer date_earned, fallback created_date
            if overview_df["date_earned"].notna().any():
                date_col = "date_earned"
            elif overview_df["created_date"].notna().any():
                date_col = "created_date"
            else:
                date_col = None

            if date_col:
                min_date = overview_df[date_col].min()
                max_date = overview_df[date_col].max()
                if pd.isna(min_date):
                    min_date = pd.Timestamp.today() - pd.Timedelta(days=30)
                if pd.isna(max_date):
                    max_date = pd.Timestamp.today()
                date_range = st.date_input(
                    f"Filter by {date_col.replace('_',' ').title()} Range",
                    value=(min_date, max_date),
                    key="filter_date",
                )
            else:
                date_range = None

        keyword = st.text_input(
            "Search by Leave / Remarks / Reason",
            key="filter_keyword",
        )

    # --- APPLY FILTERS ---
    fdf = overview_df.copy()

    if supervisor_sel != "All":
        fdf = fdf[fdf["supervisor_name"] == supervisor_sel]

    if staff_sel != "All":
        fdf = fdf[fdf["staff_name"] == staff_sel]

    if status_filter:
        fdf = fdf[fdf["approval_status"].isin(status_filter)]

    if date_range and date_col:
        start, end = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
        fdf = fdf[(fdf[date_col] >= start) & (fdf[date_col] <= end)]

    if keyword:
        fdf = fdf[
            fdf["leave_description"]
            .astype(str)
            .str.contains(keyword, case=False, na=False)
        ]

    # --- DISPLAY TABLE ---
    display_cols = [
        "staff_name",
        "supervisor_name",
        "approval_status",
        "claim_status",
        "leave_description",
        "hours_earned",
        "hours_used",
        "remaining_hours",
        "hours_to_clear_num",
        "date_earned",
        "start_date",
        "end_date",
        "expiry_date",
    ]
    display_cols = [c for c in display_cols if c in fdf.columns]

    if not fdf.empty:
        st.dataframe(
            fdf[display_cols]
            .sort_values(by="date_earned", ascending=False, na_position="last")
            .reset_index(drop=True),
            use_container_width=True,
        )

        csv_bytes = fdf[display_cols].to_csv(index=False).encode("utf-8")
        st.download_button(
            label="⬇️ Download filtered results as CSV",
            data=csv_bytes,
            file_name="filtered_time_off_requests.csv",
            mime="text/csv",
        )

        st.caption(
            "Filter above to explore requests by staff, supervisor, date range, and approval status. "
            "Type keywords (e.g. *medical*, *urgent*, *offsite*) to search descriptions quickly."
        )
    else:
        st.warning("No requests match the selected filters.")


##########################################################
# TAB 2: TEAM BALANCE
##########################################################
with tabs[1]:
    st.subheader("💰 Staff Balances and Expiry Summary (Detailed per earning batch)")

    st.caption(
        f"🛠 Using Admin Config — Expiry Window: {st.session_state.admin_config['expiry_months']} month(s), "
        f"Notification window: {st.session_state.admin_config['notify_days']} days"
    )

    view_option = st.radio(
        "View Options:",
        ["Active & Non-Expired", "Historical (Expired or Fully Used)"],
        horizontal=True,
        help="Choose whether to view currently active balances or past expired/fully used ones.",
    )

    api_view_param = "active" if view_option == "Active & Non-Expired" else "historical"
    per_lot_df = api_get_staff_summary(api_view_param).copy()

    if not per_lot_df.empty:
        sort_cols = []
        if "expiry_date" in per_lot_df.columns:
            sort_cols.append("expiry_date")
        if "staff_name" in per_lot_df.columns:
            sort_cols.append("staff_name")

        if sort_cols:
            # Active: sort by soonest expiry per staff
            ascending = [True] * len(sort_cols) if api_view_param == "active" else [False] + [True]*(len(sort_cols)-1)
            per_lot_df = per_lot_df.sort_values(sort_cols, ascending=ascending)

        st.dataframe(per_lot_df.reset_index(drop=True), use_container_width=True)
        st.caption(
            f"Displaying {len(per_lot_df)} records under **{view_option}** view."
        )
    else:
        st.info(f"No records found for **{view_option}** view.")


##########################################################
# TAB 3: MANAGEMENT ANALYTICS
##########################################################
with tabs[2]:
    st.subheader("📊 Management Dashboard — Utilisation & Trends")

    #
    # 3A. Staff time off trends (heatmap-like)
    #
    st.markdown("### Staff time off trends")
    trends_df = api_get_timeoff_trends().copy()

    if not trends_df.empty:
        # We assume trends_df columns:
        # day_of_week (categorical Mon..Sun),
        # week_of_month (1..5),
        # total_hours_taken,
        # unique_staff
        heatmap = (
            alt.Chart(trends_df)
            .mark_rect()
            .encode(
                x=alt.X("week_of_month:O", title="Week of Month"),
                y=alt.Y("day_of_week:O", title="Day of Week", sort=list(trends_df["day_of_week"].cat.categories)
                        if hasattr(trends_df["day_of_week"], "cat") else None),
                color=alt.Color(
                    "total_hours_taken:Q",
                    scale=alt.Scale(scheme="oranges"),
                    title="Total Hours Taken",
                ),
                tooltip=[
                    alt.Tooltip("week_of_month:O", title="Week"),
                    alt.Tooltip("day_of_week:O", title="Day"),
                    alt.Tooltip("total_hours_taken:Q", title="Hours Taken", format=".1f"),
                    alt.Tooltip("unique_staff:Q", title="Unique Staff"),
                ],
            )
            .properties(height=300)
        )
        st.altair_chart(heatmap, use_container_width=True)
        st.caption(
            "This heatmap shows which weekdays and which weeks of the month have the most time off taken. "
            "Darker cells = more total leave hours and headcount away."
        )
    else:
        st.info("No trend data available from backend.")

    #
    # 3B. KPI stats row under heatmap
    #
    kpi_stats = api_get_stats_block()
    colA, colB, colC, colD = st.columns(4)
    colA.metric("Avg Utilisation", f"{kpi_stats.get('avg_utilisation',0):.1f}%")
    colB.metric("Total Hours Taken", f"{kpi_stats.get('total_hours_taken',0):,.1f} h")
    colC.metric("Pending Requests", int(kpi_stats.get('pending_requests',0)))
    colD.metric("Approval Rate", f"{kpi_stats.get('approval_rate',0):.1f}%")

    st.caption("🔹 Pending >7 days may be auto-rejected by policy. Expiry of earned hours is enforced per Admin Config.")

    #
    # 3C. Time-Off Density by Month
    #
    st.markdown("### 🗓️ Time-Off Density by Month")
    density_df = api_get_timeoff_density().copy()

    if not density_df.empty:
        # density_df columns:
        # month_name, month_number, year, total_hours_taken, unique_staff, month_ts
        chart_density = (
            alt.Chart(density_df)
            .mark_bar(size=30)
            .encode(
                x=alt.X("month_ts:T", title="Month"),
                y=alt.Y("total_hours_taken:Q", title="Total Hours Taken"),
                tooltip=[
                    alt.Tooltip("month_ts:T", title="Month"),
                    alt.Tooltip("total_hours_taken:Q", title="Total Hours Taken", format=".1f"),
                    alt.Tooltip("unique_staff:Q", title="Unique Staff Off"),
                ],
            )
            .properties(height=400)
        )

        st.altair_chart(chart_density, use_container_width=True)
        st.caption(
            "Total time-off hours taken each calendar month. Helps reveal seasonal peaks."
        )
    else:
        st.info("No monthly density data available from backend.")

    #
    # 3D. Expiry / At-Risk Timeline
    #
    st.markdown("### ⏳ Expiry and At-Risk Hours Timeline")
    warn_window_days = st.session_state.admin_config["notify_days"]
    expiry_df = api_get_expiry_timeline(window_days=warn_window_days).copy()


    expiry_df = expiry_df.astype(str).fillna("")

    # --- Type clean-up to avoid Arrow conversion errors ---
    for col in expiry_df.columns:
        if expiry_df[col].dtype == "object":
            # convert numbers stored as strings -> numeric, otherwise to string
            expiry_df[col] = pd.to_numeric(expiry_df[col], errors="ignore")
    expiry_df = expiry_df.fillna("").astype({c: str for c in expiry_df.columns})


    if not expiry_df.empty:
        # expected cols: expiry_month, total_hours_expiring, at_risk_hours
        bars = (
            alt.Chart(expiry_df)
            .mark_bar(size=25)
            .encode(
                x=alt.X("expiry_month:T", title="Expiry Month"),
                y=alt.Y("total_hours_expiring:Q", title="Total Hours Expiring"),
                tooltip=[
                    alt.Tooltip("expiry_month:T", title="Month"),
                    alt.Tooltip("total_hours_expiring:Q", title="Hours Expiring", format=".1f"),
                    alt.Tooltip("at_risk_hours:Q", title=f"At Risk (≤ {warn_window_days} days)", format=".1f"),
                ],
            )
        )

        line = (
            alt.Chart(expiry_df)
            .mark_line(color="red", point=True, strokeWidth=2)
            .encode(
                x="expiry_month:T",
                y=alt.Y(
                    "at_risk_hours:Q",
                    title=f"At-Risk Hours (≤ {warn_window_days} days)"
                ),
            )
        )

        expiry_chart = (bars + line).properties(height=400)
        st.altair_chart(expiry_chart, use_container_width=True)

        st.caption(
            f"This shows how many earned hours are set to EXPIRE each month. "
            f"The red line shows how many of those are expiring in ≤ {warn_window_days} days from today, "
            "which you should proactively remind staff to clear."
        )
    else:
        st.info("No expiry timeline data available from backend.")


##########################################################
# TAB 4: ADMIN CONFIGURATION
##########################################################
with tabs[3]:
    st.subheader("⚙️ Company Configuration Settings")
    st.write("Customize company-wide and BU-specific time-off policies.")

    # Try to prefill from backend config if available
    backend_conf = api_get_config()
    if backend_conf:
        # Gently merge backend values into session admin_config without losing keys
        for key in ["expiry_months", "notify_days", "min_hours", "max_staff_day"]:
            if key in backend_conf:
                st.session_state.admin_config[key] = backend_conf[key]

    admin_conf = st.session_state.admin_config

    st.markdown("### 🏢 General Time-Off Policies")

    min_hours_input = st.number_input(
        "Minimum Claimable Hours",
        min_value=1.0,
        max_value=12.0,
        value=float(admin_conf["min_hours"]),
        step=1.0,
    )
    max_staff_day_input = st.number_input(
        "Maximum Staff Allowed Off per Day",
        min_value=1,
        max_value=20,
        value=int(admin_conf["max_staff_day"]),
        step=1,
    )
    expiry_months_input = st.number_input(
        "Expiry Period (Months)",
        min_value=1,
        max_value=12,
        value=int(admin_conf["expiry_months"]),
        step=1,
    )
    notify_days_input = st.slider(
        "Notify Before Expiry (Days)",
        min_value=1,
        max_value=30,
        value=int(admin_conf["notify_days"]),
    )

    if st.button("💾 Save Company Configuration"):
        payload = {
            "config_key": "company_wide_settings",
            "config_value": {
                "expiry_months": int(expiry_months_input),
                "notify_days": int(notify_days_input),
                "min_hours": float(min_hours_input),
                "max_staff_day": int(max_staff_day_input),
            },
        }
        status_code, msg = api_save_config(payload)
        if status_code == 200:
            # Update session
            st.session_state.admin_config = {
                "expiry_months": int(expiry_months_input),
                "notify_days": int(notify_days_input),
                "min_hours": float(min_hours_input),
                "max_staff_day": int(max_staff_day_input),
            }
            st.success("✅ Company configuration saved to backend successfully!")
            st.rerun()
        else:
            st.error(f"⚠️ Failed to save config: {msg}")

    st.markdown("---")

    st.markdown("### 🧩 Business Unit (BU)–Specific Rules & Configurations")
    st.caption("Each Business Unit can define its own time-off rules below.")

    # We'll just reuse /api/management/mappings to get some group keys.
    mappings = api_get_mappings()
    if mappings:
        bu_list = list(mappings.keys())
    else:
        # fallback
        bu_list = ["Headquarters", "Operations", "Finance", "Engineering", "Marketing"]

    selected_bu = st.selectbox("Select Business Unit", bu_list)
    st.markdown(f"#### Settings for: **{selected_bu}**")

    unit_options = ["5 minutes", "10 minutes", "15 minutes", "30 minutes", "1 hour"]
    bu_min_unit = st.selectbox("Minimum Claimable Unit", unit_options, index=2)

    col1, col2 = st.columns(2)
    with col1:
        bu_max_timeoffs = st.number_input(
            "Maximum Concurrent Time-Offs per Day",
            min_value=1,
            max_value=10,
            value=2,
            step=1,
            help="Maximum number of time-off requests allowed in a single day for this BU.",
        )
    with col2:
        bu_max_hours_day = st.number_input(
            "Maximum Total Time-Off Hours per Day",
            min_value=1,
            max_value=24,
            value=8,
            step=1,
            help="Total hours of time-off allowed per day in this BU.",
        )

    st.markdown("#### Allowed Days & Working Hours")
    bu_start_time = st.time_input(
        "Allowed Start Time", datetime.strptime("08:00", "%H:%M").time()
    )
    bu_end_time = st.time_input(
        "Allowed End Time", datetime.strptime("18:00", "%H:%M").time()
    )
    bu_weekdays = st.multiselect(
        "Allowed Days",
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        default=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
    )

    if st.button("💾 Save BU Settings"):
        payload = {
            "config_key": f"BU_{selected_bu}",
            "config_value": {
                "min_unit": bu_min_unit,
                "max_concurrent_timeoffs": int(bu_max_timeoffs),
                "max_hours_day": int(bu_max_hours_day),
                "start_time": bu_start_time.strftime("%H:%M"),
                "end_time": bu_end_time.strftime("%H:%M"),
                "allowed_days": bu_weekdays,
            },
        }
        status_code, msg = api_save_config(payload)
        if status_code == 200:
            st.success(f"✅ Configuration for {selected_bu} saved to backend!")
        else:
            st.error(f"⚠️ Failed to save BU config: {msg}")

    st.markdown("---")

    st.markdown("### 🧾 Summary of BU-Specific Settings")
    bu_summary = {
        "Business Unit": selected_bu,
        "Min Claimable Unit": bu_min_unit,
        "Max Concurrent Time-Offs": bu_max_timeoffs,
        "Max Hours/Day": bu_max_hours_day,
        "Allowed Start Time": bu_start_time.strftime("%H:%M"),
        "Allowed End Time": bu_end_time.strftime("%H:%M"),
        "Allowed Days": ", ".join(bu_weekdays),
    }

    st.table(pd.DataFrame(bu_summary.items(), columns=["Setting", "Value"]))

    if st.session_state.user_role != "admin":
        st.warning("🚫 You do not have permission to view this section.")

#########################################################
# 🔧 BACKEND FETCH HELPERS (SAFE NORMALIZATION VERSION)
#########################################################

import pandas as pd
import numpy as np
import requests


def _safe_df(data):
    """
    Universal helper to safely convert JSON → DataFrame and normalize columns.
    Works even if the backend returns nested, mixed, or numeric column names.
    """
    df = pd.DataFrame(data or [])

    if not hasattr(df, "columns") or len(df.columns) == 0:
        return df

    try:
        # Normal case — all column names are strings
        if df.columns.dtype == object and all(isinstance(c, str) for c in df.columns):
            df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")
        else:
            df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]
    except Exception:
        # Absolute fallback
        df.columns = [str(c).lower().strip().replace(" ", "_") for c in df.columns]

    return df


@st.cache_data(ttl=30)
def api_get_overview_df():
    try:
        r = requests.get(f"{BASE_URL}/api/management/overview", timeout=5)
        r.raise_for_status()
        data = r.json()
        if isinstance(data, dict) and "data" in data:
            data = data["data"]
    except Exception:
        data = []

    df = _safe_df(data)

    must_have = [
        "staff_name", "supervisor_name", "approval_status", "claim_status",
        "leave_description", "hours_earned", "hours_used", "remaining_hours",
        "date_earned", "expiry_date", "start_date", "end_date",
        "created_date", "hours_to_clear_num",
    ]
    for c in must_have:
        if c not in df.columns:
            df[c] = np.nan

    for col in ["hours_earned", "hours_used", "remaining_hours", "hours_to_clear_num"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    for col in ["date_earned", "expiry_date", "start_date", "end_date", "created_date"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")
    df["approval_status"] = df["approval_status"].fillna("Unknown")

    return df


@st.cache_data(ttl=30)
def api_get_staff_summary(view="active"):
    try:
        r = requests.get(
            f"{BASE_URL}/api/management/staff_summary",
            params={"view": view},
            timeout=5,
        )
        r.raise_for_status()
        data = r.json()
    except Exception:
        data = []

    df = _safe_df(data)

    must_have = [
        "staff_name", "date_earned", "hours_earned", "hours_used",
        "hours_remaining", "expiry_date", "days_to_expiry",
    ]
    for c in must_have:
        if c not in df.columns:
            df[c] = np.nan

    for col in ["hours_earned", "hours_used", "hours_remaining"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    for col in ["date_earned", "expiry_date"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    today = pd.Timestamp.today().normalize()
    if "days_to_expiry" not in df.columns or df["days_to_expiry"].isna().all():
        df["days_to_expiry"] = (df["expiry_date"] - today).dt.days

    return df


@st.cache_data(ttl=30)
def api_get_timeoff_trends():
    try:
        r = requests.get(f"{BASE_URL}/api/management/timeoff_trends", timeout=5)
        r.raise_for_status()
        data = r.json()
    except Exception:
        data = []

    df = _safe_df(data)
    if df.empty:
        return df

    for col in ["total_hours_taken", "unique_staff", "week_of_month"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if "day_of_week" in df.columns:
        df["day_of_week"] = pd.Categorical(df["day_of_week"], categories=weekday_order, ordered=True)

    return df


@st.cache_data(ttl=30)
def api_get_timeoff_density():
    try:
        r = requests.get(f"{BASE_URL}/api/management/timeoff_density", timeout=5)
        r.raise_for_status()
        data = r.json()
    except Exception:
        data = []

    df = _safe_df(data)

    if not df.empty and {"year", "month_number"} <= set(df.columns):
        df["month_ts"] = pd.to_datetime(
            df["year"].astype(int).astype(str)
            + "-"
            + df["month_number"].astype(int).astype(str)
            + "-01",
            errors="coerce",
        )

    for col in ["total_hours_taken", "unique_staff"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    return df



