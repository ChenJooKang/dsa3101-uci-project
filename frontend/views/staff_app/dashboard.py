# dashboard.py
import streamlit as st
import pandas as pd
from datetime import date as _date
import requests
from urllib.parse import quote as _q

from .helpers import DATE_FMT
from .data import get_balance, API_BASE, _me_name, get_staff_records

def show_dashboard_tab(staff_id: int):
    st.title("📊 Staff Time-Off Dashboard")

    # Fetch balance and records
    bal = get_balance(staff_id)
    recs = get_staff_records(staff_id)
    
    # Extract all metrics
    total_earned = float(bal.get("earned_hours", 0.0))
    total_approved_claims = float(bal.get("total_approved_claims", 0.0))
    claimable = float(bal.get("claimable_hours", 0.0))
    total_non_expired = float(bal.get("total_non_expired_hours", 0.0))
    expired = float(bal.get("expired_hours", 0.0))
    overclaimed = float(bal.get("overclaimed_hours", 0.0))
    used_from_valid = float(bal.get("used_hours", 0.0))
    used_non_expired = total_non_expired - claimable
    net_balance = claimable - overclaimed
    
    # Complete Balance Breakdown - always shown
    st.subheader("Complete Balance Breakdown")
    
    # Status messages
    if total_non_expired == 0 and total_earned > 0:
        st.info("ℹ️ **All your earned credits have expired.** You have 0.0 hours available to claim.")
    
    if overclaimed > 0:
        st.error(f"🚫 **{overclaimed:.1f} hours** were approved but had no valid credits at the time of the claim.")
    
    # Detailed breakdown in 3 columns
    detail_col1, detail_col2, detail_col3 = st.columns(3)
    
    with detail_col1:
        st.metric(
            "Total Earned", 
            f"{total_earned:.1f} h", 
            help="All extra work hours earned (including expired)"
        )
        st.metric(
            "Expired Hours", 
            f"{expired:.1f} h", 
            help="Earned hours that have passed their expiry date"
        )

    with detail_col2:
        st.metric(
            "Total Claimed", 
            f"{total_approved_claims:.1f} h", 
            help="All approved time-off requests"
        )
        st.metric(
            "Valid Claims", 
            f"{used_from_valid:.1f} h", 
            help="Time-off claims backed by valid credits"
        )
    
    with detail_col3:
        if overclaimed > 0:
            st.metric(
                "Overclaimed", 
                f"{overclaimed:.1f} h", 
                help="Hours claimed without valid credits"
            )

    # NET Balance
        if net_balance >= 0:
            st.metric(
                "Net Balance", 
                f"{net_balance:.1f} h",
                delta="Available",
                delta_color="normal",
                help="Net Balance = Claimable - Overclaimed"
            )
        else:
            st.metric(
                "Net Balance", 
                f"{net_balance:.1f} h",
                delta=f"{abs(net_balance):.1f}h Deficit",
                delta_color="inverse",
                help="Net Balance = Claimable - Overclaimed"
            )

    st.divider()

    # ---- Monthly summary ----
    st.subheader("📅 Monthly Hours Summary")
    
    # Build dataframes from records
    rows = []
    for r in recs:
        status = r.get("approval_status")
        
        # Extra work earned
        if r.get("request_type") == "Record time off" and status == "Approved":
            if r.get("date_earned") and r.get("hours_earned"):
                date_earned = pd.to_datetime(r["date_earned"])
                
                rows.append({
                    "Date": date_earned,
                    "Hours": float(r["hours_earned"]),
                    "Type": "Hours Earned",
                    "Month": date_earned.to_period("M").strftime("%Y-%m"),
                })
        
        # Time off claims
        elif r.get("request_type") == "Apply for time off" and status == "Approved":
            if r.get("start_date") and r.get("hours_to_clear_num"):
                rows.append({
                    "Date": pd.to_datetime(r["start_date"]),
                    "Hours": float(r["hours_to_clear_num"]),
                    "Type": "Time-off Hours Claimed",
                    "Month": pd.to_datetime(r["start_date"]).to_period("M").strftime("%Y-%m"),
                })

    if rows:
        df = pd.DataFrame(rows)
        
        # Create pivot table for stacked bar chart
        monthly = df.groupby(["Month", "Type"])["Hours"].sum().unstack(fill_value=0.0)
        
        # Reorder columns for better visualization (Earned, Used)
        col_order = [col for col in ["Earned", "Used"] if col in monthly.columns]
        if col_order:
            monthly = monthly[col_order]
        
        # Display chart with custom colors
        st.bar_chart(monthly, color=["#4CAF50", "#2196F3"])
        
    else:
        st.info("No approved records yet to show monthly summary.")

    st.divider()

    # ---- Expiring credits (Next 14 Days) ----
    st.subheader("⏳ Hours Expiring Soon (Next 14 Days)")
    
    expiring_soon = []
    today = pd.Timestamp.today().date()
    
    for r in recs:
        if (r.get("request_type") == "Record time off" and 
            r.get("approval_status") == "Approved" and 
            r.get("expiry_date") and 
            r.get("hours_earned")):
            
            try:
                expiry = pd.to_datetime(r["expiry_date"]).date()
                days_left = (expiry - today).days
                
                if 0 <= days_left <= 14:
                    expiring_soon.append({
                        "Hours": float(r["hours_earned"]),
                        "Expiry Date": expiry.strftime("%Y-%m-%d"),
                        "Days Left": days_left,
                        "Date Earned": pd.to_datetime(r["date_earned"]).strftime("%Y-%m-%d"),
                    })
            except Exception:
                pass
    
    if expiring_soon:
        exp_df = pd.DataFrame(expiring_soon).sort_values("Days Left")
        st.dataframe(exp_df, use_container_width=True, hide_index=True)
    else:
        st.info("✅ No hours expiring in the next 14 days.")

    st.divider()

    # ---- All expiring credits (Next 90 Days) ----
    st.subheader("📋 All Hours Expiring (Next 90 Days)")
    
    expiring_90 = []
    
    for r in recs:
        if (r.get("request_type") == "Record time off" and 
            r.get("approval_status") == "Approved" and 
            r.get("expiry_date") and 
            r.get("hours_earned")):
            
            try:
                expiry = pd.to_datetime(r["expiry_date"]).date()
                days_left = (expiry - today).days
                
                if 0 <= days_left <= 90:
                    expiring_90.append({
                        "Hours": float(r["hours_earned"]),
                        "Expiry Date": expiry.strftime("%Y-%m-%d"),
                        "Days Left": days_left,
                        "Date Earned": pd.to_datetime(r["date_earned"]).strftime("%Y-%m-%d"),
                    })
            except Exception:
                pass
    
    if expiring_90:
        exp_df = pd.DataFrame(expiring_90).sort_values("Days Left")
        st.dataframe(exp_df, use_container_width=True, hide_index=True)
    else:
        st.info("✅ No hours expiring in the next 90 days.")