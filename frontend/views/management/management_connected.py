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
    try:
        res = requests.get(f"{BASE_URL}/api/management/overview")
        if res.status_code == 200:
            df = pd.DataFrame(res.json())

            # --- Normalize column names ---
            df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

            # --- Parse date columns safely ---
            date_cols = ["date_earned", "expiry_date", "start_date", "end_date"]
            for col in date_cols:
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], errors="coerce")

            # --- Convert numeric columns ---
            num_cols = ["hours_earned", "hours_used", "remaining_hours"]
            for col in num_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

            # --- Synthetic request_type (since backend no longer sends it) ---
            if "request_type" not in df.columns:
                df["request_type"] = np.where(
                    df.get("claim_status", "")
                      .astype(str)
                      .str.contains("Claim", case=False, na=False),
                    "Apply for time off",
                    "Record time off"
                )

            return df
        else:
            st.error(f"Backend returned {res.status_code}")
            return pd.DataFrame()
    except Exception as e:
        st.error(f"Error fetching data: {e}")
        return pd.DataFrame()


# ---- LOAD DATAFRAME ----
df = load_data()

# --- Normalize column names ---
df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

# --- Synthetic request_type (since backend no longer sends it) ---
if "request_type" not in df.columns:
    df["request_type"] = np.where(
        df["claim_status"].str.contains("Claim", case=False, na=False),
        "Apply for time off",
        "Record time off"
    )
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

try:
    res = requests.get(f"{BASE_URL}/api/management/statistics")
    if res.status_code == 200:
        stats = res.json()
        total_approved = stats.get("approved_count", 0)
        total_pending = stats.get("pending_count", 0)
        total_rejected = stats.get("rejected_count", 0)
        avg_utilisation = stats.get("utilisation_rate", 0)
    else:
        st.warning("Could not load KPI stats from backend, using local data.")
        total_approved = len(df[df["approval_status"] == "Approved"])
        total_pending = len(df[df["approval_status"] == "Pending"])
        total_rejected = len(df[df["approval_status"] == "Rejected"])
        avg_utilisation = (df[df["approval_status"] == "Approved"]["hours_earned"].sum() /
                           df["hours_earned"].sum()) * 100
except Exception as e:
    st.error(f"Error connecting to backend: {e}")

col1, col2, col3, col4 = st.columns(4)
col1.metric("✅ Approved", total_approved)
col2.metric("🕒 Pending", total_pending)
col3.metric("❌ Rejected", total_rejected)
avg_utilisation = float(avg_utilisation) if not pd.isna(avg_utilisation) else 0.0
col4.metric("📈 Avg Utilisation Rate", f"{avg_utilisation:.1f}%")





# TABS

tabs = st.tabs([
    "🧾 Requests Overview",
    "📅 Team Balance",
    "📊 Management Analytics",
    "⚙️ Admin Configuration"
])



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
    df["hours_to_clear_num"] = pd.to_numeric(
        df["hours_to_clear_num"] if "hours_to_clear_num" in df.columns else pd.Series(0, index=df.index),
        errors="coerce"
    ).fillna(0)

    # ==============================
    # Per-lot (FIFO) breakdown
    # ==============================
    st.markdown("#### 📅 Detailed Per-Lot Breakdown")

    # --- Filtering option ---
    view_option = st.radio(
        "View Options:",
        ["Active & Non-Expired", "Historical (Expired or Fully Used)"],
        horizontal=True,
        help="Select whether to view current active lots or past ones."
    )

    view_param = "active" if "Active" in view_option else "historical"

    try:
        # --- Fetch from backend ---
        res = requests.get(f"{BASE_URL}/api/management/lot_breakdown", params={"view": view_param})

        if res.status_code == 200:
            per_lot_df = pd.DataFrame(res.json())

            # --- Normalize column names ---
            per_lot_df.rename(columns={"days_to_expire": "days_to_expiry"}, inplace=True)

            # --- Parse dates and numerics safely ---
            for col in ["expiry_date", "date_earned"]:
                if col in per_lot_df.columns:
                    per_lot_df[col] = pd.to_datetime(per_lot_df[col], errors="coerce")

            if "days_to_expiry" in per_lot_df.columns:
                per_lot_df["days_to_expiry"] = pd.to_numeric(per_lot_df["days_to_expiry"], errors="coerce")

            if "hours_remaining" in per_lot_df.columns:
                per_lot_df["hours_remaining"] = pd.to_numeric(per_lot_df["hours_remaining"], errors="coerce").fillna(0)

            # ✅ Filter logic
            if view_param == "active":
                per_lot_df = per_lot_df[
                    (per_lot_df["hours_remaining"] > 0)
                    & (per_lot_df["expiry_date"].notna())
                    & (per_lot_df["expiry_date"] >= pd.Timestamp.today())
                ]
            else:  # historical
                per_lot_df = per_lot_df[
                    (per_lot_df["expiry_date"].notna())
                    & (
                        (per_lot_df["expiry_date"] < pd.Timestamp.today())
                        | (per_lot_df["hours_remaining"] <= 0)
                    )
                ]

            # ✅ Reorder columns in desired order
            desired_order = [
                "staff_name",
                "hours_earned",
                "hours_used",
                "hours_remaining",
                "expiry_date",
                "days_to_expiry",
            ]
            available_cols = [col for col in desired_order if col in per_lot_df.columns]
            per_lot_df = per_lot_df[available_cols]

            # ✅ Display results
            if per_lot_df.empty:
                st.info(f"No records found for **{view_option}** view.")
            else:
                # Sort to make it more readable
                if "expiry_date" in per_lot_df.columns:
                    if view_param == "active":
                        per_lot_df = per_lot_df.sort_values(by="expiry_date", ascending=True)
                    else:
                        per_lot_df = per_lot_df.sort_values(by="expiry_date", ascending=False)

                st.dataframe(per_lot_df.reset_index(drop=True), use_container_width=True)
                st.caption(f"Loaded {len(per_lot_df)} records from backend ({view_param} view).")

        else:
            st.warning(f"⚠️ Failed to load team balance data ({res.status_code})")
            try:
                st.json(res.json())
            except Exception:
                st.write("No additional backend message available.")

    except Exception as e:
        st.error(f"❌ Error fetching team balance data: {e}")



# ✅ End of Team Balances tab
# ------------------------------------------------------------


def load_timeoff_records():
    """
    Pulls detailed time-off records for analytics panels.
    Tries the rich per-request data first (start_date/end_date etc).
    Falls back to aggregated /api/management/timeoff_trends if that isn't available.
    Returns a pandas DataFrame (can be empty).
    """
    try:
        # 1️⃣ Try: detailed records endpoint (NOTE: your backend currently doesn't expose /api/management/timeoff_records,
        # so this may 404, which is fine; we'll fall back below.)
        try:
            res = requests.get(f"{BASE_URL}/api/management/timeoff_records")
        except Exception:
            res = None

        if res is not None and res.status_code == 200:
            df_full = pd.DataFrame(res.json())

            if (
                not df_full.empty
                and "start_date" in df_full.columns
                and "end_date" in df_full.columns
            ):
                # parse date-like cols
                for col in ["start_date", "end_date", "expiry_date"]:
                    if col in df_full.columns:
                        df_full[col] = pd.to_datetime(df_full[col], errors="coerce")

                # numeric cleanup
                df_full["hours_to_clear_num"] = pd.to_numeric(
                    df_full["hours_to_clear_num"]
                    if "hours_to_clear_num" in df_full.columns
                    else pd.Series(0, index=df_full.index),
                    errors="coerce",
                ).fillna(0)

                df_full["hours_earned"] = pd.to_numeric(
                    df_full["hours_earned"]
                    if "hours_earned" in df_full.columns
                    else pd.Series(0, index=df_full.index),
                    errors="coerce",
                ).fillna(0)

                df_full["_source"] = "detailed"
                return df_full

        # 2️⃣ Fallback: /api/management/timeoff_trends (this DOES exist in your backend)
        res2 = requests.get(f"{BASE_URL}/api/management/timeoff_trends")
        if res2.status_code == 200:
            df_trend = pd.DataFrame(res2.json())

            # coerce numeric
            if "week_of_month" in df_trend.columns:
                df_trend["week_of_month"] = pd.to_numeric(df_trend["week_of_month"], errors="coerce")
            if "total_hours_taken" in df_trend.columns:
                df_trend["total_hours_taken"] = pd.to_numeric(df_trend["total_hours_taken"], errors="coerce")

            # day-of-week ordering for charts
            weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            if "day_of_week" in df_trend.columns:
                df_trend["day_of_week"] = pd.Categorical(
                    df_trend["day_of_week"],
                    categories=weekday_order,
                    ordered=True
                )

            df_trend["_source"] = "aggregated"
            return df_trend

        # if both fail:
        st.warning(f"Backend returned {res2.status_code} (no usable data).")
        return pd.DataFrame()

    except Exception as e:
        st.error(f"Error fetching time-off records: {e}")
        return pd.DataFrame()





# TAB 4: MANAGEMENT ANALYTICS
with tabs[2]:
    st.subheader("📊 Management Dashboard — Utilisation & Trends")

    # --- Load time-off records (with start_date / end_date) ---
    trends_df = load_timeoff_records()

    if trends_df.empty:
        st.warning("No time-off record data available from backend.")
        st.stop()

    # --- Convert data types ---
    for col in ["start_date", "end_date", "expiry_date"]:
        if col in trends_df.columns:
            trends_df[col] = pd.to_datetime(trends_df[col], errors="coerce")

    trends_df["hours_to_clear_num"] = pd.to_numeric(
        trends_df["hours_to_clear_num"]
        if "hours_to_clear_num" in trends_df.columns
        else pd.Series(0, index=trends_df.index),
        errors="coerce"
    ).fillna(0)

    trends_df["hours_earned"] = pd.to_numeric(
        trends_df["hours_earned"]
        if "hours_earned" in trends_df.columns
        else pd.Series(0, index=trends_df.index),
        errors="coerce"
    ).fillna(0)

    # ============================================================
    # 🌞 HEATMAP — Time-off by weekday and week of month
    # ============================================================
    st.markdown("### 🌞 Time-Off Heatmap (by Week & Day)")

    if "_source" in trends_df.columns and trends_df["_source"].iloc[0] == "aggregated":
        # --- Aggregated fallback: use precomputed data ---
        heatmap = (
            alt.Chart(trends_df)
            .mark_rect()
            .encode(
                x=alt.X("week_of_month:O", title="Week of Month"),
                y=alt.Y("day_of_week:O", title="Day of Week"),
                color=alt.Color("total_hours_taken:Q", title="Total Hours Taken", scale=alt.Scale(scheme="oranges")),
                tooltip=[
                    alt.Tooltip("week_of_month:O", title="Week"),
                    alt.Tooltip("day_of_week:O", title="Day"),
                    alt.Tooltip("total_hours_taken:Q", title="Hours Taken", format=".1f"),
                    alt.Tooltip("unique_staff:Q", title="Unique Staff")
                ]
            )
            .properties(height=300)
        )
        st.altair_chart(heatmap, use_container_width=True)
        st.caption("⚙️ Aggregated view — total hours taken per weekday/week.")

    else:
        # --- Full records available ---
        if "approval_status" in trends_df.columns and "start_date" in trends_df.columns:
            heatmap_df = trends_df[
                (trends_df["approval_status"].str.lower() == "approved")
                & (trends_df["start_date"].notna())
                & (trends_df["end_date"].notna())
            ].copy()
        else:
            # if missing approval_status, just skip that condition
            heatmap_df = trends_df[trends_df.get("start_date").notna()] if "start_date" in trends_df else pd.DataFrame()

        if not heatmap_df.empty:
            expanded_rows = []
            for _, r in heatmap_df.iterrows():
                for single_date in pd.date_range(r["start_date"], r["end_date"]):
                    if single_date.weekday() >= 5:
                        continue
                    expanded_rows.append({
                        "staff_name": r.get("staff_name", "Unknown"),
                        "date": single_date,
                        "hours_taken": abs(r.get("hours_to_clear_num", 0))
                    })

            expanded_df = pd.DataFrame(expanded_rows)
            expanded_df["week_of_month"] = expanded_df["date"].dt.day.sub(1).floordiv(7).add(1)
            expanded_df["day_of_week"] = expanded_df["date"].dt.day_name()

            summary = (
                expanded_df.groupby(["week_of_month", "day_of_week"], as_index=False)
                .agg(total_hours=("hours_taken", "sum"), total_staff=("staff_name", "nunique"))
            )

            weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
            summary["day_of_week"] = pd.Categorical(summary["day_of_week"], categories=weekday_order, ordered=True)

            heatmap = (
                alt.Chart(summary)
                .mark_rect()
                .encode(
                    x=alt.X("week_of_month:O", title="Week of Month"),
                    y=alt.Y("day_of_week:O", title="Day of Week", sort=weekday_order),
                    color=alt.Color("total_hours:Q", title="Total Hours Taken", scale=alt.Scale(scheme="oranges")),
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
            st.caption("Each cell shows total hours of approved leave taken during that weekday/week.")
        else:
            st.info("No valid records with start/end dates found.")

   # ============================================================
    # 📈 UTILISATION METRICS (from backend API)
    # ============================================================
    st.markdown("### 📈 Utilisation Metrics")

    try:
        res = requests.get(f"{BASE_URL}/api/management/stats")
        if res.status_code == 200:
            stats = res.json()

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Avg Utilisation", f"{stats['avg_utilisation']:.1f}%")
            col2.metric("Total Hours Taken", f"{stats['total_hours_taken']:.1f} h")
            col3.metric("Pending Requests", stats['pending_requests'])
            col4.metric("Approval Rate", f"{stats['approval_rate']:.1f}%")

            st.caption(
                "🔹 Statistics reflect company-wide utilisation based on approved records. "
                "Auto-expiry rule: 3 months after earned date. Pending >7 days → auto-reject."
            )

        else:
            st.error(f"Failed to fetch utilisation stats ({res.status_code}): {res.text}")

    except Exception as e:
        st.error(f"Error fetching utilisation stats: {e}")


    # ============================================================
    # 🗓️ TIME-OFF DENSITY BY MONTH (USING BACKEND API)
    # ============================================================
    st.markdown("### 🗓️ Time-Off Density by Month")

    try:
        res = requests.get(f"{BASE_URL}/api/management/timeoff_density")
        if res.status_code == 200:
            density_df = pd.DataFrame(res.json())

            if not density_df.empty:
                # Combine month and year for sorting/labeling
                density_df["month_year"] = pd.to_datetime(
                    density_df["year"].astype(str) + "-" + density_df["month_number"].astype(str) + "-01"
                )

                # Sort chronologically
                density_df = density_df.sort_values("month_year")

                # Altair chart
                chart_density = (
                    alt.Chart(density_df)
                    .mark_bar(size=30)
                    .encode(
                        x=alt.X(
                            "month_year:T",
                            title="Month",
                            axis=alt.Axis(format="%b %Y")
                        ),
                        y=alt.Y("total_hours_taken:Q", title="Total Hours Taken"),
                        color=alt.Color(
                            "total_hours_taken:Q",
                            title="Total Hours Taken",
                            scale=alt.Scale(scheme="blues")
                        ),
                        tooltip=[
                            alt.Tooltip("month_name:N", title="Month"),
                            alt.Tooltip("year:O", title="Year"),
                            alt.Tooltip("total_hours_taken:Q", title="Total Hours", format=".1f"),
                            alt.Tooltip("unique_staff:Q", title="Unique Staff")
                        ]
                    )
                    .properties(height=400)
                )

                st.altair_chart(chart_density, use_container_width=True)
                st.caption(
                    "Shows **total time-off hours taken each month**, based on aggregated backend data. "
                    "Darker bars indicate higher total hours or more staff taking leave."
                )
            else:
                st.info("No time-off density data available.")
        else:
            st.error(f"Failed to fetch data ({res.status_code}): {res.text}")
    except Exception as e:
        st.error(f"Error fetching time-off density data: {e}")


    # ============================================================
    # ⏳ EXPIRY TIMELINE (from backend API)
    # ============================================================
    st.markdown("### ⏳ Expiry and At-Risk Hours Timeline")

    try:
        res = requests.get(f"{BASE_URL}/api/management/expiry_timeline")
        if res.status_code == 200:
            expiry_df = pd.DataFrame(res.json())

            if not expiry_df.empty:
                # Convert expiry_month to datetime for proper sorting
                expiry_df["expiry_month"] = pd.to_datetime(expiry_df["expiry_month"], errors="coerce")

                # Sort chronologically
                expiry_df = expiry_df.sort_values("expiry_month")

                # Create Altair chart
                bars = (
                    alt.Chart(expiry_df)
                    .mark_bar(size=25)
                    .encode(
                        x=alt.X("expiry_month:T", title="Expiry Month", axis=alt.Axis(format="%b %Y")),
                        y=alt.Y("hours_expiring:Q", title="Total Hours Expiring"),
                        tooltip=[
                            alt.Tooltip("month_name:N", title="Month"),
                            alt.Tooltip("year:O", title="Year"),
                            alt.Tooltip("hours_expiring:Q", format=".1f", title="Hours Expiring"),
                            alt.Tooltip("at_risk_hours:Q", format=".1f", title="At-Risk Hours (≤ notify window)")
                        ]
                    )
                )

                line = (
                    alt.Chart(expiry_df)
                    .mark_line(color="red", point=True, strokeWidth=2)
                    .encode(
                        x="expiry_month:T",
                        y=alt.Y("at_risk_hours:Q", title="At-Risk Hours (≤ notify window)")
                    )
                )

                chart_expiry = (bars + line).properties(height=400)
                st.altair_chart(chart_expiry, use_container_width=True)

                st.caption(
                    "Bars = total expiring hours. Red line = hours at risk of expiry within the notification window."
                )
            else:
                st.info("No expiry data available from backend.")
        else:
            st.error(f"Failed to fetch expiry timeline ({res.status_code}): {res.text}")
    except Exception as e:
        st.error(f"Error fetching expiry timeline data: {e}")

# TAB 5: ADMIN CONFIGURATION
with tabs[3]:
    st.subheader("⚙️ Company Configuration Settings")
    st.write("Customize company-wide and BU-specific time-off policies.")

    # ==========================
    # FETCH EXISTING SETTINGS
    # ==========================
    with st.spinner("Loading existing settings..."):
        try:
            res = requests.get(f"{BASE_URL}/admin/settings")
            if res.status_code == 200:
                config_data = res.json()
                st.success("✅ Loaded settings from backend successfully.")
            else:
                st.warning(f"⚠️ Failed to load settings ({res.status_code}) — using defaults.")
                config_data = {}
        except Exception as e:
            st.error(f"Error loading settings: {e}")
            config_data = {}

    # Default values if backend missing keys
    min_hours = int(config_data.get("min_hours", 2))
    max_staff_day = int(config_data.get("max_staff_day", 3))
    expiry_months = int(config_data.get("expiry_months", 3))
    notify_days = int(config_data.get("notify_days", 14))

    # ==========================
    # COMPANY-WIDE SETTINGS
    # ==========================
    st.markdown("### 🏢 General Time-Off Policies")
    col1, col2 = st.columns(2)
    with col1:
        min_hours = st.number_input("Minimum Claimable Hours", 1, 12, min_hours)
        expiry_months = st.number_input("Expiry Period (Months)", 1, 12, expiry_months)
    with col2:
        max_staff_day = st.number_input("Maximum Staff Allowed Off per Day", 1, 20, max_staff_day)
        notify_days = st.slider("Notify Before Expiry (Days)", 1, 30, notify_days)

    # 💾 Save Company Config (POST /admin/settings)
    if st.button("💾 Save Company Configuration"):
        payload = {
            "min_hours": min_hours,
            "max_staff_day": max_staff_day,
            "expiry_months": expiry_months,
            "notify_days": notify_days
        }
        try:
            res = requests.post(f"{BASE_URL}/admin/settings", json=payload)
            if res.status_code == 200:
                st.success("✅ Settings saved to backend successfully!")
                st.session_state["admin_config"] = payload
                st.experimental_rerun() # 🔁 reloads all tabs with new config
            else:
                st.error(f"❌ Save failed ({res.status_code}): {res.text}")
        except Exception as e:
            st.error(f"Error saving settings: {e}")

    st.markdown("---")

    # ==========================
    # BU-SPECIFIC RULES (Placeholder)
    # ==========================
    st.markdown("### 🧩 Business Unit (BU)–Specific Rules & Configurations")
    st.caption("Each Business Unit can define its own time-off rules below (mock for now).")

    bu_list = ["Headquarters", "Operations", "Finance", "Engineering", "Marketing"]
    selected_bu = st.selectbox("Select Business Unit", bu_list)
    st.markdown(f"#### Settings for: **{selected_bu}**")

    unit_options = ["5 minutes", "10 minutes", "15 minutes", "30 minutes", "1 hour"]
    bu_min_unit = st.selectbox("Minimum Claimable Unit", unit_options, index=2)

    col1, col2 = st.columns(2)
    with col1:
        bu_max_timeoffs = st.number_input(
            "Maximum Concurrent Time-Offs per Day", 1, 10, 2,
            help="Maximum number of time-off requests allowed per day for this BU."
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

    if st.button("💾 Save BU Settings"):
        st.info(f"⚙️ Mock save — backend endpoint for BU settings not implemented yet.")
        st.success(f"✅ {selected_bu} configuration saved locally (temporary).")

    st.markdown("---")

    # ==========================
    # BU SETTINGS SUMMARY
    # ==========================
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







