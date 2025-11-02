# views/supervisor_app/pending.py
from __future__ import annotations
import io, base64
from typing import Any, Tuple
import pandas as pd
import streamlit as st
import requests
import re
from helpers import (
    fmt_date, fmt_ampm, approve_request, reject_request, get_admin_config_value, bump_data_version,
    attachment_url, preview_attachment_inline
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

def _handle_action(do_request_fn, rid, sup_name, remark, success_label):
    sup_email = st.session_state.get("email") or st.session_state.get("user_email") or ""
    ok, msg = _ok_msg(do_request_fn(
        rid,
        supervisor_name=sup_name,
        supervisor_email=sup_email, 
        reason=remark
    ))
    if ok:
        st.session_state.setdefault("sv_dismissed", set()).add(rid)
        bump_data_version()
        st.toast(f"✅ {success_label}")
        st.success(msg or success_label)
        st.rerun()
    else:
        st.error(msg or f"{success_label} failed.")


def _staff_display(row: pd.Series) -> str:
    """Return a readable staff label, preferring attachment hint when name is numeric/missing."""
    name = row.get("staff_name")
    att  = (row.get("attachment_name") or "").strip()

    def _is_numericish(x) -> bool:
        return (isinstance(x, (int, float)) and pd.notna(x)) or (isinstance(x, str) and x.strip().isdigit())

    # 1) If we have a non-numeric, non-empty string → use it
    if isinstance(name, str) and name.strip() and not _is_numericish(name):
        return name.strip()

    # 2) Name is missing or numeric → try to parse from attachment (e.g., "..._Staff10_...")
    if att:
        m = re.search(r'(?i)staff[_\s#-]*([0-9]+)', att)
        if m:
            try:
                return f"Staff {int(m.group(1))}"
            except Exception:
                pass

    # 3) Fall back to numeric name if present
    if _is_numericish(name):
        try:
            return f"Staff {int(float(name))}"
        except Exception:
            return f"Staff {str(name).strip()}"

    # 4) Final fallback
    return "Staff —"


def _norm_cols(df_in: pd.DataFrame) -> pd.DataFrame:
    if df_in is None or (isinstance(df_in, pd.DataFrame) and df_in.empty):
        return pd.DataFrame(columns=[
            "id","staff_name","staff_id","supervisor_name","request_type","approval_status",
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
        rid = r.get("id")                   
        # --- Staff display (prefer filename hint) ---
        raw_name = r.get("staff_name")
        att_name = (r.get("attachment_name") or "").strip()

        m = re.search(r'(?i)staff[_\s#-]*([0-9]+)', att_name)  # Staff10, staff_10, Staff-10
        if m:
            staff_display = f"Staff {int(m.group(1))}"
        elif isinstance(raw_name, str) and raw_name.strip() and not raw_name.strip().isdigit():
            staff_display = raw_name.strip()
        elif raw_name is not None:
            try:
                staff_display = f"Staff {int(float(raw_name))}"
            except Exception:
                staff_display = f"Staff {str(raw_name).strip()}"
        else:
            staff_display = "Staff —"

        title = f"{staff_display} — {str(r.get('request_type') or '—').capitalize()}"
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
                st.markdown(f"**{title}**", unsafe_allow_html=True)
                st.caption(f"Record #{rid}")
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

        rid       = r.get("id")
        att_name  = r.get("attachment_name")
        att_b64   = r.get("attachment_content")
        att_path  = r.get("attachment_path")

        # ✅ Determine if attachment exists either locally (in payload) or remotely (via API probe)
        has_local = not _is_missing(att_name) or not _is_missing(att_b64) or not _is_missing(att_path)

        has_remote = False
        if not has_local and pd.notna(rid):
            try:
                url = attachment_url(rid, inline=True)
                resp = requests.head(url, timeout=5)
                if resp.status_code == 405:
                    resp = requests.get(url, stream=True, timeout=5)
                has_remote = (resp.status_code == 200)
            except Exception as e:
                st.caption(f"Attachment probe failed: {e}")
                has_remote = False  # ✅ must be indented inside the except

        available = has_local or has_remote

        if not available:
            st.caption("No attachment uploaded.")
        else:
            # Always show a click-out link (works for any file type)
            if pd.notna(rid):
                st.markdown(
                    f"[📎 {_safe_text(att_name, 'View attachment')}]({attachment_url(rid, inline=True)})",
                    unsafe_allow_html=True
                )

            # Optional: inline preview button
            pv_key = f"att_inline_{rid if pd.notna(rid) else idx}"
            if st.button("View inline", key=pv_key, use_container_width=False):
                st.session_state["pending_preview_id"] = rid

            if st.session_state.get("pending_preview_id") == rid and pd.notna(rid):
                with st.expander(f"Attachment preview: {_safe_text(att_name, f'record_{rid}_attachment')}", expanded=True):
                    try:
                        preview_attachment_inline(rid)
                    except Exception as e:
                        st.error(f"Inline preview failed: {e}")


        if (used_h is not None) and (used_h < min_hours):
            st.warning(f"⚠️ Below minimum allowed hours ({min_hours}h). Approval not recommended.")

        st.markdown("### Remarks (optional)")
        rkey = f"sv_remark_{rid if pd.notna(rid) else idx}"
        remark = st.text_area("Add context…", key=rkey, height=84, label_visibility="collapsed", placeholder="Add a note for the staff…")

        cA, cR = st.columns([0.2, 0.2])
        sup_name = st.session_state.get("username") or st.session_state.get("user") or ""

        if cA.button("✅ Approve", key=f"approve_{rkey}"):
            _handle_action(approve_request, rid, sup_name, remark, "Approved")

        if cR.button("❌ Reject", key=f"reject_{rkey}"):
            _handle_action(reject_request, rid, sup_name, remark, "Rejected")

    except Exception as e:
        st.error(f"❌ Error rendering card: {e}")
        import traceback; st.code(traceback.format_exc())

# --------------------
# MAIN RENDER
# --------------------
def render(RAW: pd.DataFrame, TEAM=None):
    st.header("⏳ Pending Approvals")
    colR1, colR2 = st.columns([1, 9])
    with colR1:
        if st.button("🔄 Refresh"):
            bump_data_version()
            st.rerun()
    try:
        min_hours = float(get_admin_config_value("min_hours") or 1)
        max_staff_day = int(get_admin_config_value("max_staff_day") or 3)
        expiry_months = int(get_admin_config_value("expiry_months") or 3)
    except Exception:
        min_hours, max_staff_day, expiry_months = 1, 3, 3
    st.caption(f"🛠️ Approval rules: Minimum {min_hours}h | Max {max_staff_day} staff/day | Expiry {expiry_months} months")

    df = _norm_cols(RAW)
    if df.empty:
        st.info("No pending requests.")
        return

    status_lower = df["approval_status"].fillna("").astype(str).str.lower()
    df = df[status_lower.eq("pending")]
    if df.empty:
        st.success("No pending requests.")
        return

    # hide cards dismissed after an action
    dismissed = st.session_state.setdefault("sv_dismissed", set())
    if "id" in df.columns:
        df = df[~df["id"].isin(dismissed)]
    if df.empty:
        st.success("No pending requests.")
        return

    typ_lower = df["request_type"].fillna("").astype(str).str.lower()
    df_apply  = df[typ_lower.str.contains("apply",  na=False)]
    df_record = df[typ_lower.str.contains("record", na=False)]

    with st.expander(f" Apply for Time Off ({len(df_apply)})", expanded=True):
        if df_apply.empty:
            st.caption("No pending applications.")
        else:
            for i, (_, row) in enumerate(df_apply.iterrows()):
                _card(row, i, min_hours=min_hours)

    with st.expander(f" Record Extra Work ({len(df_record)})", expanded=True):
        if df_record.empty:
            st.caption("No pending records.")
        else:
            for i, (_, row) in enumerate(df_record.iterrows()):
                _card(row, i + 10_000, min_hours=min_hours)
