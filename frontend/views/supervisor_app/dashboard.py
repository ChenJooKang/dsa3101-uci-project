# dashboard.py
import streamlit as st
import pandas as pd
from helpers import fmt_pct  

def render(RAW: pd.DataFrame):
    st.header("📊 Dashboard Overview")
    lower = RAW.get("status", pd.Series([], dtype=str)).astype(str).str.lower()
    pending_cnt  = int((lower == "pending").sum())
    approved_cnt = int((lower == "approved").sum())
    rejected_cnt = int((lower == "rejected").sum() + (lower == "auto rejected").sum())

    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Pending Approvals", pending_cnt)
    c2.metric("Approved", approved_cnt)
    c3.metric("Rejected", rejected_cnt)

    exp7 = 0
    try:
        exp7 = int(((pd.to_datetime(RAW["Expiry"]) - pd.Timestamp.today().normalize()).dt.days <= 7).sum())
    except Exception:
        pass
    c4.metric("Expiring ≤ 7 days", exp7)

    r = RAW.copy()
    r["status_lc"] = r["status"].astype(str).str.lower()
    r["is_approved"] = r["status_lc"].eq("approved")
    r["is_record"] = r["Type"].astype(str).str.contains("record", case=False, na=False)
    r["is_apply"]  = r["Type"].astype(str).str.contains("apply",  case=False, na=False)
    r["Earned (h)"] = pd.to_numeric(r["Earned (h)"], errors="coerce")
    r["Used (h)"]   = pd.to_numeric(r["Used (h)"],   errors="coerce")
    team_earned = float(r[r["is_approved"] & r["is_record"]]["Earned (h)"].sum(skipna=True))
    team_used   = float(r[r["is_approved"] & r["is_apply"]]["Used (h)"].sum(skipna=True))
    util = (team_used/team_earned*100.0) if team_earned>0 else 0.0
    c5.metric("Team Utilization", fmt_pct(util))

    st.markdown("#### Notifications")
    st.info(f"📋 You have {pending_cnt} pending applications to review.") if pending_cnt else st.success("No pending requests. 🎉")
