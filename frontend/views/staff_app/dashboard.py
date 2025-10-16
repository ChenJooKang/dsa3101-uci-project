# dashboard.py
import streamlit as st
import pandas as pd
import datetime
from datetime import timedelta, date

from .data import DB, get_balance, DAILY_TIMEOFF_LIMIT
from .helpers import DATE_FMT

def show_dashboard_tab(staff_id: int):
    st.title("📊 Staff Time-Off Dashboard")
    db = DB()
    
    # ---- Calculate summary statistics ----
    earned_hours = sum(e["hours"] for e in db["earned"] if e["staff_id"] == staff_id and e.get("status") == "Approved")
    claimed_hours = sum(c["duration_hours"] for c in db["claims"] if c["staff_id"] == staff_id)
    balance = get_balance(staff_id)
    # Pending earned hours
    pending_earned_hours = sum(e.get("hours", 0) for e in db.get("earned", [])if e.get("staff_id") == staff_id and e.get("status") == "Pending")

    # Pending claimed hours
    pending_claimed_hours = sum(c["duration_hours"] for c in db["claims"] if c["staff_id"] == staff_id and c.get("status") == "Pending")
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Extra Work Earned", f"{earned_hours:.2f} h")
    col2.metric("Total Time-Off Taken", f"{claimed_hours:.2f} h")
    col3.metric("Remaining Balance", f"{balance['remaining']:.2f} h")
    col4.metric("Pending Extra Hours", f"{pending_earned_hours:.2f} h")
    col5.metric("Pending Time-Offs", f"{pending_claimed_hours:.2f} h")
    st.divider()
    
    # # ---- Monthly summary ----
    # st.subheader("📅 Monthly Summary")
    # # combine earned and claimed
    # earned_df = pd.DataFrame([{
    #     "Date": e["date"],
    #     "Hours": e["hours"],
    #     "Type": "Extra Work",
    #     "Status": e["status"]
    # } for e in db["earned"] if e["staff_id"] == staff_id])
    
    # claims_df = pd.DataFrame([{
    #     "Date": c["date"],
    #     "Hours": c["duration_hours"],
    #     "Type": "Time Off",
    #     "Status": c["status"]
    # } for c in db["claims"] if c["staff_id"] == staff_id])
    
    # if not earned_df.empty or not claims_df.empty:
    #     df = pd.concat([earned_df, claims_df], ignore_index=True)
    #     df["Date"] = pd.to_datetime(df["Date"])
    #     df["Month"] = df["Date"].dt.to_period("M")
    #     monthly_summary = df.groupby(["Month", "Type"])["Hours"].sum().unstack(fill_value=0)
    #     st.bar_chart(monthly_summary)
    # else:
    #     st.info("No records yet to show monthly summary.")
    
    # st.divider()
    # ---- Monthly summary ----
    st.subheader("📅 Monthly Summary")

# Only include approved earned hours
    earned_df = pd.DataFrame([{
        "Date": e["date"],
        "Hours": e["hours"],
        "Type": "Extra Work",
        "Status": e["status"]
    } for e in db.get("earned", []) 
    if e.get("staff_id") == staff_id and e.get("status") == "Approved"])

    # Only include approved claims
    claims_df = pd.DataFrame([{
        "Date": c["date"],
        "Hours": c["duration_hours"],
        "Type": "Time Off",
        "Status": c["status"]
    } for c in db.get("claims", []) 
    if c.get("staff_id") == staff_id and c.get("status") == "Approved"])

# Combine and summarize if there's any data
    if not earned_df.empty or not claims_df.empty:
        df = pd.concat([earned_df, claims_df], ignore_index=True)
        df["Date"] = pd.to_datetime(df["Date"])
        df["Month"] = df["Date"].dt.to_period("M").astype(str)
        monthly_summary = df.groupby(["Month", "Type"])["Hours"].sum().unstack(fill_value=0)
        st.bar_chart(monthly_summary)
    else:
        st.info("No approved records yet to show monthly summary.")

    st.divider()


    # ---- Expiring Credits in the next 14 days ----
    st.subheader("⏳ Hours Expiring Soon (Next 14 Days)")
    balance = get_balance(staff_id)
    expiring = balance.get("expiring_soon", [])
    soon_expiring = [e for e in expiring if e.get("status") == "Approved" and 0 <= (pd.to_datetime(e["date"]).date() - date.today()).days <= 14]       
    if soon_expiring:
        exp_df = pd.DataFrame(soon_expiring)
        st.dataframe(exp_df[["hours", "date", "days_left", "status"]])
    else:
        st.info("No approved hours expiring soon.")   
         
    # ---- Expiring credits ----
    st.subheader("⏳ Hours Expiring After Approval (Next 90 Days)")
    expiring = balance.get("expiring_soon", [])
    approved_expiring = [e for e in expiring if e.get("status") == "Approved"]

    if approved_expiring:
        exp_df = pd.DataFrame(approved_expiring)
        st.dataframe(exp_df[["hours", "date", "days_left", "status"]])
    else:
        st.info("No approved Hours expiring soon.")

    # ---- Fully booked time-off dates ----
    st.subheader("🚫 Fully Booked Time-Off Dates")
    counts = {} #creates an empty dict to count how many people have taken time off on each date
    for c in db["claims"]:
        if c.get("status") in {"Pending", "Approved"}: #gets only the approved and pending requests
            counts[c["date"]] = counts.get(c["date"], 0) + 1 
    fully_booked = [d.strftime(DATE_FMT) for d, cnt in counts.items() if cnt >= DAILY_TIMEOFF_LIMIT] #ensures number of claims is below the daily time-off limit
    if fully_booked:
        st.write(", ".join(fully_booked))
    else:
        st.info("No fully booked dates.")


   