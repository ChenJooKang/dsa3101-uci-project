#history.py
import streamlit as st
import pandas as pd
from datetime import datetime
from helpers import df_filter_ui, fmt_date, to_abs_url 

def _first_nonnull(df, candidates, default=None):
    for name in candidates:
        if name in df.columns:
            return df[name]
    return pd.Series([default] * len(df))

def _coerce_dt(s):
    return pd.to_datetime(s, errors="coerce")

def _pretty_col(name: str) -> str:
    parts = str(name).replace("_", " ").split()
    nice = " ".join([p.upper() if p.upper() == "ID" else (p[:1].upper() + p[1:]) for p in parts])
    return nice


def render(RAW: pd.DataFrame):
    st.header("📋 History of Actions")

    if RAW is None or RAW.empty:
        st.info("No history records yet.")
        return

    hist = RAW.copy()

    hist["status"] = hist.get("status", hist.get("approval_status"))
    hist["Employee"] = hist.get("Employee", hist.get("staff_name"))
    hist["Type"] = hist.get("Type", hist.get("request_type"))
    hist["Req ID"] = hist.get("Req ID", hist.get("id"))

    hist["Leave Description"] = hist.get("Leave Description", hist.get("leave_description"))

    hist["Remarks"] = hist.get("Remarks", hist.get("action_reason", hist.get("reason")))

    hist["Created"] = _coerce_dt(hist.get("Created", hist.get("created_date")))
    hist["From"] = _coerce_dt(hist.get("From", hist.get("start_date")))
    hist["To"] = _coerce_dt(hist.get("To", hist.get("end_date")))
    hist["Expiry"] = _coerce_dt(hist.get("Expiry", hist.get("expiry_date")))

    actioned_series = _first_nonnull(
        hist,
        [
            "actioned_at",
            "actioned_date",
            "decision_date",
            "updated_at",
            "updated_date",
            "approved_at",
            "rejected_at",
        ],
        default=pd.NaT,
    )
    hist["Actioned At"] = _coerce_dt(actioned_series)
    hist.loc[hist["Actioned At"].isna(), "Actioned At"] = hist["Created"]

    if "Action" in hist.columns:
        hist = hist.drop(columns=["Action"])

    att_aliases = [
        "attachment_url",
        "attachment",
        "attachment_path",
        "file_url",
        "file_path",
        "document_url",
    ]
    for a in att_aliases:
        if a in hist.columns:
            hist["attachment_url"] = hist[a]
            break

    hist["Status"] = hist["status"].astype(str).str.title().replace({
        "Approved": "✅ Approved",
        "Pending": "⏳ Pending",
        "Rejected": "❌ Rejected",
        "Cancelled": "🚫 Cancelled",
        "Auto Rejected": "⚙️ Auto Rejected"
    })

    try:
        filtered = df_filter_ui(hist, key_prefix="hist")
    except Exception:
        filtered = hist.copy()

    cols_order = [
        "Req ID",
        "Employee",
        "Type",
        "Leave Description",
        "From",
        "To",
        "Expiry",
        "Created",
        "Actioned At",
        "Status",      
        "Remarks",
        "attachment_url",
    ]

    view = filtered[[c for c in cols_order if c in filtered.columns]].copy()
    view = view.sort_values(by=["Created"], ascending=[False], na_position="last")

    rename = {c: _pretty_col(c) for c in view.columns}
    rename["Req ID"] = "Req ID"
    rename["attachment_url"] = "Attachment"

    if "attachment_url" in view.columns:
        view["attachment_url"] = view["attachment_url"].apply(to_abs_url)

    st.dataframe(
        view.rename(columns=rename).reset_index(drop=True),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Leave Description": st.column_config.TextColumn("Leave Description", width="medium"),
            "Remarks": st.column_config.TextColumn("Supervisor Remarks", width="medium"),
            "Attachment": st.column_config.LinkColumn("Attachment", display_text="Open / Download"),
            "Status": st.column_config.TextColumn("Status"),
        }
    )
