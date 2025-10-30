# ==================================================
# Supervisor Dashboard — streamlined overview with jump-to-pending buttons
# ==================================================
import pandas as pd
import streamlit as st
from datetime import timedelta
from helpers import fmt_pct, fmt_date

# ---------- thresholds ----------
PENDING_AGE_DAYS = 3      # notify if pending > 3 days
NEAR_EXPIRY_DAYS = 7      # notify if expiry ≤ 7 days
CANCEL_LOOKBACK_DAYS = 7  # show recently cancelled (≤7 days)


# ---------- helper functions ----------
def _to_dt(s):
    return pd.to_datetime(s, errors="coerce")


def _mk_list(df):
    """Render a compact bullet list for up to 10 notification items."""
    lines = []
    for _, r in df.head(10).iterrows():
        rid = r.get("Req ID", r.get("id", "—"))
        emp = r.get("Employee", r.get("staff_name", ""))
        typ = r.get("Type", r.get("request_type", ""))
        frm, to, exp = fmt_date(r.get("From")), fmt_date(r.get("To")), fmt_date(r.get("Expiry"))
        parts = []
        if frm or to:
            parts.append(f"{frm} → {to}")
        if exp:
            parts.append(f"expiry: {exp}")
        detail = " · ".join(parts)
        lines.append(f"- **#{rid}** — {emp} · {typ}" + (f" · {detail}" if detail else ""))
    return "\n".join(lines)


def _jump_to_pending():
    """Switch Streamlit view to Pending Approvals."""
    st.session_state["main_view"] = "⏳ Pending Approvals"  # must match your sidebar/tab label
    st.rerun()


# ---------- main render ----------
def render_supervisor_dashboard(RAW: pd.DataFrame, TEAM=None):
    """Main supervisor dashboard render function."""
    st.header("📊 Dashboard Overview")

    if RAW is None or RAW.empty:
        st.info("No records yet.")
        return

    df = RAW.copy()
    df["status"] = df.get("status", df.get("approval_status")).astype(str)
    df["Type"] = df.get("Type", df.get("request_type"))
    df["Employee"] = df.get("Employee", df.get("staff_name"))
    df["Created"] = _to_dt(df.get("Created", df.get("created_date")))
    df["Expiry"] = _to_dt(df.get("Expiry", df.get("expiry_date")))
    df["Earned (h)"] = pd.to_numeric(df.get("Earned (h)"), errors="coerce")
    df["Used (h)"] = pd.to_numeric(df.get("Used (h)"), errors="coerce")

    lower = df["status"].str.lower()
    pending_cnt = int((lower == "pending").sum())
    approved_cnt = int((lower == "approved").sum())
    rejected_cnt = int((lower.isin(["rejected", "auto rejected"])).sum())

    # KPI metrics
    is_record = df["Type"].astype(str).str.contains("record time off", case=False, na=False)
    is_apply = df["Type"].astype(str).str.contains("apply for time off", case=False, na=False)
    earned = float(df[is_record & (lower == "approved")]["Earned (h)"].sum(skipna=True))
    used = float(df[is_apply & (lower == "approved")]["Used (h)"].sum(skipna=True))
    util = (used / earned * 100.0) if earned > 0 else 0.0

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Pending Approvals", pending_cnt)
    c2.metric("Approved", approved_cnt)
    c3.metric("Rejected", rejected_cnt)

    exp7 = int(((df["Expiry"].notna()) &
               (df["Expiry"] <= (pd.Timestamp.today().normalize() + pd.Timedelta(days=7)))).sum())
    c4.metric("Expiring ≤ 7 days", exp7)
    c5.metric("Team Utilization", fmt_pct(util))

    # -------------------
    # Notifications
    # -------------------
    st.subheader("🔔 Notifications")
    if pending_cnt:
        st.info(f"📋 You currently have **{pending_cnt} pending requests** to review.")
    else:
        st.success("No pending requests. 🎉")

    now = pd.Timestamp.today().normalize()

    # 1️⃣ Aged Pending (>3 days)
    aged_pending = df[
        (lower == "pending") &
        (df["Created"].notna()) &
        (df["Created"] <= (now - pd.Timedelta(days=PENDING_AGE_DAYS)))
    ].sort_values("Created", ascending=True)

    # 2️⃣ Pending Nearing Expiry (≤7 days)
    pending_near_expiry = df[
        (lower == "pending") &
        (df["Expiry"].notna()) &
        (df["Expiry"] <= (now + pd.Timedelta(days=NEAR_EXPIRY_DAYS)))
    ].sort_values("Expiry", ascending=True)

    # 3️⃣ Recently Cancelled (≤7 days)
    cancelled_recent = df[
        (lower == "cancelled") &
        (df["Created"].notna()) &
        (df["Created"] >= (now - pd.Timedelta(days=CANCEL_LOOKBACK_DAYS)))
    ].sort_values("Created", ascending=False)

    any_notifs = False

    if not aged_pending.empty:
        any_notifs = True
        st.warning(f"⏳ {len(aged_pending)} request(s) pending for over {PENDING_AGE_DAYS} days.")
        st.markdown(_mk_list(aged_pending))
        st.button("Review in Pending Approvals", key="go_pending_aged", on_click=_jump_to_pending)

    if not pending_near_expiry.empty:
        any_notifs = True
        st.warning(f"⚠️ {len(pending_near_expiry)} pending request(s) expiring within {NEAR_EXPIRY_DAYS} days.")
        st.markdown(_mk_list(pending_near_expiry))
        st.button("Review in Pending Approvals", key="go_pending_expiry", on_click=_jump_to_pending)

    if not cancelled_recent.empty:
        any_notifs = True
        st.info(f"🚫 {len(cancelled_recent)} request(s) were cancelled in the past {CANCEL_LOOKBACK_DAYS} days.")
        st.markdown(_mk_list(cancelled_recent))
        st.button("Open Pending Approvals", key="go_pending_cancelled", on_click=_jump_to_pending)

    if not any_notifs:
        st.success("✅ No outstanding notifications.")


def render(RAW=None, TEAM=None):
    """Alias used by combined.py or supervisor_app.app."""
    return render_supervisor_dashboard(RAW, TEAM)
