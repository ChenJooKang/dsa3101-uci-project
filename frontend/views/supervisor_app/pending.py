# views/supervisor_app/pending.py
from __future__ import annotations

import io
import base64
from typing import Any, Tuple

import pandas as pd
import streamlit as st

# ---- helpers from supervisor_app/helpers.py ----
from helpers import (
    fmt_date,          # safe date -> "YYYY-MM-DD" (handles NaT)
    fmt_ampm,          # "09:00 AM" etc. (safe for None) - optional
    approve_request,   # POST /api/supervisor/approve/<id>
    reject_request,    # POST /api/supervisor/reject/<id>
    fetch_attachment,
    get_admin_config_value
)

# =========================
# Utilities / Normalizers
# =========================

def _safe_date(x) -> str:
    try:
        return fmt_date(x)
    except Exception:
        try:
            ts = pd.to_datetime(x, errors="coerce")
            return "" if pd.isna(ts) else ts.strftime("%Y-%m-%d")
        except Exception:
            return ""

def _safe_num(x) -> float | None:
    try:
        v = pd.to_numeric(x, errors="coerce")
        if pd.isna(v):
            return None
        return float(v)
    except Exception:
        return None

def _hours_used(row: pd.Series) -> float | None:
    """Used(h) for Apply requests (hours_to_clear / hours_to_clear_num)."""
    typ = str(row.get("request_type", "")).lower()
    if "apply" in typ:
        v = _safe_num(row.get("hours_to_clear"))
        return abs(v) if v is not None else None
    return None

def _hours_earned(row: pd.Series) -> float | None:
    """Earned(h) for Record requests (hours_earned)."""
    typ = str(row.get("request_type", "")).lower()
    if "record" in typ:
        return _safe_num(row.get("hours_earned"))
    return None

def _display_hours(v: float | None) -> str:
    if v is None:
        return "—"
    try:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    except Exception:
        return "—"

def _ok_msg(resp: Any) -> Tuple[bool, str]:
    """
    Normalize return shapes from helper wrappers:
    - (ok, message)
    - {'ok': bool, 'message': str}
    - {'status': 'ok'|'success'|'200', 'message': str}
    """
    if isinstance(resp, tuple) and len(resp) >= 2:
        return bool(resp[0]), str(resp[1])
    if isinstance(resp, dict):
        if "ok" in resp:
            return bool(resp.get("ok")), str(resp.get("message", ""))
        if "status" in resp:
            ok = str(resp.get("status", "")).lower() in ("ok", "success", "200")
            return ok, str(resp.get("message", ""))
        return True, str(resp.get("message", "Done"))
    return True, "Done"

def _is_missing(x) -> bool:
    if x is None:
        return True
    try:
        if pd.isna(x):  # catches pd.NA / NaN / NaT
            return True
    except Exception:
        pass
    return isinstance(x, str) and x.strip() == ""

def _safe_text(x, default="—") -> str:
    return default if _is_missing(x) else str(x).strip()

def _norm_cols(df_in: pd.DataFrame) -> pd.DataFrame:
    """Shape incoming RAW from /api/supervisor/fullview into a stable schema."""
    if df_in is None or df_in.empty:
        return pd.DataFrame(columns=[
            "id","staff_name","supervisor_name","request_type","approval_status",
            "created_date","start_date","end_date","expiry_date",
            "hours_earned","hours_to_clear","leave_description",
            "start_time","end_time","attachment_name","attachment_content","attachment_path"
        ])

    df = df_in.copy()

    # map variants -> canonical names
    colmap = {
        "id": ["id", "Req ID", "record_id"],
        "staff_name": ["staff_name", "Employee", "staff"],
        "supervisor_name": ["supervisor_name", "supervisor"],
        "request_type": ["request_type", "Type"],
        "approval_status": ["approval_status", "status", "Approval"],
        "created_date": ["created_date", "Created", "created"],
        "start_date": ["start_date", "From", "from_date", "date_to_clear", "date"],
        "end_date": ["end_date", "To", "to_date"],
        "expiry_date": ["expiry_date", "Expiry"],
        "hours_earned": ["hours_earned", "Earned (h)", "hours_credit", "earned"],
        "hours_to_clear": ["hours_to_clear_num", "hours_to_clear", "Used (h)", "used"],
        "leave_description": ["leave_description", "Reason", "reason"],
        "start_time": ["start_time"],
        "end_time": ["end_time"],
        "attachment_name": ["attachment_name", "att_name"],
        "attachment_content": ["attachment_content", "att_content_b64", "attachment_b64"],
        "attachment_path": ["attachment_path", "att_path", "attachment_url"],
    }

    for tgt, cand in colmap.items():
        if tgt in df.columns:
            continue
        for c in cand:
            if c in df.columns:
                df[tgt] = df[c]
                break
        if tgt not in df.columns:
            df[tgt] = pd.NA

    # dtypes
    for c in ["created_date","start_date","end_date","expiry_date"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["hours_earned"] = pd.to_numeric(df["hours_earned"], errors="coerce")
    df["hours_to_clear"] = pd.to_numeric(df["hours_to_clear"], errors="coerce")

    # stringy columns
    for c in ["request_type","approval_status","leave_description","staff_name","supervisor_name"]:
        df[c] = df[c].astype("string")

    # sort by created_date DESC (stable, readable)
    if "created_date" in df.columns:
        df = df.sort_values("created_date", ascending=False, kind="mergesort")

    return df
def render(RAW: pd.DataFrame, TEAM=None):
    """Supervisor → Pending Approvals."""
    st.header("⏳ Pending Approvals")
    
    settings = get_admin_config_value()
    min_hours = float(settings.get("min_hours", 1))
    max_staff_day = int(settings.get("max_staff_day", 3))
    expiry_months = int(settings.get("expiry_months", 3))

    st.caption(f"🛠️ Approval rules: Minimum {min_hours}h | Max {max_staff_day} staff/day | Expiry {expiry_months} months")

    df = _norm_cols(RAW)
    if df.empty:
        st.info("No pending requests.")
        return

    # Keep only 'pending'
    status_lower = df["approval_status"].fillna("").astype(str).str.lower()
    df = df[status_lower.eq("pending")]

    if df.empty:
        st.success("🎉 No pending requests.")
        return

    # Hide cards immediately after action
    if "sv_dismissed" not in st.session_state:
        st.session_state["sv_dismissed"] = set()
    dismissed = st.session_state["sv_dismissed"]
    if "id" in df.columns:
        df = df[~df["id"].isin(dismissed)]

    if df.empty:
        st.success("🎉 No pending requests.")
        return

    n_total = len(df)
    st.caption(f"{n_total} request(s) awaiting your decision.")

    # Split into Apply vs Record
    typ_lower = df["request_type"].fillna("").astype(str).str.lower()
    df_apply  = df[typ_lower.str.contains("apply",  na=False)]
    df_record = df[typ_lower.str.contains("record", na=False)]

    def _card(r: pd.Series, idx: int):
        rid      = r.get("id")
        title    = f"{r.get('staff_name') or '—'} — {str(r.get('request_type') or '—').capitalize()}"
        reason = _safe_text(r.get("leave_description"), "—")
        start_d  = _safe_date(r.get("start_date"))
        end_d    = _safe_date(r.get("end_date"))
        created  = _safe_date(r.get("created_date"))
        expiry   = _safe_date(r.get("expiry_date"))
        used_h   = _hours_used(r)
        earned_h = _hours_earned(r)

        with st.container(border=True):
            cL, cU, cE = st.columns([0.65, 0.17, 0.18])

            with cL:
                st.markdown(f"**{title}**", help=(f"Record #{rid}" if pd.notna(rid) else None))
                st.caption(f"🕒 **Reason:** {reason}")
                st.caption(
                    "Type: "
                    f"{str(r.get('request_type') or '—')}  |  "
                    f"From: {start_d or '—'} to {end_d or '—'}  |  "
                    f"Created: {created or '—'}  |  "
                    f"Expiry: {expiry or '—'}"
                )

            with cU:
                st.write("**Used (h)**")
                st.metric(label="", value=_display_hours(used_h))

            with cE:
                st.write("**Earned (h)**")
                st.metric(label="", value=_display_hours(earned_h))

            st.markdown("---")

            # -------- Attachment block (modal-like viewer) --------
            st.markdown("#### 📎 Attachment")
            att_name = r.get("attachment_name")
            att_b64  = r.get("attachment_content")
            att_path = r.get("attachment_path")

            # materialize bytes if present in either b64 or URL/path
            raw_bytes = None
            mime = None
            fname = (att_name or "attachment").strip() or "attachment"

            if isinstance(att_b64, str) and att_b64.strip():
                try:
                    raw_bytes = base64.b64decode(att_b64, validate=True)
                except Exception:
                    pass

            if raw_bytes is None and isinstance(att_path, str) and att_path.strip():
                try:
                    raw_bytes, fetched_name, fetched_mime = fetch_attachment(att_path)
                    if fetched_name: fname = fetched_name
                    mime = fetched_mime
                except Exception as e:
                    st.caption(f"Could not fetch attachment: {e}")

            # infer mime from filename if needed
            if mime is None and "." in fname:
                ext = fname.rsplit(".", 1)[-1].lower()
                mime = {
                    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                    "gif": "image/gif", "pdf": "application/pdf",
                    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                }.get(ext, "application/octet-stream")

            if raw_bytes:
                # “open” viewer (use st.expander for broad compatibility; swap to st.dialog if your Streamlit version supports it)
                with st.expander(f"Attachment — {fname}", expanded=False):
                    # top row: icon + filename + doc type + Download
                    c1, c2 = st.columns([0.7, 0.3])
                    with c1:
                        st.markdown(f"**{fname}**")
                        doc_label = "PDF Document" if (mime and "pdf" in mime) else ("Image" if (mime and mime.startswith("image/")) else "Document")
                        st.caption(doc_label)
                    with c2:
                        st.download_button(
                            "⬇️ Download",
                            data=io.BytesIO(raw_bytes),
                            file_name=fname,
                            mime=mime or "application/octet-stream",
                            use_container_width=True,
                            key=f"dl_{rid if rid is not None else i}",
                        )

                    # preview region
                    st.markdown(
                        "<div style='border:1px solid #e5e7eb;border-radius:12px;height:360px;"
                        "display:flex;align-items:center;justify-content:center;background:#fafafa;'>",
                        unsafe_allow_html=True,
                    )
                    if mime and mime.startswith("image/"):
                        st.image(raw_bytes, use_container_width=True)
                    elif mime and "pdf" in mime:
                        # keep simple placeholder like your screenshot; embedding PDFs inline is hit-or-miss
                        st.caption("Document preview would appear here")
                    else:
                        st.caption("Preview not available for this file type")
                    st.markdown("</div>", unsafe_allow_html=True)
            else:
                st.caption("No attachment")

            if used_h and used_h < min_hours:
                st.warning(f"⚠️ Below minimum allowed hours ({min_hours}h). Approval not recommended.")
            # ---------- Remarks + Actions ----------
            st.markdown("#### Remarks (optional)")
            rkey = f"sv_remark_{rid if pd.notna(rid) else idx}"
            remark = st.text_area(
                "Add context…",
                key=rkey,
                height=84,
                label_visibility="collapsed",
                placeholder="Add a note for the staff…",
            )

            cA, cR = st.columns([0.2, 0.2])
            sup_name = st.session_state.get("username") or st.session_state.get("user") or ""

            if cA.button("✅ Approve", key=f"approve_{rkey}"):
                resp = approve_request(rid, supervisor_name=sup_name, reason=remark)
                ok, msg = _ok_msg(resp)
                if ok:
                    st.session_state["sv_dismissed"].add(rid)
                    st.success(msg or "Approved.")
                    st.rerun()
                else:
                    st.error(msg or "Approve failed.")

            if cR.button("❌ Reject", key=f"reject_{rkey}"):
                resp = reject_request(rid, supervisor_name=sup_name, reason=remark)
                ok, msg = _ok_msg(resp)
                if ok:
                    st.session_state["sv_dismissed"].add(rid)
                    st.success(msg or "Rejected.")
                    st.rerun()
                else:
                    st.error(msg or "Reject failed.")

    # -------- Accordions --------
    with st.expander(f"🍾 Apply for Time Off ({len(df_apply)})", expanded=True):
        if df_apply.empty:
            st.caption("No pending applications.")
        else:
            for i, (_, row) in enumerate(df_apply.iterrows()):
                _card(row, i)

    with st.expander(f"🛠️ Record Time Off ({len(df_record)})", expanded=True):
        if df_record.empty:
            st.caption("No pending records.")
        else:
            for i, (_, row) in enumerate(df_record.iterrows()):
                _card(row, i + 10_000)  # ensure unique keys across groups
