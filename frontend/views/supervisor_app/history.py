# views/supervisor_app/history.py
from __future__ import annotations
import pandas as pd
import streamlit as st
from helpers import get_action_timeline

# --- emoji map (distinct icons for each type) ---
STATUS_ICONS = {
    "Approved": "✅",
    "Rejected": "❌",
    "Auto Rejected": "🔴",
    "Auto Extended": "🔄",
    "Cancelled": "🚫"
}

PRESENTABLE = [
    "Req ID","Employee","Type","Leave Description","From","To","Expiry",
    "Created","Actioned At","Status","Supervisor Remarks","Attachment"
]

def _fmt_dt(x):
    v = pd.to_datetime(x, errors="coerce")
    return "" if pd.isna(v) else v.strftime("%Y-%m-%d %H:%M:%S")

def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure consistent columns regardless of backend shape."""
    if set(PRESENTABLE).issubset(df.columns):
        out = df[PRESENTABLE].copy()
    else:
        mapping = {
            "Req ID": ["req_id","id","record_id"],
            "Employee": ["employee","staff_name"],
            "Type": ["type","request_type"],
            "Leave Description": ["leave_description"],
            "From": ["from_dt","start_date"],
            "To": ["to_dt","end_date"],
            "Expiry": ["expiry","expiry_date"],
            "Created": ["created","created_date"],
            "Actioned At": ["actioned_at","action_timestamp"],
            "Status": ["status","approval_status","event_type"],
            "Supervisor Remarks": ["supervisor_remarks","action_reason","remark"],
            "Attachment": ["attachment","attachment_name"],
        }
        out = pd.DataFrame({
            k: next((df[c] for c in v if c in df.columns), pd.Series([""]*len(df)))
            for k, v in mapping.items()
        })
    # format dates
    for c in ["From","To","Expiry","Created","Actioned At"]:
        out[c] = out[c].apply(_fmt_dt)
    return out.fillna("").replace({"None": ""})[PRESENTABLE]

def _add_emoji(status: str) -> str:
    """Add emoji based on known status labels."""
    if not status or not isinstance(status, str):
        return ""
    s = status.strip()
    for key, emoji in STATUS_ICONS.items():
        if key.lower() == s.lower():
            return f"{emoji} {key}"
    for key, emoji in STATUS_ICONS.items():
        if key.lower() in s.lower():
            return f"{emoji} {s}"
    return s

def render(_RAW):
    st.header("📋 History of Actions")

    sup = st.session_state.get("supervisor_name") or st.session_state.get("username")
    if not sup:
        st.error("Not logged in as a supervisor.")
        return

    rows = get_action_timeline({"supervisor": sup})
    df = pd.DataFrame(rows)
    st.caption(f"Supervisor → {sup!r} · fetched {len(df)} rows")

    if df.empty:
        st.info("No history records yet.")
        return

    table = _normalize(df)
    table["Status"] = table["Status"].apply(_add_emoji)

    # --- filters: single line for Search, Status, Type, Employee
    c1, c2, c3, c4 = st.columns([3,2,2,2])
    q = c1.text_input("Search", placeholder="Search any text…")
    status = c2.selectbox("Status", [""] + sorted([s for s in table["Status"].unique() if s]), index=0)
    typ = c3.selectbox("Type", [""] + sorted([t for t in table["Type"].unique() if t]), index=0)
    emp = c4.selectbox("Employee", [""] + sorted([e for e in table["Employee"].unique() if e]), index=0)

    # --- second line: date range
    d1, d2 = st.columns([1,1])
    d_from = d1.date_input("From ≥", value=None, format="YYYY/MM/DD")
    d_to   = d2.date_input("To ≤", value=None, format="YYYY/MM/DD")

    filt = table.copy()

    # Apply filters
    if q:
        ql = q.lower()
        filt = filt[filt.apply(lambda r: ql in " ".join(str(x) for x in r.values).lower(), axis=1)]
    if status:
        filt = filt[filt["Status"] == status]
    if typ:
        filt = filt[filt["Type"] == typ]
    if emp:
        filt = filt[filt["Employee"] == emp]

    # Date filtering (Created or Actioned At)
    eff_ts = pd.to_datetime(
        filt["Actioned At"].replace("", pd.NaT), errors="coerce"
    ).fillna(pd.to_datetime(filt["Created"].replace("", pd.NaT), errors="coerce"))

    if d_from:
        filt = filt[eff_ts.dt.date >= pd.to_datetime(d_from).date()]
    if d_to:
        filt = filt[eff_ts.dt.date <= pd.to_datetime(d_to).date()]

    # Sort newest first
    sort_ts = pd.to_datetime(
        filt["Actioned At"].replace("", pd.NaT), errors="coerce"
    ).fillna(pd.to_datetime(filt["Created"].replace("", pd.NaT), errors="coerce"))
    filt = filt.assign(_ts=sort_ts).sort_values(by=["_ts","Req ID"], ascending=[False, True]).drop(columns=["_ts"])

    # --- render table (Attachment shows only file name)
    filt["Attachment"] = filt["Attachment"].apply(
        lambda x: x.split("/")[-1] if isinstance(x, str) and x.strip() else ""
    )

    st.dataframe(
        filt.reset_index(drop=True),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Leave Description": st.column_config.TextColumn(width="medium"),
            "Supervisor Remarks": st.column_config.TextColumn(width="medium"),
            "Attachment": st.column_config.TextColumn(width="medium"),
            "Status": st.column_config.TextColumn(width="medium"),
        },
    )
