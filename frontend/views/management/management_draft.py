# UCI TIME-OFF MANAGEMENT DASHBOARD (STREAMLIT)


import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
from datetime import datetime

import requests
import streamlit as st

BASE_URL = "http://localhost:8000"  # Flask backend base URL

def show_admin_dashboard():
    st.subheader("⚙️ Company Configuration Settings")
    st.write("Customize company-wide and BU-specific time-off policies.")
    # (add the rest of your admin config tab code here)


# --- Streamlit session state ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.user_role = None
    st.session_state.username = None

# --- Login form ---
if not st.session_state.logged_in:
    st.title("🔐 UCI Time-Off Manager — Login")

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        try:
            res = requests.post(f"{BASE_URL}/login", data={"username": username, "password": password})
            if res.status_code == 200 and "Welcome" in res.text:
                # ✅ Successfully authenticated (Flask returns HTML)
                # Now call an API endpoint that requires authentication to get the role
                user_info = requests.get(f"{BASE_URL}/api/management/statistics")  # protected route
                if user_info.status_code == 200:
                    st.session_state.logged_in = True
                    st.session_state.user_role = "admin"  # adjust if Flask returns a role endpoint later
                    st.session_state.username = username
                    st.success("✅ Login successful! Redirecting...")
                    st.rerun()
                else:
                    st.warning("Logged in but cannot access protected route.")
            else:
                st.error("❌ Invalid username or password.")
        except Exception as e:
            st.error(f"Error connecting to backend: {e}")

    st.stop()  # Stop rendering until login


#PAGE CONFIG
st.set_page_config(page_title="UCI Time-Off Manager Dashboard", layout="wide")
st.title("👔 UCI Time-Off Management Dashboard")
st.write("Monitor, approve, and analyze time-off usage across all staff teams.")

# ---- SESSION STATE ----
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False


# ---- LOGIN PAGE ----
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

def login_page():
    st.title("🔐 Manager Login")
    st.write("Please log in to access the Time-Off Management Dashboard.")

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        if username == "manager" and password == "uci123":
            st.session_state.logged_in = True
            st.success("Login successful! Redirecting to dashboard...")
            st.rerun()  # ✅ modern replacement for experimental_rerun
        else:
            st.error("Invalid username or password. Please try again.")

if not st.session_state.logged_in:
    login_page()
    st.stop()

def logout_button():
    with st.sidebar:
        st.markdown("### 👤 Logged in as: **Manager**")
        if st.button("Logout"):
            st.session_state.logged_in = False
            st.success("You have logged out.")
            st.rerun()

# ---- LOGIN CHECK ----
if not st.session_state.logged_in:
    login_page()
    st.stop()  # stops further code execution until logged in

# ---- SHOW LOGOUT BUTTON (AFTER LOGIN) ----
logout_button()

# LOAD DATA
@st.cache_data
def load_data():
    """
    Load dashboard data — try backend API first, fall back to local CSV.
    """
    try:
        res = requests.get(f"{BASE_URL}/api/management/fullview")
        res.raise_for_status()
        data = res.json()

        # Some backend endpoints return { "data": [...] }
        if isinstance(data, dict) and "data" in data:
            df = pd.DataFrame(data["data"])
        else:
            df = pd.DataFrame(data)

        # Standardize columns like before
        df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")

        # Ensure date and numeric conversions (like your previous preprocessing)
        date_cols = ["date_earned", "start_date", "end_date", "expiry_date", "created_date"]
        for col in date_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")

        numeric_cols = ["hours_earned", "hours_to_clear_num"]
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        st.success("✅ Loaded data from backend API")
        return df

    except Exception as e:
        st.warning(f"⚠️ Could not reach backend. Using local CSV instead.\nError: {e}")
        try:
            df = pd.read_csv("cleaned_time_off_data.csv")
            df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")
            return df
        except Exception as e2:
            st.error(f"❌ Failed to load fallback CSV. {e2}")
            return pd.DataFrame()
# ---- LOAD DATAFRAME ----
df = load_data()
# ✅ Apply dynamic expiry using Admin Config
admin_config = st.session_state.get("admin_config", {
    "expiry_months": 3,
    "notify_days": 14,
    "min_hours": 1,
    "max_staff_day": 3
})

expiry_months = admin_config["expiry_months"]
notify_days = admin_config["notify_days"]

# Recompute expiry_date based on latest Admin Config
is_accrual = df["request_type"].str.contains("record time off", na=False)
df.loc[is_accrual, "expiry_date"] = df.loc[is_accrual, "date_earned"] + pd.DateOffset(months=int(expiry_months))


# KPI SUMMARY

st.subheader("📌 Key Performance Indicators")

total_approved = len(df[df["approval_status"] == "Approved"])
total_pending = len(df[df["approval_status"] == "Pending"])
total_rejected = len(df[df["approval_status"] == "Rejected"])
avg_utilisation = (df[df["approval_status"] == "Approved"]["hours_earned"].sum() /
                   df["hours_earned"].sum()) * 100

col1, col2, col3, col4 = st.columns(4)
col1.metric("✅ Approved", total_approved)
col2.metric("🕒 Pending", total_pending)
col3.metric("❌ Rejected", total_rejected)
col4.metric("📈 Avg Utilisation Rate", f"{avg_utilisation:.1f}%")




# TABS

tabs = st.tabs([
    "🧾 Requests Overview",
    "📅 Team Balance",
    "📊 Management Analytics",
    "⚙️ Admin Configuration"
])



# TAB 1: REQUESTS OVERVIEW
# TAB 1: REQUESTS OVERVIEW
with tabs[0]:
    st.subheader("🧾 All Time-Off Requests")

    # --- 🔍 FILTER CONTROLS ---
    with st.expander("Filter Options", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            supervisors = ["All"] + sorted(df["supervisor_name"].dropna().unique().tolist())
            supervisor = st.selectbox("Filter by Supervisor", supervisors, key="filter_supervisor")

            staff_names = ["All"] + sorted(df["staff_name"].dropna().unique().tolist())
            staff_filter = st.selectbox("Filter by Staff", staff_names, key="filter_staff")

        with col2:
            status_filter = st.multiselect(
                "Filter by Status",
                ["Approved", "Pending", "Rejected"],
                default=["Approved", "Pending", "Rejected"],
                key="filter_status"
            )

            # ✅ Date range filter
            min_date = df["date_earned"].min()
            max_date = df["date_earned"].max()
            date_range = st.date_input(
                "Filter by Date Earned Range",
                value=(min_date, max_date),
                key="filter_date"
            )

        # 🔎 Keyword search
        keyword = st.text_input("Search by Leave Description or Remarks", key="filter_keyword")

    # --- 🧹 APPLY FILTERS ---
    filtered_df = df.copy()
    if supervisor != "All":
        filtered_df = filtered_df[filtered_df["supervisor_name"] == supervisor]
    if staff_filter != "All":
        filtered_df = filtered_df[filtered_df["staff_name"] == staff_filter]
    if status_filter:
        filtered_df = filtered_df[filtered_df["approval_status"].isin(status_filter)]
    if date_range:
        start, end = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
        filtered_df = filtered_df[
            (filtered_df["date_earned"] >= start) & (filtered_df["date_earned"] <= end)
        ]
    if keyword:
        filtered_df = filtered_df[
            filtered_df["leave_description"].str.contains(keyword, case=False, na=False)
        ]

    # --- 🧾 DISPLAY FILTERED TABLE ---
    if not filtered_df.empty:
        st.dataframe(
            filtered_df[[
                "staff_name",
                "hours_earned",
                "leave_description",
                "approval_status",
                "supervisor_name",
                "date_earned",
                "expiry_date"
            ]].sort_values("date_earned", ascending=False).reset_index(drop=True),
            use_container_width=True
        )

        # Optional: CSV download button
        csv = filtered_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="⬇️ Download filtered results as CSV",
            data=csv,
            file_name="filtered_time_off_requests.csv",
            mime="text/csv",
        )

        st.caption(
            "Filter above to explore requests by staff, supervisor, date range, and approval status. "
            "Type keywords (e.g. *medical*, *urgent*, *offsite*) to search descriptions quickly."
        )
    else:
        st.warning("No requests match the selected filters.")




# TAB 3: TEAM BALANCES 
with tabs[1]:
    st.subheader("💰 Staff Balances and Expiry Summary (Detailed per earning batch)")

    # --- Retrieve configuration from Admin tab ---
    admin_config = st.session_state.get("admin_config", {
        "expiry_months": 3,
        "notify_days": 14,
        "min_hours": 1,
        "max_staff_day": 3
    })

    expiry_months = admin_config["expiry_months"]
    window_days = admin_config["notify_days"]

    st.caption(f"🛠 Using Admin Config — Expiry: {expiry_months} month(s), Notification window: {window_days} days")

    today = pd.Timestamp.today().normalize()

    # --- Data cleaning ---
    df["request_type"] = df["request_type"].astype(str).str.lower().str.replace("-", " ").str.strip()
    df["hours_earned"] = pd.to_numeric(df.get("hours_earned", 0), errors="coerce").fillna(0)
    df["hours_to_clear_num"] = pd.to_numeric(df.get("hours_to_clear_num", 0), errors="coerce").fillna(0)

    # --- Split accruals and claims ---
    is_accrual = df["request_type"].str.contains("record time off", na=False)
    is_claim = df["request_type"].str.contains("apply", na=False)

    accruals = df[is_accrual & (df["approval_status"] == "Approved")].copy()
    claims   = df[is_claim & (df["approval_status"] == "Approved")].copy()

    # Remove invalid accruals
    accruals = accruals[accruals["date_earned"].notna()].copy()

    # Assign expiry dates (variable)
    accruals["expiry_date"] = accruals["date_earned"] + pd.DateOffset(months=int(expiry_months))

    # --- Compute totals per staff ---
    earned_by_staff = accruals.groupby("staff_name", as_index=False).agg(total_earned=("hours_earned", "sum"))
    used_by_staff   = claims.groupby("staff_name", as_index=False).agg(hours_used=("hours_to_clear_num", "sum"))
    used_by_staff["hours_used"] = used_by_staff["hours_used"].abs()

    balances = earned_by_staff.merge(used_by_staff, on="staff_name", how="outer").fillna(0)
    balances["remaining_balance"] = (balances["total_earned"] - balances["hours_used"]).clip(lower=0)

    # Include all staff (even if no balance)
    all_staff = pd.DataFrame({"staff_name": df["staff_name"].dropna().unique()})
    balances = all_staff.merge(balances, on="staff_name", how="left").fillna(0)

    # ==============================
    # Per-lot (FIFO) breakdown
    # ==============================
    st.markdown("#### 📅 Detailed Per-Lot Breakdown")

    # --- Filtering option ---
    view_option = st.radio(
        "View Options:",
        ["Active & Non-Expired", "Historical (Expired or Fully Used)"],
        horizontal=True,
        help="Choose whether to view currently active records or past expired/fully used ones."
    )

    rows = []
    total_claimed_by_staff = claims.groupby("staff_name")["hours_to_clear_num"].sum().abs().to_dict()

    for staff, lots in accruals.sort_values(["staff_name", "date_earned"]).groupby("staff_name"):
        claimed_left = float(total_claimed_by_staff.get(staff, 0.0))
        for _, r in lots.iterrows():
            earned = float(r["hours_earned"])
            expiry = r["expiry_date"]
            date_earned = r["date_earned"]

            # FIFO consume logic
            used_here = 0.0
            if claimed_left > 0 and earned > 0:
                used_here = min(earned, claimed_left)
                claimed_left -= used_here

            remaining = max(earned - used_here, 0.0)
            days_to_expiry = (expiry - today).days if pd.notna(expiry) else np.nan

            rows.append({
                "staff_name": staff,
                "date_earned": date_earned,
                "hours_earned": earned,
                "hours_used": used_here,
                "hours_remaining": remaining,
                "expiry_date": expiry,
                "days_to_expiry": days_to_expiry
            })

    per_lot_df = pd.DataFrame(rows)

    # --- Filter and sort view depending on selection ---
    if view_option == "Active & Non-Expired":
        filtered_per_lot = (
            per_lot_df.query("hours_remaining > 0 and (expiry_date.isna() or expiry_date >= @today)")
            .sort_values(["staff_name", "expiry_date"], ascending=[True, True])
        )
    else:  # Historical view (most recent first)
        filtered_per_lot = (
            per_lot_df.query("hours_remaining == 0 or (expiry_date < @today)")
            .sort_values(["expiry_date", "staff_name"], ascending=[False, True])
        )

    # --- Display filtered records ---
    if not filtered_per_lot.empty:
        st.dataframe(
            filtered_per_lot.reset_index(drop=True),
            use_container_width=True
        )
        st.caption(f"Displaying {len(filtered_per_lot)} records under **{view_option}** view, ordered by date (most recent first).")
    else:
        st.info(f"No records found for **{view_option}** view.")

# ✅ End of Team Balances tab
# ------------------------------------------------------------

# TAB 4: MANAGEMENT ANALYTICS
with tabs[2]:
    st.subheader("📊 Management Dashboard — Utilisation & Trends")

    # 🌞 Time-Off Heatmap (based on actual leave dates)
    st.markdown("### Staff time off trends")

    # Use only approved time-offs with valid start/end dates
    heatmap_df = df[
        (df["approval_status"] == "Approved")
        & (df["start_date"].notna())
        & (df["end_date"].notna())
    ].copy()

    if not heatmap_df.empty:
        expanded_rows = []
        for _, r in heatmap_df.iterrows():
            for single_date in pd.date_range(r["start_date"], r["end_date"]):
                # ✅ Skip weekends (Saturday=5, Sunday=6)
                if single_date.weekday() >= 5:
                    continue
                expanded_rows.append({
                    "staff_name": r["staff_name"],
                    "date": single_date,
                    "hours_taken": abs(r.get("hours_to_clear_num", 0))
                })

        expanded_df = pd.DataFrame(expanded_rows)

        # Derive week/day-of-week columns
        expanded_df["week_of_month"] = expanded_df["date"].dt.day.sub(1).floordiv(7).add(1)
        expanded_df["day_of_week"] = expanded_df["date"].dt.day_name()

        # Aggregate by weekday + week number
        summary = (
            expanded_df.groupby(["week_of_month", "day_of_week"], as_index=False)
            .agg(total_hours=("hours_taken", "sum"), total_staff=("staff_name", "nunique"))
        )

        # Sort weekdays for clean visualization
        weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        summary["day_of_week"] = pd.Categorical(summary["day_of_week"], categories=weekday_order, ordered=True)

        # Altair heatmap
        heatmap = (
            alt.Chart(summary)
            .mark_rect()
            .encode(
                x=alt.X("week_of_month:O", title="Week of Month"),
                y=alt.Y(
                    "day_of_week:O",
                    title="Day of Week",
                    sort=weekday_order
                ),
                color=alt.Color("total_hours:Q", scale=alt.Scale(scheme="oranges"), title="Total Hours Taken"),
                tooltip=[
                    alt.Tooltip("week_of_month:O", title="Week"),
                    alt.Tooltip("day_of_week:O", title="Day"),
                    alt.Tooltip("total_hours:Q", title="Hours Taken", format=".1f"),
                    alt.Tooltip("total_staff:Q", title="Unique Staff")
                ]
            )
            .properties(height=300)
        )

        st.altair_chart(heatmap, use_container_width=True)
        st.caption(
            "This heatmap shows **actual days** when staff took time off "
            "(based on `start_date` to `end_date`). Darker cells indicate higher total hours taken or more staff off."
        )
    else:
        st.info("No approved time-off records with valid start/end dates found.")

    # --- Compute utilisation summary (for KPI metrics) ---
    is_accrual = df["request_type"].str.contains("record time off", case=False, na=False)
    is_claim   = df["request_type"].str.contains("apply",           case=False, na=False)

    accruals = df[is_accrual & (df["approval_status"] == "Approved")].copy()
    claims   = df[is_claim   & (df["approval_status"] == "Approved")].copy()

    claims["hours_claimed"]  = pd.to_numeric(claims.get("hours_to_clear_num", 0), errors="coerce").abs().fillna(0)
    accruals["hours_earned"] = pd.to_numeric(accruals.get("hours_earned", 0), errors="coerce").fillna(0)

    earned_by_staff = accruals.groupby("staff_name", as_index=False).agg(total_earned=("hours_earned", "sum"))
    used_by_staff   = claims.groupby("staff_name", as_index=False).agg(hours_taken=("hours_claimed", "sum"))

    usage = earned_by_staff.merge(used_by_staff, on="staff_name", how="left").fillna({"hours_taken": 0})
    usage["utilisation_rate"] = ((usage["hours_taken"] / usage["total_earned"]) * 100).clip(lower=0, upper=100)

    # --- KPI Metrics ---
    total_requests  = len(df)
    approved_count  = (df["approval_status"] == "Approved").sum()
    rejected_count  = (df["approval_status"] == "Rejected").sum()
    pending_count   = (df["approval_status"] == "Pending").sum()
    approval_rate   = approved_count / (approved_count + rejected_count) * 100 if (approved_count + rejected_count) > 0 else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Avg Utilisation", f"{usage['utilisation_rate'].mean():.1f}%")
    col2.metric("Total Hours Taken", f"{usage['hours_taken'].sum():.1f} h")
    col3.metric("Pending Requests", pending_count)
    col4.metric("Approval Rate", f"{approval_rate:.1f}%")

    st.caption("🔹 Auto-expiry rule: 3 months after earned date. Pending >7 days → auto-reject.")

    # --- Time-Off Density by Month ---
    st.markdown("### 🗓️ Time-Off Density by Month")

    density_df = df[
        (df["approval_status"] == "Approved")
        & (df["start_date"].notna())
        & (df["end_date"].notna())
    ].copy()

    if not density_df.empty:
        expanded_rows = []
        for _, r in density_df.iterrows():
            for single_date in pd.date_range(r["start_date"], r["end_date"]):
                expanded_rows.append({
                    "staff_name": r["staff_name"],
                    "date": single_date,
                    "hours_taken": abs(r.get("hours_to_clear_num", 0))
                })

        expanded_df = pd.DataFrame(expanded_rows)
        expanded_df["month"] = expanded_df["date"].dt.to_period("M").dt.to_timestamp()

        monthly_density = (
            expanded_df.groupby("month", as_index=False)
            .agg(total_hours=("hours_taken", "sum"), unique_staff=("staff_name", "nunique"))
        )

        chart_density = (
            alt.Chart(monthly_density)
            .mark_bar(size=30)
            .encode(
                x=alt.X("month:T", title="Month"),
                y=alt.Y("total_hours:Q", title="Total Hours Taken"),
                tooltip=[
                    alt.Tooltip("month:T", title="Month"),
                    alt.Tooltip("total_hours:Q", format=".1f", title="Total Hours Taken"),
                    alt.Tooltip("unique_staff:Q", title="Unique Staff Off")
                ]
            )
            .properties(height=400)
        )

        st.altair_chart(chart_density, use_container_width=True)
        st.caption(
            "Shows **total time-off hours taken each month** — useful for spotting seasonal patterns or manpower bottlenecks."
        )
    else:
        st.info("No approved time-off records with valid dates found for density analysis.")

    # --- Expiry & At-Risk Hours Timeline ---
    st.markdown("### ⏳ Expiry and At-Risk Hours Timeline")

    # --- Retrieve configuration from Admin tab ---
    admin_config = st.session_state.get("admin_config", {
        "expiry_months": 3,
        "notify_days": 14,
        "min_hours": 1,
        "max_staff_day": 3
    })
    expiry_months = admin_config["expiry_months"]
    notify_days = admin_config["notify_days"]

    expiry_df = df[
        (df["approval_status"] == "Approved")
        & (df["request_type"].str.contains("record time off", case=False, na=False))
        & (df["expiry_date"].notna())
    ].copy()

    if not expiry_df.empty:
        expiry_df["hours_earned"] = pd.to_numeric(expiry_df["hours_earned"], errors="coerce").fillna(0)
        expiry_df["expiry_month"] = expiry_df["expiry_date"].dt.to_period("M").dt.to_timestamp()

        expiry_summary = expiry_df.groupby("expiry_month", as_index=False).agg(total_hours=("hours_earned", "sum"))

        today = pd.Timestamp.today().normalize()
        expiry_df["days_to_expiry"] = (expiry_df["expiry_date"] - today).dt.days
        at_risk_df = expiry_df[expiry_df["days_to_expiry"].between(0, notify_days)]
        at_risk_by_month = at_risk_df.groupby("expiry_month", as_index=False).agg(at_risk_hours=("hours_earned", "sum"))

        expiry_summary = expiry_summary.merge(at_risk_by_month, on="expiry_month", how="left").fillna(0)

        bars = (
            alt.Chart(expiry_summary)
            .mark_bar(size=25)
            .encode(
                x=alt.X("expiry_month:T", title="Expiry Month"),
                y=alt.Y("total_hours:Q", title="Total Hours Expiring"),
                tooltip=[
                    alt.Tooltip("expiry_month:T", title="Month"),
                    alt.Tooltip("total_hours:Q", format=".1f", title="Hours Expiring"),
                    alt.Tooltip("at_risk_hours:Q", format=".1f", title=f"At-Risk (≤ {notify_days} days)")
                ]
            )
        )

        line = (
            alt.Chart(expiry_summary)
            .mark_line(color="red", point=True, strokeWidth=2)
            .encode(
                x="expiry_month:T",
                y=alt.Y("at_risk_hours:Q", title=f"At-Risk Hours (≤ {notify_days} days)"),
            )
        )

        chart_expiry = (bars + line).properties(height=400)

        st.altair_chart(chart_expiry, use_container_width=True)
        st.caption(
            f"This chart shows when earned time-off hours are due to **expire**. "
            f"The red line highlights hours **at risk of expiry within {notify_days} days**, "
            "helping managers remind staff before balances lapse."
        )
    else:
        st.info("No approved accrual records with expiry dates found for expiry timeline analysis.")


# TAB 5: ADMIN CONFIGURATION
with tabs[3]:
    st.subheader("⚙️ Company Configuration Settings")
    st.write("Customize company-wide and BU-specific time-off policies.")

    BASE_URL = "http://localhost:8000"

    # ==========================
    # COMPANY-WIDE SETTINGS
    # ==========================
    st.markdown("### 🏢 General Time-Off Policies")
    min_hours = st.number_input("Minimum Claimable Hours", 1, 12, 2)
    max_staff_day = st.number_input("Maximum Staff Allowed Off per Day", 1, 20, 3)
    expiry_months = st.number_input("Expiry Period (Months)", 1, 12, 3)
    notify_days = st.slider("Notify Before Expiry (Days)", 1, 30, 14)

    # 💾 Save Company Config (connect to backend)
    if st.button("💾 Save Company Configuration"):
        payload = {
            "config_key": "company_wide_settings",
            "config_value": {
                "expiry_months": expiry_months,
                "notify_days": notify_days,
                "min_hours": min_hours,
                "max_staff_day": max_staff_day
            }
        }

        try:
            res = requests.post(f"{BASE_URL}/api/management/config", json=payload)
            if res.status_code == 200:
                st.success("✅ Company configuration saved to backend successfully!")
            else:
                st.error(f"⚠️ Backend error: {res.text}")
        except Exception as e:
            st.error(f"❌ Failed to reach backend: {e}")

    st.markdown("---")

    # ==========================
    # BU-SPECIFIC RULES
    # ==========================
    st.markdown("### 🧩 Business Unit (BU)–Specific Rules & Configurations")
    st.caption("Each Business Unit can define its own time-off rules below.")

    # --- Retrieve BU list from backend (if available)
    try:
        res = requests.get(f"{BASE_URL}/api/management/mappings")
        if res.status_code == 200:
            bu_list = list(res.json().keys()) or ["Headquarters", "Operations", "Finance", "Engineering", "Marketing"]
        else:
            bu_list = ["Headquarters", "Operations", "Finance", "Engineering", "Marketing"]
    except Exception:
        bu_list = ["Headquarters", "Operations", "Finance", "Engineering", "Marketing"]

    selected_bu = st.selectbox("Select Business Unit", bu_list)
    st.markdown(f"#### Settings for: **{selected_bu}**")

    unit_options = ["5 minutes", "10 minutes", "15 minutes", "30 minutes", "1 hour"]
    bu_min_unit = st.selectbox("Minimum Claimable Unit", unit_options, index=2)

    col1, col2 = st.columns(2)
    with col1:
        bu_max_timeoffs = st.number_input(
            "Maximum Concurrent Time-Offs per Day", 1, 10, 2,
            help="Maximum number of time-off requests allowed in a single day for this BU."
        )
    with col2:
        bu_max_hours_day = st.number_input(
            "Maximum Total Time-Off Hours per Day", 1, 24, 8,
            help="Total hours of time-off allowed per day in this BU."
        )

    st.markdown("#### Allowed Days & Working Hours")
    bu_start_time = st.time_input("Allowed Start Time", datetime.strptime("08:00", "%H:%M").time())
    bu_end_time = st.time_input("Allowed End Time", datetime.strptime("18:00", "%H:%M").time())
    bu_weekdays = st.multiselect(
        "Allowed Days",
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        default=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    )

    # 💾 Save BU Config (connect to backend)
    if st.button("💾 Save BU Settings"):
        payload = {
            "config_key": f"BU_{selected_bu}",
            "config_value": {
                "min_unit": bu_min_unit,
                "max_concurrent_timeoffs": bu_max_timeoffs,
                "max_hours_day": bu_max_hours_day,
                "start_time": bu_start_time.strftime("%H:%M"),
                "end_time": bu_end_time.strftime("%H:%M"),
                "allowed_days": bu_weekdays
            }
        }

        try:
            res = requests.post(f"{BASE_URL}/api/management/config", json=payload)
            if res.status_code == 200:
                st.success(f"✅ Configuration for {selected_bu} saved to backend!")
            else:
                st.error(f"⚠️ Backend error: {res.text}")
        except Exception as e:
            st.error(f"❌ Failed to reach backend: {e}")

    st.markdown("---")

    # Display Summary
    st.markdown("### 🧾 Summary of BU-Specific Settings")
    bu_summary = {
        "Business Unit": selected_bu,
        "Min Claimable Unit": bu_min_unit,
        "Max Concurrent Time-Offs": bu_max_timeoffs,
        "Max Hours/Day": bu_max_hours_day,
        "Allowed Start Time": bu_start_time.strftime("%H:%M"),
        "Allowed End Time": bu_end_time.strftime("%H:%M"),
        "Allowed Days": ", ".join(bu_weekdays)
    }

    st.table(pd.DataFrame(bu_summary.items(), columns=["Setting", "Value"]))

    # ✅ Role-based restriction
    user_role = st.session_state.get("user_role", "staff")
    if user_role != "admin":
        st.warning("🚫 You do not have permission to view this section.")
        st.stop()




