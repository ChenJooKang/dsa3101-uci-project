# views/supervisor_app/supervisor_own.py
from __future__ import annotations
import pandas as pd
import streamlit as st
from helpers import (
    api_get, normalize_records, fmt1,
    fetch_fullview_df, build_team_list
)

RAW = fetch_fullview_df()
TEAM = build_team_list(RAW)


def _extract_list(payload):
    if payload is None:
        return []
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for k in ("records", "data", "items", "rows", "result"):
            if k in payload and isinstance(payload[k], list):
                return payload[k]
    return []


def render(RAW: pd.DataFrame, TEAM=None):
    st.header("👤 My Stats")

    user = st.session_state.get("username")
    if not user:
        st.warning("You are not logged in.")
        return

    emp_unique = [] if RAW is None or RAW.empty else [
        str(x) for x in RAW.get("Employee", pd.Series([], dtype=str)).dropna().unique().tolist()
    ]
    emp_lut = {s.lower(): s for s in emp_unique}

    def derive_candidates(u: str):
        u = str(u)
        cands = {u, u.strip(), u.replace("_", " "), u.replace("-", " ")}
        import re as _re
        m = _re.match(r"^(.*?)(\d+)$", u.strip())
        if m:
            base, num = m.group(1), m.group(2)
            cands.add(f"{base} {num}")
            cands.add(f"Staff {num}")
        cands |= {x.title() for x in list(cands)}
        return list(dict.fromkeys([x.strip() for x in cands if x.strip()]))

    candidates = derive_candidates(user)
    picked = next((emp_lut.get(c.lower()) for c in candidates if c.lower() in emp_lut), user)

    # Fetch only the supervisor's own records
    payload = api_get("/api/supervisor/self/records")
    rows = _extract_list(payload)
    mine = normalize_records(rows)

    # -----------------------------
    # KPI Metrics
    # -----------------------------
    if not mine.empty:
        m = mine.copy()
        lower = m["status"].astype(str).str.lower()
        is_record = m["Type"].astype(str).str.contains("record time off", case=False, na=False)
        is_apply = m["Type"].astype(str).str.contains("apply for time off", case=False, na=False)
        earned = float(m[is_record & (lower == "approved")]["Earned (h)"].fillna(0).sum()) if "Earned (h)" in m.columns else 0.0
        used = float(m[is_apply & (lower == "approved")]["Used (h)"].fillna(0).sum()) if "Used (h)" in m.columns else 0.0
    else:
        earned, used = 0.0, 0.0

    available = max(0.0, earned - used)
    util = (used / earned * 100.0) if earned > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Earned (h)", fmt1(earned))
    k2.metric("Used (h)", fmt1(used))
    k3.metric("Available (h)", fmt1(available))
    k4.metric("Utilization", f"{util:.1f}%")

    st.caption(f"Utilization: {util:.1f}%")
    st.progress(min(max(util / 100.0, 0.0), 1.0))

    # -----------------------------
    # Time-Off Records Table
    # -----------------------------
    st.subheader("📁 Time-Off Records")

    if mine.empty:
        st.caption("No records found.")
        return

    # Include attachment_name column if exists
    if "attachment_name" not in mine.columns:
        mine["attachment_name"] = pd.NA

    mine["Attachment"] = mine["attachment_name"].fillna("").replace("", "None")

    # Human-readable Status
    mine["Status"] = mine["status"].astype(str).str.title().replace({
        "Approved": "✅ Approved",
        "Pending": "⏳ Pending",
        "Rejected": "❌ Rejected",
        "Cancelled": "🚫 Cancelled",
        "Auto Rejected": "⚙️ Auto Rejected"
    })

    # Order columns
    show_cols = [
        "Req ID", "Type", "Leave Description", "Status",
        "Created", "From", "To", "Expiry",
        "Earned (h)", "Used (h)", "Attachment"
    ]
    show = [c for c in show_cols if c in mine.columns]

    # Sort by creation date
    mine = mine.sort_values(by=["Created"], ascending=False)

    # Column display configs
    column_cfg = {
        "Earned (h)": st.column_config.NumberColumn("Earned (h)", format="%.1f"),
        "Used (h)": st.column_config.NumberColumn("Used (h)", format="%.1f"),
        "Created": st.column_config.DatetimeColumn("Created", format="YYYY-MM-DD"),
        "From": st.column_config.DatetimeColumn("From", format="YYYY-MM-DD"),
        "To": st.column_config.DatetimeColumn("To", format="YYYY-MM-DD"),
        "Expiry": st.column_config.DatetimeColumn("Expiry", format="YYYY-MM-DD"),
        "Attachment": st.column_config.TextColumn("Attachment", width="small"),
    }

    # Render table
    st.dataframe(
        mine[show].reset_index(drop=True),
        use_container_width=True,
        hide_index=True,
        column_config=column_cfg,
    )
