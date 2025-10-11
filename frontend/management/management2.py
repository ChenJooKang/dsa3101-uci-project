# ============================================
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
        ]].sort_values("date_earned", ascending=False),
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
with tabs[2]:
    st.subheader("💰 Staff Balances and Expiry Summary")

    # Calculate balances by staff
    balances = (
        df[df["approval_status"] == "Approved"]
        .groupby("staff_name", as_index=False)
        .agg(total_earned=("hours_earned", "sum"))
    )

    # Example expiry: within 90 days of today
    today = pd.Timestamp.today()
    df["days_to_expiry"] = (df["expiry_date"] - today).dt.days
    expiring_soon = df[(df["days_to_expiry"] <= 90) & (df["days_to_expiry"] >= 0)]

    st.dataframe(balances, use_container_width=True)
    st.write(f"⚠️ {len(expiring_soon)} records expiring within 90 days.")
    st.dataframe(expiring_soon[["staff_name", "hours_earned", "expiry_date", "approval_status"]], use_container_width=True)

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
