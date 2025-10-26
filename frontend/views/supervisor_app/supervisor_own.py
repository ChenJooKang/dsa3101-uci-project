# supervisor_own.py
import pandas as pd
import streamlit as st
import os
from helpers import (
    compute_personal_balance_from_raw, normalize_records,
    api_get, to_abs_url, fmt1
)
from urllib.parse import quote
from helpers import fetch_fullview_df, build_team_list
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

    # Fetch records for the resolved display name
    payload = api_get("/api/supervisor/self/records")
    rows = _extract_list(payload)
    mine = normalize_records(rows)

    # Compute KPIs from 'mine' (approved only)
    if not mine.empty:
        m = mine.copy()
        m["status"] = m.get("status")
        lower = m["status"].astype(str).str.lower()
        is_record = m["Type"].astype(str).str.contains("record time off", case=False, na=False)
        is_apply = m["Type"].astype(str).str.contains("apply for time off", case=False, na=False)
        earned = float(m[is_record & (lower == "approved")]["Earned (h)"].fillna(0).sum()) if "Earned (h)" in m.columns else 0.0
        used = float(m[is_apply & (lower == "approved")]["Used (h)"].fillna(0).sum()) if "Used (h)" in m.columns else 0.0
    else:
        earned, used = 0.0, 0.0
    available = max(0.0, earned - used)
    util = (used / earned * 100.0) if earned > 0 else 0.0

    # KPIs
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Earned (h)", fmt1(earned))
    k2.metric("Used (h)", fmt1(used))
    k3.metric("Available (h)", fmt1(available))
    k4.metric("Utilization", f"{util:.1f}%")

    # Progress bar
    st.caption(f"Utilization: {util:.1f}%")
    st.progress(min(max(util / 100.0, 0.0), 1.0))

    st.subheader("Time-Off Records")

    if mine.empty:
        st.caption("No records found.")
        return

    # Attachment link column if present
    if "attachment_url" in mine.columns:
        mine["Attachment"] = mine["attachment_url"].apply(to_abs_url)

    show_cols = ["Req ID", "Created", "From", "To", "Type", "status",
                 "Earned (h)", "Used (h)", "Expiry", "Leave Description"]
    if "Attachment" in mine.columns:
        show_cols.insert(5, "Attachment")

    show = [c for c in show_cols if c in mine.columns]
    mine = mine.sort_values(by=[c for c in ["Created", "From"] if c in mine.columns],
                            ascending=[False, True])

    column_cfg = {}
    if "Attachment" in show:
        column_cfg["Attachment"] = st.column_config.LinkColumn("Attachment", display_text="Open / Download")

    st.dataframe(mine[show].reset_index(drop=True),
                 use_container_width=True, hide_index=True,
                 column_config=column_cfg)
