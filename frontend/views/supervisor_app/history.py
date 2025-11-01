# views/supervisor_app/history.py
from __future__ import annotations

import pandas as pd
import streamlit as st
from datetime import datetime

# UI helpers you already have
from helpers import df_filter_ui

# -----------------------------
# Small utilities
# -----------------------------

def _coerce_dt(s):
    return pd.to_datetime(s, errors="coerce")

def _pretty_col(name: str) -> str:
    parts = str(name).replace("_", " ").split()
    return " ".join([p.upper() if p.upper() == "ID" else (p[:1].upper() + p[1:]) for p in parts])

def _ensure_col(df: pd.DataFrame, name: str):
    if name not in df.columns:
        df[name] = pd.NA
    return df

def _pick_into(df: pd.DataFrame, target: str, candidates: list[str]):
    """Create/overwrite df[target] from the first present candidate col."""
    if target in df.columns:
        return
    for c in candidates:
        if c in df.columns:
            df[target] = df[c]
            return
    _ensure_col(df, target)

# -----------------------------
# Normalizer
# -----------------------------

def _normalize_history(df_in: pd.DataFrame) -> pd.DataFrame:
    """
    Map whatever the backend returns into a tidy table for History.
    Adds a filename-only 'Attachment' column from attachment_name-esque sources.
    """
    if df_in is None or df_in.empty:
        cols = [
            "Req ID","Employee","Type","Leave Description",
            "From","To","Expiry","Created","Actioned At",
            "Status","Remarks","Attachment"
        ]
        return pd.DataFrame(columns=cols)

    df = df_in.copy()

    # Canonical fields
    _pick_into(df, "id",                ["id","record_id","Req ID"])
    _pick_into(df, "staff_name",        ["staff_name","employee","Employee"])
    _pick_into(df, "request_type",      ["request_type","Type"])
    _pick_into(df, "leave_description", ["leave_description","Leave Description","reason","Reason"])
    _pick_into(df, "status",            ["status","approval_status","Approval"])
    _pick_into(df, "created",           ["created","created_date","Created"])

    # Dates / ranges
    _pick_into(df, "from",   ["from","start_date","date_from","From"])
    _pick_into(df, "to",     ["to","end_date","date_to","To"])
    _pick_into(df, "expiry", ["expiry","expiry_date","Expiry"])

    # Action timestamp
    _pick_into(df, "Actioned At", [
        "actioned_at","actioned_date","decision_date",
        "updated_at","updated_date","approved_at","rejected_at"
    ])

    # Remarks from supervisor / action
    _pick_into(df, "Remarks", ["supervisor_remarks","action_reason","remarks","reason_supervisor","Remarks"])

    # ---- Attachment (filename only) ----
    # We DO NOT expose blobs or links here—just the name to signal presence.
    _pick_into(df, "attachment_name", ["attachment_name","att_name","filename"])
    df["Attachment"] = df["attachment_name"].fillna("").replace("", "None")

    # Friendly status with icons
    df["Status"] = (
        df["status"]
        .astype("string")
        .fillna("")
        .str.title()
        .replace({
            "Approved": "✅ Approved",
            "Pending": "⏳ Pending",
            "Rejected": "❌ Rejected",
            "Cancelled": "🚫 Cancelled",
            "Auto Rejected": "⚙️ Auto Rejected"
        })
    )

    # Coerce datetimes
    for dcol in ["created","from","to","expiry","Actioned At"]:
        df[dcol] = _coerce_dt(df[dcol])

    # If there's no explicit "Actioned At", use Created as fallback
    mask_na = df["Actioned At"].isna()
    df.loc[mask_na, "Actioned At"] = df.loc[mask_na, "created"]

    # Final selection / rename
    out = pd.DataFrame({
        "Req ID": df["id"],
        "Employee": df["staff_name"],
        "Type": df["request_type"],
        "Leave Description": df["leave_description"],
        "From": df["from"],
        "To": df["to"],
        "Expiry": df["expiry"],
        "Created": df["created"],
        "Actioned At": df["Actioned At"],
        "Status": df["Status"],
        "Remarks": df["Remarks"],
        "Attachment": df["Attachment"],
    })

    # Pretty format for display (leave NaT blank)
    for dcol in ["From","To","Expiry","Created","Actioned At"]:
        out[dcol] = pd.to_datetime(out[dcol], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
        out[dcol] = out[dcol].str.replace("NaT", "", regex=False)

    return out

# -----------------------------
# Render
# -----------------------------

def render(RAW: pd.DataFrame):
    st.header("📋 History of Actions")

    if RAW is None or RAW.empty:
        st.info("No history records yet.")
        return

    hist = _normalize_history(RAW)

    # Your existing interactive filter UI; safe-guard with try in case filters aren't available
    try:
        filtered = df_filter_ui(hist, key_prefix="hist")
    except Exception:
        filtered = hist

    # Sort newest first by Created (if present)
    sort_cols = [c for c in ["Created","Actioned At"] if c in filtered.columns]
    if sort_cols:
        filtered = filtered.sort_values(by=sort_cols, ascending=[False] * len(sort_cols), na_position="last")

    # Column configs: filename only, no links
    st.dataframe(
        filtered.reset_index(drop=True),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Leave Description": st.column_config.TextColumn("Leave Description", width="medium"),
            "Remarks": st.column_config.TextColumn("Supervisor Remarks", width="medium"),
            "Attachment": st.column_config.TextColumn("Attachment", width="small"),
            "Status": st.column_config.TextColumn("Status"),
        }
    )
