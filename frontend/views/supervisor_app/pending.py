# pending.py — Pending Approvals tab
from __future__ import annotations
import pandas as pd
import streamlit as st

from helpers import (
    api_post,            
    fmt1, fmt_date,
    fetch_attachment,
    to_abs_url,
)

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

def render(RAW: pd.DataFrame):
    st.header("⏳ Pending Time-Off Applications")

    if "remarks" not in st.session_state:
        st.session_state["remarks"] = {}

    base = RAW.copy()
    pending_df = base[base["status"].astype(str).str.lower().eq("pending")].copy()

    if "Expiry" in pending_df.columns:
        pending_df["Expiry_ts"] = pd.to_datetime(pending_df["Expiry"], errors="coerce")
        pending_df = pending_df.sort_values(["Expiry_ts", "Created"], ascending=[True, False])

    if pending_df.empty:
        st.success("No pending applications.")
        return

    for _, row in pending_df.iterrows():
        with st.container(border=True):
            c1, c2, c3 = st.columns([3, 1, 1])

            rid = row.get("Req ID")
            staff_name = row.get("Employee", "")
            desc = row.get("Leave Description") or row.get("Type") or "Time Off"

            with c1:
                st.markdown(f"**{staff_name} — {desc}**")
                st.caption(
                    f"Type: {row.get('Type','')} | From {fmt_date(row.get('From'))} to {fmt_date(row.get('To'))} | "
                    f"Created: {fmt_date(row.get('Created'))} | Expiry: {fmt_date(row.get('Expiry'))}"
                )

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

    st.markdown("---")
    if not RAW.empty and "Created" in RAW.columns:
        old_pending = RAW[
            RAW["status"].astype(str).str.lower().eq("pending") &
            (pd.to_datetime(RAW["Created"], errors="coerce").dt.date <= (pd.Timestamp.today().date() - pd.Timedelta(days=3)))
        ]
        if not old_pending.empty:
            st.warning(f"{len(old_pending)} pending requests are > 3 days old.")
        else:
            st.info("No aged pending requests.")
