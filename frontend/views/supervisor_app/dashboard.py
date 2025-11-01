# ==================================================
# Supervisor Dashboard
# ==================================================
from __future__ import annotations
import pandas as pd
import streamlit as st
from helpers import fmt_pct, fmt_date, get_admin_config_value

# --- Settings from Admin Config ---
_cfg = get_admin_config_value()  # expects ints
EXPIRY_MONTHS     = int(_cfg["expiry_months"])
NEAR_EXPIRY_DAYS  = int(_cfg["notify_days"])
PENDING_AGE_DAYS  = 1  # your screenshot shows “over 1 days”; change if needed

# ---------- helpers ----------
def _to_dt(s): return pd.to_datetime(s, errors="coerce")

def _mk_list(df: pd.DataFrame) -> str:
    lines = []
    for _, r in df.head(10).iterrows():
        rid = r.get("Req ID", r.get("id", "—"))
        emp = r.get("Employee", r.get("staff_name", ""))
        typ = r.get("Type", r.get("request_type", ""))
        frm, to, exp = fmt_date(r.get("From")), fmt_date(r.get("To")), fmt_date(r.get("Expiry"))
        parts = []
        if frm or to: parts.append(f"{frm} → {to}")
        if exp:      parts.append(f"expiry: {exp}")
        detail = " · ".join([p for p in parts if p and p != "—"])
        lines.append(f"- **#{rid}** — {emp} · {typ}" + (f" · {detail}" if detail else ""))
    return "\n".join(lines)

def _goto_pending():
    st.session_state["nav_intent"] = "pending"

# ---------- main render ----------
def render_supervisor_dashboard(RAW: pd.DataFrame, TEAM=None):
    st.header("📊 Dashboard Overview")

    if RAW is None or RAW.empty:
        st.info("No records yet.")
        return

    df = RAW.copy()
    # normalize columns we use
    df["status"]     = df.get("status", df.get("approval_status")).astype(str)
    df["Type"]       = df.get("Type", df.get("request_type"))
    df["Employee"]   = df.get("Employee", df.get("staff_name"))
    df["Created"]    = _to_dt(df.get("Created", df.get("created_date")))
    df["Expiry"]     = _to_dt(df.get("Expiry",  df.get("expiry_date")))
    df["Earned (h)"] = pd.to_numeric(df.get("Earned (h)", df.get("hours_earned")), errors="coerce").fillna(0)
    df["Used (h)"]   = pd.to_numeric(df.get("Used (h)",   df.get("hours_to_clear")), errors="coerce").fillna(0)

    lower = df["status"].str.lower()
    pending_cnt  = int((lower == "pending").sum())
    approved_cnt = int((lower == "approved").sum())
    rejected_cnt = int((lower.isin(["rejected", "auto rejected"])).sum())

    # utilization based on approved “record time off” (earned) vs approved “apply” (used)
    is_record = df["Type"].astype(str).str.contains("record time off", case=False, na=False)
    is_apply  = df["Type"].astype(str).str.contains("apply for time off",  case=False, na=False)
    earned = float(df[is_record & (lower == "approved")]["Earned (h)"].sum(skipna=True))
    used   = float(df[is_apply  & (lower == "approved")]["Used (h)"].sum(skipna=True))
    util   = (used / earned * 100.0) if earned > 0 else 0.0

    exp7 = int(((df["Expiry"].notna()) &
                (df["Expiry"] <= (pd.Timestamp.today().normalize() + pd.Timedelta(days=7)))).sum())

    # ---------- KPIs ----------
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Pending Approvals", pending_cnt)
    c2.metric("Approved",          approved_cnt)
    c3.metric("Rejected",          rejected_cnt)
    c4.metric("Expiring ≤ 7 days", exp7)
    c5.metric("Team Utilization",  fmt_pct(util))
    st.caption(f"⚙️ System policy: Expiry {EXPIRY_MONTHS} months · Notify {NEAR_EXPIRY_DAYS} days before expiry")

    # ---------- Notifications ----------
    st.subheader("🔔 Notifications")

    # Card 1 – current pending count (info)
    with st.container():
        st.markdown(
            f"""<div style="background:#e8f1ff;border-radius:8px;padding:14px 16px;">
            📄 You currently have <b>{pending_cnt} pending requests</b> to review.
            </div>""",
            unsafe_allow_html=True
        )

    now = pd.Timestamp.today().normalize()

    # aged pending (> PENDING_AGE_DAYS)
    aged_pending = df[
        (lower == "pending") &
        (df["Created"].notna()) &
        (df["Created"] <= (now - pd.Timedelta(days=PENDING_AGE_DAYS)))
    ].sort_values("Created", ascending=True)

    # Card 2 – aged pending (warning)
    if not aged_pending.empty:
        st.markdown(
            f"""<div style="background:#fffbe6;border:1px solid #f5e3a3;border-radius:8px;padding:14px 16px;margin-top:12px;">
            ⏳ <b>{len(aged_pending)}</b> request(s) pending for over <b>{PENDING_AGE_DAYS} days</b>.
            </div>""",
            unsafe_allow_html=True
        )
        st.markdown(_mk_list(aged_pending))
        st.button("Review in Pending Approvals", key="go_pending_btn", on_click=_goto_pending)
    else:
        # still show a little space so layout matches your screenshot
        st.write("")

def render(RAW=None, TEAM=None):
    return render_supervisor_dashboard(RAW, TEAM)
