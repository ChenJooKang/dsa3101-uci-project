# views/supervisor_app/pending.py
from __future__ import annotations
import io, base64
from typing import Any, Tuple
import pandas as pd
import streamlit as st

from helpers import (
    fmt_date, fmt_ampm, approve_request, reject_request,
    fetch_attachment, get_admin_config_value
)

# --------------------
# Utilities
# --------------------
def _safe_date(x) -> str:
    try:
        return fmt_date(x)
    except Exception:
        ts = pd.to_datetime(x, errors="coerce")
        return "" if pd.isna(ts) else ts.strftime("%Y-%m-%d")

def _safe_num(x) -> float | None:
    v = pd.to_numeric(x, errors="coerce")
    return None if pd.isna(v) else float(v)

def _is_missing(x) -> bool:
    if x is None: return True
    try:
        if pd.isna(x): return True
    except Exception:
        pass
    return isinstance(x, str) and x.strip() == ""

def _safe_text(x, default="—") -> str:
    return default if _is_missing(x) else str(x).strip()

def _hours_used(row: pd.Series) -> float | None:
    typ = str(row.get("request_type", "")).lower()
    if "apply" in typ:
        v = _safe_num(row.get("hours_to_clear"))
        return abs(v) if v is not None else None
    return None

def _hours_earned(row: pd.Series) -> float | None:
    typ = str(row.get("request_type", "")).lower()
    if "record" in typ:
        return _safe_num(row.get("hours_earned"))
    return None

def _display_hours(v: float | None) -> str:
    if v is None: return "—"
    try:
        s = f"{v:.1f}".rstrip("0").rstrip(".")
        return s if s else "0"
    except Exception:
        return "—"

def _ok_msg(resp: Any) -> Tuple[bool, str]:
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

def _norm_cols(df_in: pd.DataFrame) -> pd.DataFrame:
    if df_in is None or (isinstance(df_in, pd.DataFrame) and df_in.empty):
        return pd.DataFrame(columns=[
            "id","staff_name","supervisor_name","request_type","approval_status",
            "created_date","start_date","end_date","expiry_date",
            "hours_earned","hours_to_clear","leave_description",
            "start_time","end_time","attachment_name","attachment_content","attachment_path"
        ])
    df = pd.DataFrame(df_in).copy()
    colmap = {
        "id": ["id","Req ID","record_id"],
        "staff_name": ["staff_name","Employee","staff"],
        "supervisor_name": ["supervisor_name","supervisor"],
        "request_type": ["request_type","Type"],
        "approval_status": ["approval_status","status","Approval"],
        "created_date": ["created_date","Created","created"],
        "start_date": ["start_date","From","from_date","date_to_clear","date"],
        "end_date": ["end_date","To","to_date"],
        "expiry_date": ["expiry_date","Expiry"],
        "hours_earned": ["hours_earned","Earned (h)","hours_credit","earned"],
        "hours_to_clear": ["hours_to_clear_num","hours_to_clear","Used (h)","used"],
        "leave_description": ["leave_description","Reason","reason"],
        "start_time": ["start_time"],
        "end_time": ["end_time"],
        "attachment_name": ["attachment_name","att_name"],
        "attachment_content": ["attachment_content","att_content_b64","attachment_b64"],
        "attachment_path": ["attachment_path","att_path","attachment_url"],
    }
    for tgt, cands in colmap.items():
        if tgt in df.columns: continue
        for c in cands:
            if c in df.columns:
                df[tgt] = df[c]; break
        if tgt not in df.columns:
            df[tgt] = pd.NA
    for c in ["created_date","start_date","end_date","expiry_date"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["hours_earned"] = pd.to_numeric(df["hours_earned"], errors="coerce")
    df["hours_to_clear"] = pd.to_numeric(df["hours_to_clear"], errors="coerce")
    for c in ["request_type","approval_status","leave_description","staff_name","supervisor_name"]:
        df[c] = df[c].astype("string")
    if "created_date" in df.columns:
        df = df.sort_values("created_date", ascending=False, kind="mergesort")
    return df

# --------------------
# CARD RENDERER (TOP-LEVEL!)
# --------------------
def _card(r: pd.Series, idx: int, *, min_hours: float):
    """Render one request card."""
    try:
        rid = r.get("id")                     # ✅ define first
        title = f"{r.get('staff_name') or '—'} — {str(r.get('request_type') or '—').capitalize()}"
        reason = _safe_text(r.get("leave_description"), "—")
        start_d = _safe_date(r.get("start_date"))
        end_d = _safe_date(r.get("end_date"))
        created = _safe_date(r.get("created_date"))
        expiry = _safe_date(r.get("expiry_date"))
        used_h = _hours_used(r)
        earned_h = _hours_earned(r)

        with st.container(border=True):
            cL, cU, cE = st.columns([0.65, 0.17, 0.18])

            with cL:
                # ✅ rid is always defined now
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

        # ---- Attachment viewer ----
        st.markdown("#### 📎 Attachment")
        att_name = r.get("attachment_name")
        att_b64  = r.get("attachment_content")
        rid      = r.get("id")

        raw_bytes, mime = None, None
        fname = (att_name or f"record_{rid}_attachment").strip() or "attachment"

        # Try decode inline (if backend returned base64)
        if isinstance(att_b64, str) and att_b64.strip():
            try:
                raw_bytes = base64.b64decode(att_b64, validate=True)
            except Exception:
                raw_bytes = None

        # Otherwise try fetch from backend API
        if raw_bytes is None and rid:
            try:
                backend = st.session_state.get("backend_url", "http://localhost:8000")
                url = f"{backend.rstrip('/')}/api/records/{rid}/attachment"
                import requests
                resp = requests.get(url, timeout=6)
                if resp.ok:
                    raw_bytes = resp.content
                    if "Content-Disposition" in resp.headers:
                        from re import findall
                        names = findall(r'filename="?([^";]+)"?', resp.headers["Content-Disposition"])
                        if names: fname = names[0]
                    mime = resp.headers.get("Content-Type", "application/octet-stream")
            except Exception as e:
                st.caption(f"Could not fetch attachment: {e}")

        # infer mime from filename
        if mime is None and "." in fname:
            ext = fname.rsplit(".", 1)[-1].lower()
            mime = {
                "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                "gif": "image/gif", "pdf": "application/pdf",
                "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            }.get(ext, "application/octet-stream")

        if raw_bytes:
            with st.expander(f"Attachment — {fname}", expanded=False):
                c1, c2 = st.columns([0.7, 0.3])
                with c1:
                    st.markdown(f"**{fname}**")
                    st.caption(mime or "application/octet-stream")
                with c2:
                    st.download_button(
                        "⬇️ Download",
                        data=io.BytesIO(raw_bytes),
                        file_name=fname,
                        mime=mime or "application/octet-stream",
                        use_container_width=True,
                        key=f"dl_{rid}"
                    )

                # preview zone
                if mime and mime.startswith("image/"):
                    st.image(raw_bytes, use_container_width=True)
                elif mime and "pdf" in mime:
                    st.caption("PDF preview placeholder (open with Download)")
                else:
                    st.caption("Preview not available")
        else:
            st.caption("No attachment uploaded.")

        if (used_h is not None) and (used_h < min_hours):
            st.warning(f"⚠️ Below minimum allowed hours ({min_hours}h). Approval not recommended.")

        st.markdown("#### Remarks (optional)")
        rkey = f"sv_remark_{rid if pd.notna(rid) else idx}"
        remark = st.text_area("Add context…", key=rkey, height=84, label_visibility="collapsed", placeholder="Add a note for the staff…")

        cA, cR = st.columns([0.2, 0.2])
        sup_name = st.session_state.get("username") or st.session_state.get("user") or ""

        if cA.button("✅ Approve", key=f"approve_{rkey}"):
            ok, msg = _ok_msg(approve_request(rid, supervisor_name=sup_name, reason=remark))
            if ok:
                st.session_state.setdefault("sv_dismissed", set()).add(rid)
                st.success(msg or "Approved.")
                st.rerun()
            else:
                st.error(msg or "Approve failed.")

        if cR.button("❌ Reject", key=f"reject_{rkey}"):
            ok, msg = _ok_msg(reject_request(rid, supervisor_name=sup_name, reason=remark))
            if ok:
                st.session_state.setdefault("sv_dismissed", set()).add(rid)
                st.success(msg or "Rejected.")
                st.rerun()
            else:
                st.error(msg or "Reject failed.")
    except Exception as e:
        st.error(f"❌ Error rendering card: {e}")
        import traceback; st.code(traceback.format_exc())

# --------------------
# MAIN RENDER
# --------------------
def render(RAW: pd.DataFrame, TEAM=None):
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

    status_lower = df["approval_status"].fillna("").astype(str).str.lower()
    df = df[status_lower.eq("pending")]
    if df.empty:
        st.success("🎉 No pending requests.")
        return

    # hide cards dismissed after an action
    dismissed = st.session_state.setdefault("sv_dismissed", set())
    if "id" in df.columns:
        df = df[~df["id"].isin(dismissed)]
    if df.empty:
        st.success("🎉 No pending requests.")
        return

    typ_lower = df["request_type"].fillna("").astype(str).str.lower()
    df_apply  = df[typ_lower.str.contains("apply",  na=False)]
    df_record = df[typ_lower.str.contains("record", na=False)]

    with st.expander(f"🍾 Apply for Time Off ({len(df_apply)})", expanded=True):
        if df_apply.empty:
            st.caption("No pending applications.")
        else:
            for i, (_, row) in enumerate(df_apply.iterrows()):
                _card(row, i, min_hours=min_hours)

    with st.expander(f"🛠️ Record Time Off ({len(df_record)})", expanded=True):
        if df_record.empty:
            st.caption("No pending records.")
        else:
            for i, (_, row) in enumerate(df_record.iterrows()):
                _card(row, i + 10_000, min_hours=min_hours)
