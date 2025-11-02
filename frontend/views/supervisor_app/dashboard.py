# ==================================================
# Supervisor Dashboard
# ==================================================
from __future__ import annotations
import pandas as pd
import streamlit as st
from helpers import fmt_pct, fmt_date, get_admin_config_value

# --- Settings from Admin Config (robust to None/single-value) ---
_cfg = get_admin_config_value() or {}
try:
    EXPIRY_MONTHS = int(_cfg.get("expiry_months", 3))
    NEAR_EXPIRY_DAYS = int(_cfg.get("notify_days", 14))
except Exception:
    EXPIRY_MONTHS, NEAR_EXPIRY_DAYS = 3, 14

PENDING_AGE_DAYS = 1  # change if needed

# ---------- helpers ----------
def _to_dt(s): return pd.to_datetime(s, errors="coerce")
def _lower(x): return str(x).strip().lower() if x is not None else ""

def _mk_list(df: pd.DataFrame) -> str:
    lines = []
    for _, r in df.head(10).iterrows():
        rid = r.get("Req ID", r.get("request_id", r.get("id", "—")))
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
    st.session_state["sv_main_view"] = "⏳ Pending Approvals"

def _as_rows(data):
    """Return a list[dict] regardless of whether data is list/df/dict/None."""
    if data is None:
        return []
    if isinstance(data, list):
        return [r if isinstance(r, dict) else {"_": r} for r in data]
    if isinstance(data, pd.DataFrame):
        return data.to_dict(orient="records")
    if isinstance(data, dict):
        rows = data.get("data") or data.get("rows")
        if isinstance(rows, list):
            return rows
        return [data]
    return []

def _pick_rid_key(rows):
    """Choose the identifier column name present in rows."""
    candidates = ("request_id", "id", "Req ID", "rid")
    if not rows:
        return None
    for c in candidates:
        if any(isinstance(r, dict) and c in r for r in rows):
            return c
    return None

# ---------- main render ----------
def render_supervisor_dashboard(RAW, TEAM=None):
    st.header("📊 Dashboard Overview")

    # Normalize RAW -> rows -> DataFrame
    rows = _as_rows(RAW)
    if not rows:
        st.info("No records yet.")
        return
    df = pd.DataFrame(rows).copy()

    # Canonical columns (create if missing)
    # status / type / employee / created / expiry / earned / used
    status_col = "approval_status" if "approval_status" in df.columns else ("status" if "status" in df.columns else None)
    if status_col is None:
        df["status"] = ""
    else:
        df["status"] = df[status_col].astype(str)

    type_col = "request_type" if "request_type" in df.columns else ("Type" if "Type" in df.columns else None)
    df["Type"] = df[type_col] if type_col else ""

    emp_col = "staff_name" if "staff_name" in df.columns else ("Employee" if "Employee" in df.columns else None)
    df["Employee"] = df[emp_col] if emp_col else ""

    created_col = "created_date" if "created_date" in df.columns else ("Created" if "Created" in df.columns else None)
    df["Created"] = _to_dt(df[created_col]) if created_col else pd.NaT

    expiry_col = "expiry_date" if "expiry_date" in df.columns else ("Expiry" if "Expiry" in df.columns else None)
    df["Expiry"] = _to_dt(df[expiry_col]) if expiry_col else pd.NaT

    df["Earned (h)"] = pd.to_numeric(
        df["hours_earned"] if "hours_earned" in df.columns else df.get("Earned (h)", 0), errors="coerce"
    ).fillna(0)
    df["Used (h)"] = pd.to_numeric(
        df["hours_to_clear"] if "hours_to_clear" in df.columns else df.get("Used (h)", 0), errors="coerce"
    ).fillna(0)

    lower = df["status"].str.lower()

    # ---- Pending count = unique request IDs with status "pending"
    rid_key = _pick_rid_key(rows)
    if rid_key:
        pending_ids = {
            r[rid_key]
            for r in rows
            if isinstance(r, dict) and _lower(r.get("approval_status", r.get("status"))) == "pending" and rid_key in r
        }
        dismissed = st.session_state.get("sv_dismissed", set())
        pending_cnt = len(pending_ids - dismissed)
    else:
        # fallback (row-level)
        pending_cnt = int((lower == "pending").sum())

    # You can leave approved/rejected as row-level or also unique; keeping row-level is fine for totals
    approved_cnt = int((lower == "approved").sum())
    rejected_cnt = int((lower.isin(["rejected", "auto rejected"])).sum())

    # utilization based on approved “record time off” vs approved “apply for time off”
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
            f"""
            <div style="
                background: linear-gradient(90deg, #c2f0c2, #a0e7a0);
                border-radius: 10px;
                padding: 16px;
                color: #1b4332;
                box-shadow: 0 2px 6px rgba(0,0,0,0.1);
            ">
                📄 You currently have <b>{pending_cnt} pending requests</b> to review.
            </div>
            """,
            unsafe_allow_html=True
        )

    now = pd.Timestamp.today().normalize()

    # ---- Aged pending by unique request (earliest Created per request)
    if rid_key:
        df_pending = df[lower == "pending"].copy()
        if "Created" in df_pending.columns:
            # choose earliest Created timestamp per request
            grp = df_pending.groupby(rid_key, as_index=False, dropna=False)["Created"].min().rename(columns={"Created":"_first_created"})
            dfp = df_pending.merge(grp, on=rid_key, how="left")
            aged_pending = dfp[(dfp["_first_created"].notna()) & (dfp["_first_created"] <= (now - pd.Timedelta(days=PENDING_AGE_DAYS)))]

            # one row per request id (earliest)
            aged_ids = aged_pending.drop_duplicates(subset=[rid_key])[[rid_key, "Employee", "Type", "Expiry"]].copy()
            aged_ids = aged_ids.rename(columns={rid_key: "Req ID"})
        else:
            aged_ids = pd.DataFrame(columns=["Req ID", "Employee", "Type", "Expiry"])
    else:
        # fallback: row-level (may overcount)
        aged_ids = df[
            (lower == "pending") &
            (df["Created"].notna()) &
            (df["Created"] <= (now - pd.Timedelta(days=PENDING_AGE_DAYS)))
        ][["Employee","Type","Expiry"]].copy()
        aged_ids.insert(0, "Req ID", "—")

    # Card 2 – aged pending (warning)
    if not aged_ids.empty:
        st.markdown(
            f"""
            <div style="
                background:#fff4e6;       /* Light orange/yellow background */
                border:1px solid #ffc107; /* Border color */
                border-radius:8px;
                padding:14px 16px;
                margin-top:12px;
                color:#663c00;            /* Text color */
                font-weight:500;
            ">
                ⏳ <b>{len(aged_ids)}</b> request(s) pending for over <b>{PENDING_AGE_DAYS} days</b>.
            </div>
            """,
            unsafe_allow_html=True
        )
        st.markdown(_mk_list(aged_ids))
        st.button("Review in Pending Approvals", key="go_pending_btn", on_click=_goto_pending)
    else:
        st.write("")

def render(RAW=None, TEAM=None):
    return render_supervisor_dashboard(RAW, TEAM)
