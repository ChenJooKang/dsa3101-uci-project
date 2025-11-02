# dashboard.py

import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta
import requests
from urllib.parse import quote as _q
from streamlit_autorefresh import st_autorefresh

from helpers import DATE_FMT
from data import get_balance, API_BASE, _me_name, get_staff_records

# ------------------ Helper Functions ------------------

# def fetch_notifications(staff_name):
#     """Fetch staff notifications from the backend API."""
#     try:
#         response = requests.get(f"{API_BASE}/staff/notifications/{staff_name}")
#         response.raise_for_status()
#         data = response.json()

#         # Sort by created_at descending
#         notifications = sorted(data, key=lambda x: x["created_at"], reverse=True)
#         return notifications
#     except Exception as e:
#         print("Error fetching notifications:", e)
#         return []

def fetch_notifications(staff_name):
    """Fetch staff notifications (from supervisor_action_history)."""
    try:
        response = requests.get(f"{API_BASE}/api/staff/{staff_name}/notifications")
        response.raise_for_status()
        data = response.json()
        # Sort newest first
        notifications = sorted(data, key=lambda x: x["created_at"], reverse=True)
        return notifications
    except Exception as e:
        print("Error fetching notifications:", e)
        return []

    

def _metric_card(label, value, help_text=None, delta=None, delta_color="normal"):
    """Reusable metric helper."""
    st.metric(label, f"{value:.1f} h", delta=delta, delta_color=delta_color, help=help_text or "")


def _filter_records(recs, request_type=None, statuses=None):
    """Filter staff records by type and approval statuses (list or single)."""
    if statuses is None:
        statuses = []
    return [
        r for r in recs
        if (not request_type or r.get("request_type") == request_type)
        and (not statuses or r.get("approval_status") in statuses)
    ]


def _build_expiry_table(recs, days=90):
    """Build expiry table from records within the next X days."""
    today = pd.Timestamp.today().date()
    rows = []
    for r in recs:
        try:
            expiry = pd.to_datetime(r["expiry_date"]).date()
            days_left = (expiry - today).days
            if 0 <= days_left <= days:
                rows.append({
                    "Hours": float(r["hours_earned"]),
                    "Expiry Date": expiry.strftime("%Y-%m-%d"),
                    "Days Left": days_left,
                    "Date Earned": pd.to_datetime(r["date_earned"]).strftime("%Y-%m-%d"),
                })
        except Exception:
            continue
    if not rows:
        return None
    return pd.DataFrame(rows).sort_values("Days Left")



def show_dashboard_tab(staff_id: int):
    """Render the Staff Dashboard tab."""
    # Poll every 10 seconds
    import time
    from streamlit_autorefresh import st_autorefresh
    
    st.title(f"📊 Staff Dashboard — {_me_name()}")

    # ---- Notifications Section ----
    st.subheader("🔔 Notifications")
    notif_container = st.empty()  # Placeholder to update notifications dynamically

    # Optional: auto-refresh page every 10s
    count = st_autorefresh(interval=10000, limit=None, key="notif_refresh")

    staff_name = _me_name()  # Or your internal staff identifier
    notifications = fetch_notifications(staff_name)

    if notifications:
        for n in notifications:
            # created_at = datetime.fromisoformat(n["created_at"]).strftime("%Y-%m-%d %H:%M")
            created_at = datetime.strptime(n["created_at"], "%a, %d %b %Y %H:%M:%S %Z").strftime("%Y-%m-%d %H:%M")
            notif_container.markdown(f"- **{created_at}** — {n['message']}")
    else:
        notif_container.info("No new notifications.")

    # Fetch balance and records
    bal = get_balance(staff_id)
    recs = get_staff_records(staff_id)
    
    # Extract all metrics
    # total_earned = float(bal.get("earned_hours", 0.0))
    # total_approved_claims = float(bal.get("total_approved_claims", 0.0))
    # claimable = float(bal.get("claimable_hours", 0.0))
    # total_non_expired = float(bal.get("total_non_expired_hours", 0.0))
    # expired = float(bal.get("expired_hours", 0.0))
    # overclaimed = float(bal.get("overclaimed_hours", 0.0))
    # used_from_valid = float(bal.get("used_hours", 0.0))
    # used_non_expired = total_non_expired - claimable
    # net_balance = claimable - overclaimed
    # --- Status Filter ---


    # --- Extract balances ---
    total_earned = float(bal.get("earned_hours", 0.0))
    total_claims = float(bal.get("total_approved_claims", 0.0))
    claimable = float(bal.get("claimable_hours", 0.0))
    total_non_expired = float(bal.get("total_non_expired_hours", 0.0))
    expired = float(bal.get("expired_hours", 0.0))
    overclaimed = float(bal.get("overclaimed_hours", 0.0))
    used_valid = float(bal.get("used_hours", 0.0))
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
    # detail_col1, detail_col2, detail_col3 = st.columns(3)
    
    # with detail_col1:
    #     st.metric(
    #         "Total Earned", 
    #         f"{total_earned:.1f} h", 
    #         help="All extra work hours earned (including expired)"
    #     )
    #     st.metric(
    #         "Expired Hours", 
    #         f"{expired:.1f} h", 
    #         help="Earned hours that have passed their expiry date"
    #     )

    # with detail_col2:
    #     st.metric(
    #         "Total Claimed", 
    #         f"{total_approved_claims:.1f} h", 
    #         help="All approved time-off requests"
    #     )
    #     st.metric(
    #         "Valid Claims", 
    #         f"{used_from_valid:.1f} h", 
    #         help="Time-off claims backed by valid credits"
    #     )
    
    # with detail_col3:
    #     if overclaimed > 0:
    #         st.metric(
    #             "Overclaimed", 
    #             f"{overclaimed:.1f} h", 
    #             help="Hours claimed without valid credits"
    #         )

    # # NET Balance
    #     if net_balance >= 0:
    #         st.metric(
    #             "Net Balance", 
    #             f"{net_balance:.1f} h",
    #             delta="Available",
    #             delta_color="normal",
    #             help="Net Balance = Claimable - Overclaimed"
    #         )
    #     else:
    #         st.metric(
    #             "Net Balance", 
    #             f"{net_balance:.1f} h",
    #             delta=f"{abs(net_balance):.1f}h Deficit",
    #             delta_color="inverse",
    #             help="Net Balance = Claimable - Overclaimed"
    #         )

    # st.divider()

    # --- Metric Layout ---
    c1, c2, c3 = st.columns(3)
    with c1:
        _metric_card("Total Earned", total_earned, "All extra work hours earned (including expired)")
        _metric_card("Expired Hours", expired, "Earned hours past their expiry date")
    with c2:
        _metric_card("Total Claimed", total_claims, "All approved time-off requests")
        _metric_card("Valid Claims", used_valid, "Time-off claims backed by valid credits")
    with c3:
        if overclaimed > 0:
            _metric_card("Overclaimed", overclaimed, "Hours claimed without valid credits")
        delta_text = "Available" if net_balance >= 0 else f"{abs(net_balance):.1f}h Deficit"
        delta_color = "normal" if net_balance >= 0 else "inverse"
        _metric_card("Net Balance", net_balance, "Net = Claimable - Overclaimed", delta=delta_text, delta_color=delta_color)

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
        st.dataframe(exp_df, width='stretch', hide_index=True)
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
        st.dataframe(exp_df, width='stretch', hide_index=True)
    else:
        st.info("✅ No hours expiring in the next 90 days.")
