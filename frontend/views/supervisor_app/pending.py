# pending.py 
import pandas as pd
import streamlit as st
from datetime import datetime

from helpers import (
    api_post,
    fmt1, fmt_date,
    fetch_attachment,
    to_abs_url,
)

NEAR_EXPIRY_DAYS = 3   # Expiry within ≤ N days
NEAR_START_DAYS  = 3   # From date within ≤ N days


def _approve(record_id: int | str, supervisor: str, remark: str = ""):
    return api_post(f"/api/supervisor/approve/{record_id}", {
        "supervisor_name": supervisor,
        "reason": remark
    })

def _reject(record_id: int | str, supervisor: str, remark: str = ""):
    return api_post(f"/api/supervisor/reject/{record_id}", {
        "supervisor_name": supervisor,
        "reason": remark
    })

def _days_until(ts) -> int | None:
    """Positive=days in future, 0=today, negative=past."""
    if pd.isna(ts):
        return None
    ts = pd.to_datetime(ts, errors="coerce")
    if pd.isna(ts):
        return None
    today = pd.Timestamp.today().normalize()
    return (ts.normalize() - today).days


def render(RAW: pd.DataFrame):
    st.header("⏳ Pending Time-Off Applications")

    if "remarks" not in st.session_state:
        st.session_state["remarks"] = {}

    base = RAW.copy()

    pending_df = base[base["status"].astype(str).str.lower().eq("pending")].copy()

    pending_df["Created_ts"] = pd.to_datetime(pending_df.get("Created"), errors="coerce")
    pending_df["From_ts"]    = pd.to_datetime(pending_df.get("From"),    errors="coerce")
    pending_df["To_ts"]      = pd.to_datetime(pending_df.get("To"),      errors="coerce")
    pending_df["Expiry_ts"]  = pd.to_datetime(pending_df.get("Expiry"),  errors="coerce")

    sort_cols = ["Created_ts"] + (["Req ID"] if "Req ID" in pending_df.columns else [])
    pending_df = pending_df.sort_values(sort_cols, ascending=True)

    if pending_df.empty:
        st.success("No pending applications.")
        return

    pending_df["days_to_expiry"] = pending_df["Expiry_ts"].apply(_days_until)
    pending_df["days_to_start"]  = pending_df["From_ts"].apply(_days_until)

    near_expiry_mask = pending_df["days_to_expiry"].notna() & (pending_df["days_to_expiry"] <= NEAR_EXPIRY_DAYS)
    near_expiry_cnt = int(near_expiry_mask.sum())

    near_start_mask = pending_df["days_to_start"].notna() & (pending_df["days_to_start"] <= NEAR_START_DAYS)
    near_start_cnt = int(near_start_mask.sum())
    badges = []
    if near_expiry_cnt:
        badges.append(f"⚠️ {near_expiry_cnt} nearing expiry (≤ {NEAR_EXPIRY_DAYS}d)")
    if near_start_cnt:
        badges.append(f"⏰ {near_start_cnt} starting soon (≤ {NEAR_START_DAYS}d)")
    if badges:
        st.caption(" | ".join(badges))
        
    if not RAW.empty and "Created" in RAW.columns:
        aged_mask = RAW["status"].astype(str).str.lower().eq("pending") & (
            pd.to_datetime(RAW["Created"], errors="coerce").dt.date
            <= (pd.Timestamp.today().date() - pd.Timedelta(days=3))
        )
        aged_count = int(aged_mask.sum())
        if aged_count:
            st.warning(f"{aged_count} pending request(s) are > 3 days old.")

    for _, row in pending_df.iterrows():
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 1, 1])

            rid = row.get("Req ID")
            staff_name = row.get("Employee", "")
            desc = row.get("Leave Description") or row.get("Type") or "Time Off"

            dte = row.get("days_to_expiry")
            dts = row.get("days_to_start")
            status_notes = []

            # Only warn if it's still in the future (>=0)
            if dte is not None and 0 <= dte <= NEAR_EXPIRY_DAYS:
                status_notes.append(f"⚠️ Expiry in {dte} day(s)")

            if dts is not None and 0 <= dts <= NEAR_START_DAYS:
                status_notes.append(f"⏰ Starts in {dts} day(s)")


            near_line = " · ".join(status_notes) if status_notes else ""
            if near_line:
                st.warning(near_line)

            with c1:
                st.markdown(f"**{staff_name} — {desc}**")

                reason = row.get("Leave Description") or row.get("leave_description")
                if reason:
                    st.caption(f"📝 Reason: {reason}")

                st.caption(
                    f"Type: {row.get('Type','')} | From {fmt_date(row.get('From'))} to {fmt_date(row.get('To'))} | "
                    f"Created: {fmt_date(row.get('Created'))} | Expiry: {fmt_date(row.get('Expiry'))}"
                )

                if near_line:
                    st.warning(near_line)

                att_url = None
                for k in ["attachment_url", "attachment", "file_url", "file_path", "document_url"]:
                    if k in row and row.get(k):
                        att_url = to_abs_url(row.get(k))
                        break

                if att_url:
                    dl_l, dl_r = st.columns([4, 1])
                    with dl_l:
                        st.caption(f"📎 Attachment: {att_url}")
                        st.link_button("Open attachment", att_url, use_container_width=True, key=f"open_{rid}")
                    with dl_r:
                        try:
                            data, fname, mime = fetch_attachment(att_url)
                            st.download_button("Download", data=data, file_name=fname, mime=mime, key=f"dl_{rid}")
                        except Exception:
                            st.caption("⚠️ Unable to fetch attachment")
                else:
                    st.caption("📎 No attachment")

                default_txt = st.session_state["remarks"].get(rid, "")
                txt = st.text_area("Remarks (optional)", value=default_txt, key=f"remark_{rid}", placeholder="Add context…")
                st.session_state["remarks"][rid] = txt

            req_type = (row.get("Type") or "").lower()
            if "apply" in req_type:
                with c2: st.metric("Used (h)", fmt1(row.get("Used (h)")))
                with c3: st.metric("Earned (h)", "—")
            elif "record" in req_type:
                with c2: st.metric("Used (h)", "—")
                with c3: st.metric("Earned (h)", fmt1(row.get("Earned (h)")))
            else:
                with c2: st.metric("Used (h)", fmt1(row.get("Used (h)")))
                with c3: st.metric("Earned (h)", fmt1(row.get("Earned (h)")))

            btnL, btnR, _ = st.columns([2, 2, 6])
            sup = st.session_state.get("username") or ""
            with btnL:
                if st.button("✅ Approve", key=f"approve_{rid}"):
                    res = _approve(rid, sup, st.session_state["remarks"].get(rid, ""))
                    if res is not None:
                        st.toast(f"Approved request {rid}")
                        st.rerun()
            with btnR:
                if st.button("❌ Reject", key=f"reject_{rid}"):
                    res = _reject(rid, sup, st.session_state["remarks"].get(rid, ""))
                    if res is not None:
                        st.toast(f"Rejected request {rid}")
                        st.rerun()

