
# UCI TIME-OFF MANAGEMENT DASHBOARD (STREAMLIT)


import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
from datetime import datetime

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
    df = pd.read_csv("cleaned_time_off_data.csv")

    # Standardize columns
    df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")

    # Parse dates
    date_cols = ["date_earned", "start_date", "end_date", "expiry_date", "created_date"]
    for col in date_cols:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce", dayfirst=True)

    # Normalize request_type
    df["request_type"] = df.get("request_type", "").astype(str)\
        .str.lower().str.replace("-", " ").str.strip()

    # Fill basics
    df["approval_status"]   = df.get("approval_status", "Pending").fillna("Pending")
    df["approval_flag"]     = pd.to_numeric(df.get("approval_flag", 2), errors="coerce").fillna(2)
    df["hours_earned"]      = pd.to_numeric(df.get("hours_earned", 0), errors="coerce").fillna(0)
    df["hours_to_clear_num"]= pd.to_numeric(df.get("hours_to_clear_num", 0), errors="coerce").fillna(0)
    df["staff_name"]        = df.get("staff_name", "").astype(str)
    df["supervisor_name"]   = df.get("supervisor_name", "").astype(str)

    # Month helper (may be NaT if date_earned missing)
    if "date_earned" in df.columns:
        df["month"] = df["date_earned"].dt.to_period("M")
    else:
        df["month"] = pd.PeriodIndex([], freq="M")

    # Compute expiry for accruals globally so it appears in all tabs
    is_accrual = df["request_type"].str.contains("record time off", na=False)
    df.loc[is_accrual, "expiry_date"] = df.loc[is_accrual, "date_earned"] + pd.DateOffset(months=3)
    df["expiry_date"] = pd.to_datetime(df["expiry_date"], errors="coerce")

    return df

# ---- LOAD DATAFRAME ----
df = load_data()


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


# FILTERS

with st.expander("🔍 Filter Options"):
    supervisors = ["All"] + sorted(df["supervisor_name"].dropna().unique().tolist())
    supervisor = st.selectbox("Filter by Supervisor", supervisors)
    staff_names = ["All"] + sorted(df["staff_name"].dropna().unique().tolist())
    staff_filter = st.selectbox("Filter by Staff", staff_names)
    status_filter = st.multiselect("Filter by Status", ["Approved", "Pending", "Rejected"], default=["Approved", "Pending", "Rejected"])

# Apply filters
filtered_df = df.copy()
if supervisor != "All":
    filtered_df = filtered_df[filtered_df["supervisor_name"] == supervisor]
if staff_filter != "All":
    filtered_df = filtered_df[filtered_df["staff_name"] == staff_filter]
filtered_df = filtered_df[filtered_df["approval_status"].isin(status_filter)]


# TABS

tabs = st.tabs(["🧾 Requests Overview", "📅 Team Calendar", "💰 Team Balances", "📊 Management Analytics"])

# TAB 1: REQUESTS OVERVIEW

with tabs[0]:
    st.subheader("🧾 All Time-Off Requests")
    st.dataframe(
    filtered_df[[
        "staff_name", "hours_earned", "leave_description", "approval_status",
        "supervisor_name", "date_earned", "expiry_date"
    ]].sort_values("date_earned", ascending=False).reset_index(drop=True),
    use_container_width=True
    )

    st.caption("Filter above to narrow down requests by staff, supervisor, or approval status.")

# TAB 2: TEAM CALENDAR
with tabs[1]:
    st.subheader("📅 Team Calendar (Simplified View)")
    st.write("This view helps supervisors see who’s on time off at a glance.")

    calendar_df = filtered_df[filtered_df["approval_status"] == "Approved"].copy()

# Use correct column depending on request type
    calendar_df["hours_display"] = np.where(
        calendar_df["request_type"].str.contains("apply", case=False, na=False),
        calendar_df.get("hours_to_clear_num", 0).abs(),
        calendar_df.get("hours_earned", 0)
)

    calendar_df = calendar_df[["staff_name", "start_date", "end_date", "hours_display"]].dropna(subset=["start_date", "end_date"])
    calendar_df.rename(columns={"hours_display": "hours_taken"}, inplace=True)

    if not calendar_df.empty:
        st.dataframe(calendar_df, use_container_width=True)
        st.caption("🟢 Approved time-offs displayed by staff and date range.")
    else:
        st.info("No approved time-off records found for the selected filters.")


# TAB 3: TEAM BALANCES 

# ============================================
# TAB 3: TEAM BALANCES (Clean + All Staff + Accurate Expiry)
# ============================================

with tabs[2]:
    st.subheader("💰 Staff Balances and Expiry Summary (Detailed per earning batch)")

    # --- Controls ---
    window_days = st.slider(
        "Expiry window (days):", 7, 180, 90,
        help="Show unused earned hours that will expire within this many days."
    )
    expiry_months = st.number_input(
        "Expiry period (months):", min_value=1, max_value=12, value=3,
        help="Set how many months after earning the time-off expires."
    )
    today = pd.Timestamp.today().normalize()

    # --- Data cleaning ---
    df["request_type"] = df["request_type"].astype(str).str.lower().str.replace("-", " ").str.strip()
    df["hours_earned"] = pd.to_numeric(df.get("hours_earned", 0), errors="coerce").fillna(0)
    df["hours_to_clear_num"] = pd.to_numeric(df.get("hours_to_clear_num", 0), errors="coerce").fillna(0)

    # --- Split accruals and claims ---
    is_accrual = df["request_type"].str.contains("record time off", na=False)
    is_claim   = df["request_type"].str.contains("apply", na=False)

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

    # --- Summary by Staff ---
    st.markdown("#### 🧾 Summary by Staff")
    st.dataframe(
        balances.sort_values(["remaining_balance", "total_earned"], ascending=[False, False]).reset_index(drop=True),
        width="stretch"
    )

    # ==============================
    # Per-lot (FIFO) breakdown
    # ==============================
    st.markdown("#### 📅 Detailed Per-Lot Breakdown (Active, Non-Expired Lots Only)")

    rows = []
    total_claimed_by_staff = claims.groupby("staff_name")["hours_to_clear_num"].sum().abs().to_dict()

    for staff, lots in accruals.sort_values(["staff_name", "date_earned"]).groupby("staff_name"):
        claimed_left = float(total_claimed_by_staff.get(staff, 0.0))
        for _, r in lots.iterrows():
            earned = float(r["hours_earned"])
            expiry = r["expiry_date"]
            date_earned = r["date_earned"]

            # FIFO consume
            used_here = 0.0
            if claimed_left > 0 and earned > 0:
                used_here = min(earned, claimed_left)
                claimed_left -= used_here

            remaining = max(earned - used_here, 0.0)
            days_to_expiry = (expiry - today).days if pd.notna(expiry) else np.nan

            # Skip expired or zero-remaining lots
            if remaining <= 0:
                continue
            if pd.notna(expiry) and expiry < today:
                continue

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

    # --- Display filtered per-lot breakdown ---
    if not per_lot_df.empty:
        st.dataframe(
            per_lot_df.sort_values(["staff_name", "expiry_date"]),
            width="stretch"
        )

        # --- Identify soon-to-expire lots ---
        expiring_soon = per_lot_df.query("0 <= days_to_expiry <= @window_days and hours_remaining > 0")

        st.markdown("#### ⏳ Lots Expiring Soon")
        if expiring_soon.empty:
            st.success("No unused earned time-off expiring within the selected window.")
        else:
            st.dataframe(
                expiring_soon.sort_values(["days_to_expiry", "hours_remaining"]),
                width="stretch"
            )
            at_risk_count = expiring_soon["staff_name"].nunique()
            st.write(f"⚠️ {len(expiring_soon)} accrual lot(s) are at risk of expiring within {window_days} days.")
            st.caption(f"🔎 Staff with at-risk unused hours: **{at_risk_count}**")
    else:
        st.success("✅ All earned time-off hours have either been used or expired. No active lots remain.")


# TAB 4: MANAGEMENT ANALYTICS
with tabs[3]:
    st.subheader("📊 Management Dashboard — Utilisation & Trends")

    df["staff_name"] = df["staff_name"].astype(str).str.strip()
    is_accrual = df["request_type"].str.contains("record time off", case=False, na=False)
    is_claim   = df["request_type"].str.contains("apply",           case=False, na=False)

    accruals = df[is_accrual & (df["approval_status"] == "Approved")].copy()
    claims   = df[is_claim   & (df["approval_status"] == "Approved")].copy()

    claims["hours_claimed"]  = pd.to_numeric(claims.get("hours_to_clear_num", 0), errors="coerce").abs().fillna(0)
    accruals["hours_earned"] = pd.to_numeric(accruals.get("hours_earned", 0), errors="coerce").fillna(0)

    # --- Utilisation by staff ---
    earned_by_staff = (
        accruals.groupby("staff_name", as_index=False)
        .agg(total_earned=("hours_earned", "sum"))
    )
    used_by_staff = (
        claims.groupby("staff_name", as_index=False)
        .agg(hours_taken=("hours_claimed", "sum"))
    )

    usage = earned_by_staff.merge(used_by_staff, on="staff_name", how="left").fillna({"hours_taken": 0})
    usage = usage[usage["total_earned"] > 0].copy()
    usage["utilisation_rate"] = ((usage["hours_taken"] / usage["total_earned"]) * 100).clip(lower=0, upper=100)
    usage = usage.sort_values("utilisation_rate", ascending=False)

    chart1 = (
        alt.Chart(usage)
        .mark_bar(size=28)
        .encode(
            x=alt.X("staff_name:N", sort=list(usage["staff_name"]), title="Staff"),
            y=alt.Y("utilisation_rate:Q", title="Utilisation (%)", scale=alt.Scale(domain=[0, 100])),
            tooltip=["staff_name", alt.Tooltip("utilisation_rate:Q", format=".1f"),
                     alt.Tooltip("hours_taken:Q", format=".1f"), alt.Tooltip("total_earned:Q", format=".1f")]
        )
    )
    st.altair_chart(chart1, use_container_width=True)

    # --- Monthly trend of usage ---
    claims["month"] = claims["start_date"].dt.to_period("M")
    monthly_usage = claims.groupby("month", as_index=False).agg(total_hours=("hours_claimed", "sum"))
    monthly_usage["month"] = monthly_usage["month"].dt.to_timestamp()

    chart2 = (
        alt.Chart(monthly_usage)
        .mark_line(point=True)
        .encode(
            x=alt.X("month:T", title="Month"),
            y=alt.Y("total_hours:Q", title="Hours Taken"),
            tooltip=["month", alt.Tooltip("total_hours:Q", format=".1f")]
        )
    )
    st.altair_chart(chart2, use_container_width=True)

    # --- Approval breakdown ---
    approval_stats = df["approval_status"].value_counts().reset_index()
    approval_stats.columns = ["status", "count"]

    chart3 = (
        alt.Chart(approval_stats)
        .mark_arc(innerRadius=60)
        .encode(
            theta=alt.Theta(field="count", type="quantitative"),
            color=alt.Color(field="status", type="nominal"),
            tooltip=["status", "count"]
        )
    )
    st.altair_chart(chart3, use_container_width=True)

    # --- KPI Metrics ---
    total_requests  = len(df)
    approved_count  = (df["approval_status"] == "Approved").sum()
    rejected_count  = (df["approval_status"] == "Rejected").sum()
    pending_count   = (df["approval_status"] == "Pending").sum()

    # Option A: approval rate among processed requests
    approval_rate = approved_count / (approved_count + rejected_count) * 100 if (approved_count + rejected_count) > 0 else 0
    # Option B (if you prefer overall): use this instead
    # approval_rate = approved_count / total_requests * 100 if total_requests > 0 else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Avg Utilisation", f"{usage['utilisation_rate'].mean():.1f}%")
    col2.metric("Total Hours Taken", f"{usage['hours_taken'].sum():.1f} h")
    col3.metric("Pending Requests", pending_count)
    col4.metric("Approval Rate", f"{approval_rate:.1f}%")

st.caption("🔹 Auto-expiry rule: 3 months after earned date. Pending >7 days → auto-reject.")
