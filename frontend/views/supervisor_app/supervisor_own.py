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
    """Render the Supervisor 'My Stats' page (personal approvals and activity)."""

    st.header("👤 My Stats")
    user = st.session_state.get("username")
    if not user:
        st.warning("You are not logged in.")
        return

    # --- Build a lookup to resolve display name variants (Staff 10, staff_10, etc.)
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
    picked_display = next((emp_lut.get(c.lower()) for c in candidates if c.lower() in emp_lut), user)

    # --- Fetch only this supervisor's own records (backend should already filter)
    payload = api_get("/api/supervisor/self/records")
    rows = _extract_list(payload)
    mine = normalize_records(rows)  # expected to standardize columns

    # If backend didn't filter strictly, hard-filter to the resolved display name
    if not mine.empty:
        name_cols = [c for c in ["Employee", "staff_name"] if c in mine.columns]
        if name_cols:
            col = name_cols[0]
            low = mine[col].astype(str).str.lower()
            # match any candidate variant
            mask_any = pd.Series(False, index=mine.index)
            for c in candidates:
                mask_any |= low.eq(str(c).lower())
            # if no candidate matched, fall back to exact username to avoid dropping all
            mine = mine[mask_any] if mask_any.any() else mine

    # --- Harden field presence (some backends name things differently)
    if not mine.empty:
        # Provide Type/status if missing
        if "Type" not in mine.columns and "request_type" in mine.columns:
            mine["Type"] = mine["request_type"].astype(str)
        if "status" not in mine.columns:
            for alt in ("approval_status", "Status", "Approval"):
                if alt in mine.columns:
                    mine["status"] = mine[alt].astype(str)
                    break
            else:
                mine["status"] = ""

        # Provide Earned/Used if not already standardized by normalize_records
        if "Earned (h)" not in mine.columns:
            if "hours_earned" in mine.columns:
                mine["Earned (h)"] = pd.to_numeric(mine["hours_earned"], errors="coerce")
            else:
                mine["Earned (h)"] = 0.0
        if "Used (h)" not in mine.columns:
            # prefer numeric hours_to_clear_num if present
            if "hours_to_clear_num" in mine.columns:
                mine["Used (h)"] = pd.to_numeric(mine["hours_to_clear_num"], errors="coerce").abs()
            elif "hours_to_clear" in mine.columns:
                mine["Used (h)"] = pd.to_numeric(mine["hours_to_clear"], errors="coerce").abs()
            else:
                mine["Used (h)"] = 0.0

    # --- Tally metrics (Approved only contributes to balances)
    if not mine.empty:
        m = mine.copy()
        lower = m["status"].astype(str).str.lower()

        # Robust classification of rows
        typ = m.get("Type", pd.Series("", index=m.index)).astype(str).str.lower()
        is_record = typ.str.contains("record", na=False)  # earned
        is_apply  = typ.str.contains("apply",  na=False)  # used

        earned = float(m[is_record & (lower == "approved")]["Earned (h)"].fillna(0).sum())
        used   = float(m[is_apply  & (lower == "approved")]["Used (h)"].fillna(0).sum())
    else:
        earned, used = 0.0, 0.0

    available = max(0.0, earned - used)
    util = (used / earned * 100.0) if earned > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Earned (h)", fmt1(earned))
    k2.metric("Used (h)", fmt1(used))
    k3.metric("Available (h)", fmt1(available))
    k4.metric("Utilization", f"{util:.1f}%")

    st.caption(f"Viewing as: **{picked_display}**  ·  Utilization: **{util:.1f}%**")
    st.progress(min(max(util / 100.0, 0.0), 1.0))

    # --- Table
    st.subheader("📁 Time-Off Records")
    if mine.empty:
        st.caption("No records found.")
        return

    # Attachment label
    if "attachment_name" not in mine.columns:
        mine["attachment_name"] = pd.NA
    mine["Attachment"] = mine["attachment_name"].fillna("").replace("", "None")

    # Friendly statuses
    mine["Status"] = mine["status"].astype(str).str.title().replace({
        "Approved": "✅ Approved",
        "Pending": "⏳ Pending",
        "Rejected": "❌ Rejected",
        "Cancelled": "🚫 Cancelled",
        "Auto Rejected": "⚙️ Auto Rejected"
    })

    show_cols = [
        "Req ID", "Type", "Leave Description", "Status",
        "Created", "From", "To", "Expiry",
        "Earned (h)", "Used (h)", "Attachment"
    ]
    show = [c for c in show_cols if c in mine.columns]

    mine = mine.sort_values(by=[c for c in ["Created", "Req ID"] if c in mine.columns], ascending=False)

    column_cfg = {
        "Earned (h)": st.column_config.NumberColumn("Earned (h)", format="%.1f"),
        "Used (h)": st.column_config.NumberColumn("Used (h)", format="%.1f"),
        "Created": st.column_config.DatetimeColumn("Created", format="YYYY-MM-DD"),
        "From": st.column_config.DatetimeColumn("From", format="YYYY-MM-DD"),
        "To": st.column_config.DatetimeColumn("To", format="YYYY-MM-DD"),
        "Expiry": st.column_config.DatetimeColumn("Expiry", format="YYYY-MM-DD"),
        "Attachment": st.column_config.TextColumn("Attachment", width="small"),
    }

    st.dataframe(
        mine[show].reset_index(drop=True),
        use_container_width=True,
        hide_index=True,
        column_config=column_cfg,
    )
