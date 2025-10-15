 #============================================
# UCI TIME-OFF MANAGEMENT DASHBOARD (STREAMLIT)
# ============================================

import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
from datetime import datetime

# ---- PAGE CONFIG ----
st.set_page_config(page_title="UCI Time-Off Manager Dashboard", layout="wide")
st.title("👔 UCI Time-Off Management Dashboard")
st.write("Monitor, approve, and analyze time-off usage across all staff teams.")

# ============================================
# LOAD DATA
# ============================================
@st.cache_data
def load_data():
    df = pd.read_csv("cleaned_time_off_data.csv")

    # --- Standardize column names ---
    df.columns = df.columns.str.lower().str.strip().str.replace(" ", "_")

    # --- Convert possible date columns robustly ---
    date_cols = ["date_earned", "start_date", "end_date", "expiry_date", "created_date"]
    for col in date_cols:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce", dayfirst=True)

    # --- Handle nulls & ensure correct dtypes ---
    df["approval_status"] = df.get("approval_status", "Pending").fillna("Pending")
    df["approval_flag"] = pd.to_numeric(df.get("approval_flag", 2), errors="coerce").fillna(2)
    df["hours_earned"] = pd.to_numeric(df.get("hours_earned", 0), errors="coerce").fillna(0)
    df["staff_name"] = df.get("staff_name", "").astype(str)
    df["supervisor_name"] = df.get("supervisor_name", "").astype(str)

    # --- Derive month safely (ignore NaT rows) ---
    df["month"] = df["date_earned"].dt.to_period("M")

    return df
df = load_data()

# ============================================
# KPI SUMMARY
# ============================================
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

# ============================================
# FILTERS
# ============================================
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

# ============================================
# TABS
# ============================================
tabs = st.tabs(["🧾 Requests Overview", "📅 Team Calendar", "💰 Team Balances", "📊 Management Analytics"])

# ==============================
# TAB 1: REQUESTS OVERVIEW
# ==============================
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

# ==============================
# TAB 2: TEAM CALENDAR
# ==============================
with tabs[1]:
    st.subheader("📅 Team Calendar (Simplified View)")
    st.write("This view helps supervisors see who’s on time off at a glance.")

    calendar_df = filtered_df[filtered_df["approval_status"] == "Approved"][["staff_name", "start_date", "end_date", "hours_earned"]].dropna()
    if not calendar_df.empty:
        st.dataframe(calendar_df, use_container_width=True)
        st.caption("🟢 Approved time-offs displayed by staff and date range.")
    else:
        st.info("No approved time-off records found for the selected filters.")

# ==============================
# TAB 3: TEAM BALANCES
# ==============================
# ==============================
# TAB 3: TEAM BALANCES (reworked to show unused expiring lots)
# ==============================
with tabs[2]:
    st.subheader("💰 Staff Balances and Expiry Summary (Unused time off at risk)")
    window_days = st.slider("Expiry window (days):", 7, 180, 90, help="Show unused earned hours that will expire within this many days.")
    today = pd.Timestamp.today().normalize()

    # Ensure key numeric fields
    df["hours_earned"] = pd.to_numeric(df.get("hours_earned", 0), errors="coerce").fillna(0)
    if "hours_to_clear_num" in df.columns:
        df["hours_to_clear_num"] = pd.to_numeric(df["hours_to_clear_num"], errors="coerce").fillna(0)
    else:
        df["hours_to_clear_num"] = 0.0

    # Identify accruals (earned) and claims (usage)
    is_accrual = df["request_type"].str.contains("record time off", case=False, na=False)
    is_claim   = df["request_type"].str.contains("apply", case=False, na=False)

    accruals = df[is_accrual & (df["approval_status"] == "Approved")].copy()
    # Use the computed expiry date (3 months after date_earned)
    accruals["expiry_date"] = accruals["date_earned"] + pd.DateOffset(months=3)

    # Approved claims reduce available balance
    claims = df[is_claim & (df["approval_status"] == "Approved")].copy()
    # Some datasets record usage as negative in hours_to_clear_num; we want positive hours claimed
    claims["hours_claimed"] = claims["hours_to_clear_num"].abs()

    # ----- Balances by staff (earned / used / remaining) -----
    earned_by_staff = accruals.groupby("staff_name", as_index=False).agg(total_earned=("hours_earned", "sum"))
    used_by_staff = claims.groupby("staff_name", as_index=False).agg(hours_used=("hours_claimed", "sum"))
    balances = pd.merge(earned_by_staff, used_by_staff, on="staff_name", how="left").fillna({"hours_used": 0})
    balances["remaining_balance"] = (balances["total_earned"] - balances["hours_used"]).clip(lower=0)

    st.markdown("#### 🧾 Staff Balances")
    st.dataframe(
        balances.sort_values(["remaining_balance","total_earned"], ascending=[False, False]).reset_index(drop=True),
        use_container_width=True
    )

    # ----- FIFO allocation of used hours across accrual lots per staff -----
    # Build expiring-lots table of UNUSED hours per accrual lot
    rows = []
    # Prepare claims total per staff
    total_claimed_by_staff = claims.groupby("staff_name")["hours_claimed"].sum().to_dict()

    # Process lots in FIFO by date_earned
    for staff, lots in accruals.sort_values(["staff_name", "date_earned"]).groupby("staff_name"):
        claimed_left = float(total_claimed_by_staff.get(staff, 0.0))
        # Create mutable list of lots with hours_left to allocate
        fifo_lots = []
        for _, r in lots.iterrows():
            hours_left = float(r["hours_earned"])
            # allocate claims against this lot
            if claimed_left > 0 and hours_left > 0:
                use = min(hours_left, claimed_left)
                hours_left -= use
                claimed_left -= use
            # keep remaining portion of this lot
            fifo_lots.append({
                "staff_name": staff,
                "date_earned": r["date_earned"],
                "expiry_date": r["expiry_date"],
                "leave_description": r.get("leave_description", ""),
                "hours_left": max(hours_left, 0.0)
            })

        # collect expiring soon lots (unused portion only)
        for lot in fifo_lots:
            if pd.notna(lot["expiry_date"]) and lot["hours_left"] > 0:
                days = (lot["expiry_date"].normalize() - today).days
                if 0 <= days <= window_days:
                    rows.append({
                        **lot,
                        "days_to_expiry": days
                    })

    expiring_soon_lots = pd.DataFrame(rows)

    st.markdown("#### ⏳ Unused time-off expiring soon (FIFO lots)")
    if expiring_soon_lots.empty:
        st.success("No unused earned time-off expiring within the selected window.")
    else:
        # nice ordering: nearest expiry first, then largest remaining
        expiring_soon_lots = expiring_soon_lots.sort_values(
            ["days_to_expiry", "hours_left"], ascending=[True, False]
        )
        st.dataframe(
            expiring_soon_lots[[
                "staff_name", "hours_left", "expiry_date", "days_to_expiry", "date_earned", "leave_description"
            ]].reset_index(drop=True),
            use_container_width=True
        )
        st.write(f"⚠️ {len(expiring_soon_lots)} accrual lot(s) are at risk of expiring within {window_days} days.")

    # Quick KPI: how many staff have any at-risk unused hours
    at_risk_staff = expiring_soon_lots["staff_name"].nunique() if not expiring_soon_lots.empty else 0
    st.caption(f"🔎 Staff with at-risk unused hours: **{at_risk_staff}**")


# ==============================
# TAB 4: MANAGEMENT ANALYTICS
# ==============================
with tabs[3]:
    st.subheader("📊 Management Dashboard — Utilisation & Trends")

    # --- Utilisation per staff
    utilisation = (
        df[df["approval_status"] == "Approved"]
        .groupby("staff_name", as_index=False)
        .agg(hours_taken=("hours_earned", "sum"))
    )

    earned = (
        df.groupby("staff_name", as_index=False)
        .agg(hours_earned=("hours_earned", "sum"))
    )

    usage = pd.merge(earned, utilisation, on="staff_name", how="left").fillna(0)
    usage["utilisation_rate"] = (usage["hours_taken"] / usage["hours_earned"]) * 100

    # --- Chart 1: Utilisation by staff
    chart1 = (
        alt.Chart(usage)
        .mark_bar(size=40)
        .encode(
            x=alt.X("staff_name:N", title="Staff"),
            y=alt.Y("utilisation_rate:Q", title="Utilisation (%)"),
            color=alt.Color("staff_name:N", legend=None),
            tooltip=["staff_name", "utilisation_rate", "hours_taken", "hours_earned"]
        )
    )
    st.altair_chart(chart1, use_container_width=True)

    # --- Chart 2: Monthly usage trend
    monthly_usage = (
        df[df["approval_status"] == "Approved"]
        .groupby("month", as_index=False)
        .agg(total_hours=("hours_earned", "sum"))
    )

    chart2 = (
        alt.Chart(monthly_usage)
        .mark_line(point=True)
        .encode(
            x=alt.X("month:T", title="Month"),
            y=alt.Y("total_hours:Q", title="Hours Taken"),
            tooltip=["month", "total_hours"]
        )
    )
    st.altair_chart(chart2, use_container_width=True)

    # --- Chart 3: Approval status breakdown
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

    # --- Summary metrics
    col1, col2, col3 = st.columns(3)
    col1.metric("Avg Utilisation", f"{usage['utilisation_rate'].mean():.1f}%")
    col2.metric("Total Hours Taken", f"{usage['hours_taken'].sum():.1f} h")
    col3.metric("Pending Requests", len(df[df["approval_status"] == "Pending"]))

st.caption("🔹 Auto-expiry rule: 3 months after earned date. Pending >7 days → auto-reject.")
