# supervisor_view.py — Supervisor Portal (Streamlit) wired to Flask JSON API
from __future__ import annotations
import streamlit as st
import pandas as pd
import numpy as np
import requests
from datetime import datetime, timedelta, date
from calendar import monthrange
from urllib.parse import urlparse
import re

# =========================================
# Page config
# =========================================
st.set_page_config(
    page_title="UCI — Supervisor Portal",
    page_icon="🗂️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# =========================================
# Session init
# =========================================
def _ss(k, v):
    if k not in st.session_state:
        st.session_state[k] = v
    return st.session_state[k]

_ss("backend_url", "http://localhost:8000")
_ss("http_session", None)
_ss("logged_in", False)
_ss("username", None)
_ss("role", None)
_ss("main_view", "📊 Dashboard")
_ss("remarks", {})
_ss("month_selected_day", None)
_ss("cal_mode", "Month")
_ss("cal_ref", date.today())

def _http() -> requests.Session:
    if st.session_state.http_session is None:
        s = requests.Session()
        s.headers.update({"Accept": "application/json"})
        st.session_state.http_session = s
    return st.session_state.http_session

def _is_json(resp: requests.Response) -> bool:
    return "application/json" in (resp.headers.get("Content-Type","").lower())

def _peek(resp: requests.Response, n=160) -> str:
    try:
        return resp.text[:n]
    except Exception:
        return ""

# =========================================
# API helpers (frontend only)
# =========================================
def api_get(path: str, params: dict | None = None):
    base = st.session_state.backend_url.rstrip("/")
    try:
        r = _http().get(f"{base}{path}", params=params or {}, timeout=12, allow_redirects=False)
        if r.status_code in (301,302,303,307,308):
            st.error(f"GET {path} redirected — not authenticated.")
            return None
        r.raise_for_status()
        if not _is_json(r):
            st.error(f"GET {path} returned non-JSON ({r.headers.get('Content-Type')}). First bytes:\n{_peek(r)}")
            return None
        t = (r.text or "").strip()
        return {} if not t else r.json()
    except requests.RequestException as e:
        st.error(f"API GET {path} failed: {e}")
        return None
    except ValueError as e:
        st.error(f"API GET {path} JSON parse failed: {e}\n{_peek(r)}")
        return None

def api_post(path: str, json_body: dict | None = None):
    base = st.session_state.backend_url.rstrip("/")
    try:
        r = _http().post(f"{base}{path}", json=json_body or {}, timeout=12, allow_redirects=False)
        if r.status_code in (301,302,303,307,308):
            st.error(f"POST {path} redirected — not authenticated.")
            return None
        r.raise_for_status()
        if not _is_json(r):
            st.error(f"POST {path} returned non-JSON ({r.headers.get('Content-Type')}). First bytes:\n{_peek(r)}")
            return None
        t = (r.text or "").strip()
        return {} if not t else r.json()
    except requests.RequestException as e:
        st.error(f"API POST {path} failed: {e}")
        return None
    except ValueError as e:
        st.error(f"API POST {path} JSON parse failed: {e}\n{_peek(r)}")
        return None

def api_login(username: str, password: str):
    base = st.session_state.backend_url.rstrip("/")
    try:
        r = _http().post(
            f"{base}/login",
            data={"username": username, "password": password},
            timeout=12,
            allow_redirects=False
        )
        if r.status_code not in (200,302):
            return False, f"Login failed (HTTP {r.status_code}). {_peek(r)}"
        # finalise cookie if needed
        if "session" not in _http().cookies.get_dict():
            _http().get(f"{base}/", timeout=10)
        if "session" in _http().cookies.get_dict():
            st.session_state.logged_in = True
            st.session_state.username = username
            st.session_state.role = "supervisor"  # this app is the supervisor portal
            return True, "Login successful."
        return False, "Login did not return a session cookie."
    except Exception as e:
        return False, f"Login error: {e}"

def api_logout():
    base = st.session_state.backend_url.rstrip("/")
    try:
        _http().post(f"{base}/logout", timeout=6)
    except Exception:
        pass
    finally:
        # reset session to clear cookies
        st.session_state.http_session = None
        st.session_state.logged_in = False
        st.session_state.username = None
        st.session_state.role = None

# =========================================
# Normalization
# =========================================
def normalize_records(rows) -> pd.DataFrame:
    """Standardize backend rows to UI schema."""
    if not isinstance(rows, list) or not rows:
        return pd.DataFrame(columns=[
            "Req ID","Employee","Supervisor","Type","status","Created","From","To","Expiry",
            "Earned (h)","Used (h)","Leave Description","attachment_url"
        ])
    df = pd.DataFrame(rows).copy()
    rename = {
        "id":"Req ID",
        "staff_name":"Employee",
        "supervisor_name":"Supervisor",
        "request_type":"Type",
        "approval_status":"status",
        "created_date":"Created",
        "start_date":"From",
        "end_date":"To",
        "expiry_date":"Expiry",
        "hours_earned":"Earned (h)",
        "hours_to_clear":"Used (h)",
        "hours_to_clear_num":"Used (h)",
    }
    df = df.rename(columns=rename)
    # coerce types
    for c in ["Created","From","To","Expiry"]:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    for c in ["Earned (h)","Used (h)"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    # ensure all present
    for c in ["Req ID","Employee","Supervisor","Type","status","Created","From","To","Expiry","Earned (h)","Used (h)","Leave Description","attachment_url"]:
        if c not in df.columns:
            df[c] = None
    return df

# =========================================
# Small UI helpers
# =========================================
def fmt1(v):
    try:
        if v is None: return "—"
        if isinstance(v, str) and not v.strip(): return "—"
        if isinstance(v, (float,int)) and pd.isna(v): return "—"
        v = float(v)
        if pd.isna(v): return "—"
        return f"{v:.1f}"
    except Exception:
        return "—"

def fmt_pct(v):
    try:
        if v is None: return "—"
        v = float(v)
        if pd.isna(v): return "—"
        return f"{v:.1f}%"
    except Exception:
        return "—"

def fmt_date(dt):
    try:
        if pd.isna(dt): return "—"
        return (dt.date() if hasattr(dt, "date") else dt).isoformat()
    except Exception:
        return "—"

def df_filter_ui(df: pd.DataFrame, key_prefix: str = "") -> pd.DataFrame:
    with st.container():
        top = st.columns([2,1,1,1,1,1])
        q = top[0].text_input("Search", key=f"{key_prefix}_q", placeholder="Search any text…").strip()
        f_status = top[1].multiselect("Status", sorted(df.get("status", pd.Series([],dtype=str)).dropna().astype(str).unique()), key=f"{key_prefix}_s")
        f_type   = top[2].multiselect("Type",   sorted(df.get("Type",   pd.Series([],dtype=str)).dropna().astype(str).unique()), key=f"{key_prefix}_t")
        f_emp    = top[3].multiselect("Employee", sorted(df.get("Employee", pd.Series([],dtype=str)).dropna().astype(str).unique()), key=f"{key_prefix}_e")
        f_from   = top[4].date_input("From ≥", value=None, key=f"{key_prefix}_from")
        f_to     = top[5].date_input("To ≤", value=None, key=f"{key_prefix}_to")
    out = df.copy()
    if q:
        mask = pd.Series(False, index=out.index)
        for c in out.columns:
            mask |= out[c].astype(str).str.contains(q, case=False, na=False)
        out = out[mask]
    if "status" in out.columns and len(f_status): out = out[out["status"].astype(str).isin(f_status)]
    if "Type" in out.columns and len(f_type):   out = out[out["Type"].astype(str).isin(f_type)]
    if "Employee" in out.columns and len(f_emp):    out = out[out["Employee"].astype(str).isin(f_emp)]
    if f_from and "From" in out.columns: out = out[pd.to_datetime(out["From"]).dt.date >= f_from]
    if f_to and "To" in out.columns:     out = out[pd.to_datetime(out["To"]).dt.date   <= f_to]
    return out

# calendar helpers
def build_events(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=list(df.columns)+["Day"] if df is not None else ["Day"])
    d = df.copy()
    d["From"] = pd.to_datetime(d["From"], errors="coerce").dt.date
    d["To"]   = pd.to_datetime(d["To"], errors="coerce").dt.date
    rows = []
    for _, r in d.iterrows():
        if pd.isna(r["From"]) or pd.isna(r["To"]): 
            continue
        for dd in pd.date_range(r["From"], r["To"], freq="D"):
            rr = r.to_dict(); rr["Day"] = dd.date(); rows.append(rr)
    return pd.DataFrame(rows) if rows else pd.DataFrame(columns=list(d.columns)+["Day"])

def month_grid(start_date: date, end_date: date, events_df: pd.DataFrame):
    by_day = {}
    if events_df is not None and not events_df.empty:
        for d, g in events_df.groupby("Day"):
            chips = [f"• {r['Employee']} ({r['Type']})" for _, r in g.iterrows()]
            by_day[d] = chips
    days = list(pd.date_range(start_date, end_date, freq="D").date)
    cells, week = [], []
    for d in days:
        items = by_day.get(d, [])
        week.append({"day": d, "items": items, "more": max(0, len(items)-3)})
        if len(week)==7: cells.append(week); week=[]
    if week:
        while len(week)<7: week.append({"day":None, "items":[], "more":0})
        cells.append(week)
    return cells

def fetch_attachment(att_url: str):
    """
    Download an attachment using the same requests session (carries Flask session cookie).
    Returns (bytes, filename, content_type).
    """
    base = st.session_state.backend_url.rstrip("/")
    # Accept absolute or relative URLs
    if str(att_url).startswith("http://") or str(att_url).startswith("https://"):
        url = str(att_url)
    elif str(att_url).startswith("/"):
        url = base + str(att_url)
    else:
        url = f"{base}/{att_url}"

    r = _http().get(url, timeout=20)
    r.raise_for_status()
    data = r.content
    ctype = r.headers.get("Content-Type", "application/octet-stream")
    fname = urlparse(url).path.rsplit("/", 1)[-1] or "attachment"
    return data, fname, ctype

STAFF_NUM_RE = re.compile(r".*?(\d+)$")

def _staff_num(name: str) -> int:
    """Extract trailing integer from 'Staff 12' -> 12; otherwise 1e9 to push unknowns to bottom."""
    if not name:
        return 10**9
    m = STAFF_NUM_RE.match(str(name).strip())
    return int(m.group(1)) if m else 10**9

def compute_personal_balance_from_raw(raw_df: pd.DataFrame, person: str) -> dict:
    """Compute a single staff’s earned/used/available from raw fullview rows."""
    if raw_df is None or raw_df.empty or not person:
        return {"earned": 0.0, "used": 0.0, "available": 0.0, "util": 0.0}

    df = raw_df.copy()
    df["Employee"] = df.get("Employee", df.get("staff_name"))
    df["Type"] = df.get("Type", df.get("request_type"))
    df["status"] = df.get("status", df.get("approval_status"))
    df["Earned (h)"] = pd.to_numeric(df.get("Earned (h)", df.get("hours_earned")), errors="coerce")
    df["Used (h)"] = pd.to_numeric(df.get("Used (h)", df.get("hours_to_clear")), errors="coerce")

    mine = df[df["Employee"].astype(str).str.lower() == str(person).lower()]
    if mine.empty:
        return {"earned": 0.0, "used": 0.0, "available": 0.0, "util": 0.0}

    lower_status = mine["status"].astype(str).str.lower()
    is_record = mine["Type"].astype(str).str.contains("record time off", case=False, na=False)
    is_apply  = mine["Type"].astype(str).str.contains("apply for time off", case=False, na=False)

    earned = float(mine[is_record & (lower_status == "approved")]["Earned (h)"].fillna(0).sum())
    used   = float(mine[is_apply  & (lower_status == "approved")]["Used (h)"].fillna(0).sum())
    avail  = max(0.0, earned - used)
    util   = (used / earned * 100.0) if earned > 0 else 0.0
    return {"earned": earned, "used": used, "available": avail, "util": util}

def compute_team_balances_from_raw(raw_df: pd.DataFrame, supervisor_name: str) -> pd.DataFrame:
    """Per-staff table for the supervisor's team using fullview, sorted by staff # ascending."""
    if raw_df is None or raw_df.empty or not supervisor_name:
        return pd.DataFrame(columns=["Name","Earned Hours","Used Hours","Cleared Hours","Available Hours","Utilization %"])

    df = raw_df.copy()
    # harmonize columns
    df["Supervisor"] = df.get("Supervisor", df.get("supervisor_name"))
    df["Employee"]   = df.get("Employee", df.get("staff_name"))
    df["Type"]       = df.get("Type", df.get("request_type"))
    df["status"]     = df.get("status", df.get("approval_status"))
    df["Earned (h)"] = pd.to_numeric(df.get("Earned (h)", df.get("hours_earned")), errors="coerce")
    df["Used (h)"]   = pd.to_numeric(df.get("Used (h)",   df.get("hours_to_clear")), errors="coerce")

    team = df[df["Supervisor"].astype(str).str.lower() == str(supervisor_name).lower()].copy()
    if team.empty:
        return pd.DataFrame(columns=["Name","Earned Hours","Used Hours","Cleared Hours","Available Hours","Utilization %"])

    team["is_record"] = team["Type"].astype(str).str.contains("record time off", case=False, na=False)
    team["is_apply"]  = team["Type"].astype(str).str.contains("apply for time off", case=False, na=False)
    team["ok"]        = team["status"].astype(str).str.lower().eq("approved")

    earned = team[team["is_record"] & team["ok"]].groupby("Employee")["Earned (h)"].sum(min_count=1)
    used   = team[team["is_apply"]  & team["ok"]].groupby("Employee")["Used (h)"].sum(min_count=1)

    out = pd.DataFrame({"Name": earned.index.union(used.index)}).sort_values("Name")
    out["Earned Hours"] = out["Name"].map(earned).fillna(0.0).astype(float)
    out["Used Hours"]   = out["Name"].map(used).fillna(0.0).astype(float)
    out["Cleared Hours"]   = (out["Earned Hours"] - out["Used Hours"]).clip(lower=0.0)
    out["Available Hours"] = out["Cleared Hours"]
    out["Utilization %"]   = out.apply(lambda r: (r["Used Hours"]/r["Earned Hours"]*100.0) if r["Earned Hours"]>0 else 0.0, axis=1)

    # sort Staff 1, Staff 2, ... ascending
    out["_order"] = out["Name"].apply(_staff_num)
    out = out.sort_values(["_order","Name"]).drop(columns=["_order"]).reset_index(drop=True)
    return out

# =========================================
# Sidebar — Backend & Auth
# =========================================
st.sidebar.subheader("🔗 Backend & Login")
st.sidebar.text_input("Backend URL", key="backend_url")
if not st.session_state.logged_in:
    with st.sidebar.form("login_form"):
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        do = st.form_submit_button("Login")
        if do:
            ok, msg = api_login(u, p)
            if ok:
                st.sidebar.success(msg)
                st.rerun()
            else:
                st.sidebar.error(msg)
else:
    st.sidebar.success(f"Logged in as **{st.session_state.username}** (role: {st.session_state.role})")
    if st.sidebar.button("Logout"):
        api_logout()
        st.rerun()

# =========================================
# Load data (single source of truth)
# =========================================
RAW = normalize_records(api_get("/api/supervisor/fullview") or [])

# Quick approve/reject endpoints
def approve_request(record_id, supervisor_name, reason=""):
    return api_post(f"/api/supervisor/approve/{record_id}", {"supervisor_name": supervisor_name, "reason": reason})

def reject_request(record_id, supervisor_name, reason=""):
    return api_post(f"/api/supervisor/reject/{record_id}", {"supervisor_name": supervisor_name, "reason": reason})

def auto_extend_requests():
    return api_post("/api/supervisor/auto_extend", {})

def auto_reject_requests():
    return api_post("/api/supervisor/auto_reject", {})

# =========================================
# Header + nav
# =========================================
st.title("Supervisor Portal")

nav = st.segmented_control(
    "Navigate",
    ["📊 Dashboard","⏳ Pending Approvals","👥 Team Overview","📅 Calendar","📋 History","👤 My Stats"],
    key="main_view"
)

current_supervisor = st.session_state.username

# =========================================
# Dashboard
# =========================================
if nav == "📊 Dashboard":
    st.header("📊 Dashboard Overview")
    lower = RAW.get("status", pd.Series([], dtype=str)).astype(str).str.lower()
    pending_cnt  = int((lower == "pending").sum())
    approved_cnt = int((lower == "approved").sum())
    rejected_cnt = int((lower == "rejected").sum() + (lower == "auto rejected").sum())

    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("Pending Approvals", pending_cnt)
    c2.metric("Approved (All Time)", approved_cnt)
    c3.metric("Rejected (All Time)", rejected_cnt)

    # expiring ≤ 7 days (for records with Expiry present)
    exp7 = 0
    try:
        exp7 = int(((pd.to_datetime(RAW["Expiry"]) - pd.Timestamp.today().normalize()).dt.days <= 7).sum())
    except Exception:
        pass
    c4.metric("Expiring ≤ 7 days", exp7)

    # team utilisation computed from team members (approved only)
    r = RAW.copy()
    r["status_lc"] = r["status"].astype(str).str.lower()
    r["is_approved"] = r["status_lc"].eq("approved")
    r["is_record"] = r["Type"].astype(str).str.contains("record", case=False, na=False)
    r["is_apply"]  = r["Type"].astype(str).str.contains("apply",  case=False, na=False)
    r["Earned (h)"] = pd.to_numeric(r["Earned (h)"], errors="coerce")
    r["Used (h)"]   = pd.to_numeric(r["Used (h)"],   errors="coerce")
    team_earned = float(r[r["is_approved"] & r["is_record"]]["Earned (h)"].sum(skipna=True))
    team_used   = float(r[r["is_approved"] & r["is_apply"]]["Used (h)"].sum(skipna=True))
    util = (team_used/team_earned*100.0) if team_earned>0 else 0.0
    c5.metric("Team Utilization", fmt_pct(util))

    st.markdown("#### Notifications")
    if pending_cnt:
        st.info(f"📋 You have {pending_cnt} pending applications to review.")
    else:
        st.success("No pending requests. 🎉")

# =========================================
# Pending Approvals
# =========================================
elif nav == "⏳ Pending Approvals":
    st.header("⏳ Pending Time-Off Applications")

    base = RAW.copy()
    pending_df = base[base["status"].astype(str).str.lower().eq("pending")].copy()
    # sort by Expiry then Created
    if "Expiry" in pending_df.columns:
        pending_df["Expiry_ts"] = pd.to_datetime(pending_df["Expiry"], errors="coerce")
        pending_df = pending_df.sort_values(["Expiry_ts","Created"], ascending=[True, False])

    df0 = df_filter_ui(pending_df, key_prefix="pending")
    if df0.empty:
        st.success("No pending applications match your filters.")
    else:
        for _, row in df0.iterrows():
            with st.container(border=True):
                c1,c2,c3 = st.columns([3,1,1])

                rid = row.get("Req ID")  # define early

                with c1:
                    staff_name = row.get("Employee","")
                    desc = row.get("Leave Description") or row.get("Type") or "Time Off"
                    st.markdown(f"**{staff_name} — {desc}**")
                    st.caption(
                        f"Type: {row.get('Type','')} | From {fmt_date(row.get('From'))} to {fmt_date(row.get('To'))} | "
                        f"Created: {fmt_date(row.get('Created'))} | Expiry: {fmt_date(row.get('Expiry'))}"
                    )
                    # attachment
                    att = row.get("attachment_url")
                    if att:
                        dl_l, dl_r = st.columns([3,1])
                        with dl_l:
                            st.caption(f"📎 Attachment: {att}")
                        with dl_r:
                            try:
                                data, fname, mime = fetch_attachment(str(att))
                                st.download_button(
                                    "Download",
                                    data=data,
                                    file_name=fname,
                                    mime=mime,
                                    key=f"dl_{rid}"
                                )
                            except Exception as e:
                                st.caption(f"⚠️ Unable to fetch attachment: {e}")
                    else:
                        st.caption("📎 No attachment")

                    default_txt = st.session_state.remarks.get(rid, "")
                    txt = st.text_area("Remarks (optional)", value=default_txt, key=f"remark_{rid}", placeholder="Add context…")
                    st.session_state.remarks[rid] = txt

                req_type = (row.get("Type") or "").lower()
                if "apply" in req_type:
                    with c2:
                        st.metric("Used (h)", fmt1(row.get("Used (h)")))
                    with c3:
                        st.metric("Earned (h)", "—")
                elif "record" in req_type:
                    with c2:
                        st.metric("Used (h)", "—")
                    with c3:
                        st.metric("Earned (h)", fmt1(row.get("Earned (h)")))
                else:
                    with c2:
                        st.metric("Used (h)", fmt1(row.get("Used (h)")))
                    with c3:
                        st.metric("Earned (h)", fmt1(row.get("Earned (h)")))

                a,b,_,_,_ = st.columns([1,1,3,1,1])
                with a:
                    if st.button("Approve", key=f"approve_{rid}"):
                        res = approve_request(rid, current_supervisor, st.session_state.remarks.get(rid,""))
                        if res is not None:
                            st.toast(f"Approved request {rid}")
                            st.rerun()
                with b:
                    if st.button("Reject", key=f"reject_{rid}"):
                        res = reject_request(rid, current_supervisor, st.session_state.remarks.get(rid,""))
                        if res is not None:
                            st.toast(f"Rejected request {rid}")
                            st.rerun()

    st.markdown("---")
    n1, n2 = st.columns(2)
    with n1:
        st.subheader("⚠️ Attention")
        if not RAW.empty and "Created" in RAW.columns:
            old_pending = RAW[
                RAW["status"].astype(str).str.lower().eq("pending") &
                (pd.to_datetime(RAW["Created"], errors="coerce").dt.date <= (date.today() - timedelta(days=3)))
            ]
            if not old_pending.empty:
                st.warning(f"{len(old_pending)} pending requests are > 3 days old.")
            else:
                st.info("No aged pending requests.")
    with n2:
        st.subheader("🛠️ Auto Actions")
        cA, cB = st.columns(2)
        with cA:
            if st.button("Auto-Reject >7 days"):
                r = auto_reject_requests()
                if r is not None: st.success("Auto-reject executed.")
        with cB:
            if st.button("Auto-Extend Expiring +7d"):
                r = auto_extend_requests()
                if r is not None: st.success("Auto-extend executed.")

# =========================================
# Team Overview
# =========================================
elif nav == "👥 Team Overview":
    st.header("👥 Team Overview")

    st.subheader("💰 Team Balances")
    team_bal_df = compute_team_balances_from_raw(RAW, current_supervisor)

    # simple filter/search UI
    qcol, minu, mine, minc = st.columns([2,1,1,1])
    q = qcol.text_input("Search name", placeholder="e.g. Staff 7").strip()
    min_used = minu.number_input("Min Used (h)", min_value=0.0, value=0.0, step=1.0)
    min_earn = mine.number_input("Min Earned (h)", min_value=0.0, value=0.0, step=1.0)
    min_util = minc.number_input("Min Utilization %", min_value=0.0, value=0.0, step=1.0)

    df_tb = team_bal_df.copy()
    if q:
        df_tb = df_tb[df_tb["Name"].astype(str).str.contains(q, case=False, na=False)]
    if not df_tb.empty:
        df_tb = df_tb[(df_tb["Used Hours"]>=min_used) & (df_tb["Earned Hours"]>=min_earn) & (df_tb["Utilization %"]>=min_util)]
        # Ensure ascending by staff number 1,2,3...
        df_tb["_order"] = df_tb["Name"].apply(_staff_num)
        df_tb = df_tb.sort_values(["_order","Name"]).drop(columns=["_order"])
    st.dataframe(df_tb, use_container_width=True, hide_index=True)

# =========================================
# Calendar
# =========================================
elif nav == "📅 Calendar":
    st.header("📅 Calendar")
    cal_df = RAW[RAW["status"].astype(str).str.lower().isin(["pending","approved"])].copy()

    if cal_df.empty:
        st.info("No events available.")
    else:
        # Mode selector
        mode = st.radio("View", ["Month","Week","Day"], horizontal=True, key="cal_mode")

        # Navigation arrows BEFORE the date_input
        l, today_btn, r = st.columns([1,1,1])
        step = {"Month": 30, "Week": 7, "Day": 1}[st.session_state.cal_mode]
        if l.button("←"):
            st.session_state.cal_ref = st.session_state.cal_ref - timedelta(days=step)
            st.rerun()
        if today_btn.button("Today"):
            st.session_state.cal_ref = date.today()
            st.rerun()
        if r.button("→"):
            st.session_state.cal_ref = st.session_state.cal_ref + timedelta(days=step)
            st.rerun()

        # Now render the widget using the state value
        base_date = st.date_input("Reference date", value=st.session_state.cal_ref, key="cal_ref")

        ev = build_events(cal_df)
        st.markdown("#### Filters & Search")
        ev2 = ev.rename(columns={"Day":"Date"})
        ev2 = df_filter_ui(ev2, key_prefix="cal")
        if "Date" in ev2.columns:
            ev2 = ev2.rename(columns={"Date":"Day"})

        mode = st.session_state.cal_mode
        if mode == "Month":
            y, m = base_date.year, base_date.month
            first_day = date(y, m, 1)
            last_day  = date(y, m, monthrange(y, m)[1])
            start = (pd.Timestamp(first_day) - pd.Timedelta(days=pd.Timestamp(first_day).weekday())).date()
            end   = (pd.Timestamp(last_day)  + pd.Timedelta(days=(6 - pd.Timestamp(last_day).weekday()))).date()

            grid = month_grid(start, end, ev2)
            st.markdown(f"### {base_date.strftime('%B %Y')}")
            cols = st.columns(7)
            for i, wd in enumerate(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]):
                cols[i].markdown(f"**{wd}**")
            for wk in grid:
                row = st.columns(7)
                for i, cell in enumerate(wk):
                    with row[i]:
                        if not cell["day"]:
                            st.markdown("<div style='height:130px;border:1px solid #eee;border-radius:8px;background:#fafafa'></div>", unsafe_allow_html=True)
                            continue
                        d = cell["day"]; in_month = (d.month == m)
                        st.markdown(
                            f"<div style='height:130px;border:1px solid #eee;border-radius:8px;padding:8px;background:{'#ffffff' if in_month else '#f8fafc'};position:relative;'><div style='position:absolute;top:6px;right:8px;font-size:12px;color:#475569;'>{d.day}</div></div>",
                            unsafe_allow_html=True
                        )
                        holder = st.empty()
                        with holder.container():
                            show = cell["items"][:3]
                            if show:
                                st.markdown("<div style='margin-top:18px'>", unsafe_allow_html=True)
                                for chip in show: st.caption(chip)
                                st.markdown("</div>", unsafe_allow_html=True)
                            if cell["more"] > 0:
                                st.button(f"+{cell['more']} more", key=f"more_{d.isoformat()}")

        elif mode == "Week":
            base_ts = pd.Timestamp(base_date)
            week_start = (base_ts - pd.Timedelta(days=base_ts.weekday())).date()
            days = [week_start + timedelta(days=i) for i in range(7)]
            week_end = days[-1]
            st.markdown(f"**Week: {week_start} → {week_end}**")

            wmask = (ev2["Day"] >= week_start) & (ev2["Day"] <= week_end)
            week_events = ev2[wmask].sort_values(["Day","Employee"])
            by_day = {d: week_events[week_events["Day"] == d] for d in days}

            cols = st.columns(7)
            for i, d in enumerate(days):
                with cols[i]:
                    st.markdown(f"**{pd.Timestamp(d).strftime('%a %d')}**")
                    st.markdown("<div style='border:1px solid #e5e7eb;border-radius:8px;padding:8px;height:260px;overflow-y:auto;'>", unsafe_allow_html=True)
                    sub = by_day[d]
                    if sub.empty:
                        st.caption("No events")
                    else:
                        for _, r in sub.iterrows():
                            st.caption(f"• {r['Employee']} ({r['Type']})")
                    st.markdown("</div>", unsafe_allow_html=True)

            st.markdown("#### Events (Detailed)")
            st.dataframe(
                week_events[["Day","Employee","Type","From","To","status","Req ID"]].reset_index(drop=True),
                use_container_width=True, hide_index=True
            )

        else:  # Day
            st.markdown(f"**Day: {base_date}**")
            dmask = ev2["Day"] == base_date
            day_events = ev2[dmask].sort_values(["Employee","Type"])
            if day_events.empty:
                st.info("No events on this day.")
            else:
                st.dataframe(
                    day_events[["Day","Employee","Type","From","To","status","Req ID"]].reset_index(drop=True),
                    use_container_width=True, hide_index=True
                )

# =========================================
# History
# =========================================
elif nav == "📋 History":
    st.header("📋 History of Actions")

    hist = RAW.copy()
    status_map = {
        "approved": "Approved",
        "rejected": "Rejected",
        "auto extended": "Auto Extended",
        "auto rejected": "Auto Rejected",
    }
    hist["status"] = hist.get("status", hist.get("approval_status"))
    lower = hist["status"].astype(str).str.lower()

    # Keep only rows that look like decisions
    hist = hist[lower.isin(status_map.keys())].copy()
    hist["Action"] = lower.map(status_map)

    # Harmonize names/fields we *know* about
    hist["Employee"] = hist.get("Employee", hist.get("staff_name"))
    hist["Type"]     = hist.get("Type",     hist.get("request_type"))
    hist["From"]     = pd.to_datetime(hist.get("From",   hist.get("start_date")),  errors="coerce")
    hist["To"]       = pd.to_datetime(hist.get("To",     hist.get("end_date")),    errors="coerce")
    hist["Expiry"]   = pd.to_datetime(hist.get("Expiry", hist.get("expiry_date")), errors="coerce")
    hist["Created"]  = pd.to_datetime(hist.get("Created",hist.get("created_date")),errors="coerce")

    # Prefer backend-provided action metadata if present; else leave blank
    hist["Actioned At"] = pd.to_datetime(hist.get("actioned_at"), errors="coerce")
    hist.loc[hist["Actioned At"].isna(), "Actioned At"] = pd.NaT  # don't guess

    hist["Actioned By"] = hist.get("actioned_by")
    # If backend doesn't provide it, show "—" instead of guessing
    hist.loc[hist["Actioned By"].isna(), "Actioned By"] = "—"

    # Optional: if you want to *fallback* to Created ONLY when auto-*:
    # hist.loc[(hist["Actioned At"].isna()) & lower.str.startswith("auto"), "Actioned At"] = hist["Created"]

    # Filter/search controls
    qcol, acol, tcol, ecol, d1, d2 = st.columns([2,1,1,1,1,1])
    q = qcol.text_input("Search", placeholder="Staff, type, remark…").strip()
    a_choices = sorted(hist["Action"].dropna().unique().tolist())
    t_choices = sorted(hist["Type"].dropna().unique().tolist())
    e_choices = sorted(hist["Employee"].dropna().unique().tolist())
    f_action = acol.multiselect("Action", a_choices)
    f_type   = tcol.multiselect("Type", t_choices)
    f_emp    = ecol.multiselect("Employee", e_choices)
    f_from   = d1.date_input("From ≥", value=None)
    f_to     = d2.date_input("To ≤", value=None)

    view = hist.copy()
    if q:
        mask = pd.Series(False, index=view.index)
        for col in ["Employee","Type","Remark","Action"]:
            if col in view.columns:
                mask |= view[col].astype(str).str.contains(q, case=False, na=False)
        view = view[mask]
    if f_action: view = view[view["Action"].astype(str).isin(f_action)]
    if f_type:   view = view[view["Type"].astype(str).isin(f_type)]
    if f_emp:    view = view[view["Employee"].astype(str).isin(f_emp)]
    if f_from is not None:
        view = view[pd.to_datetime(view["Created"]).dt.date >= f_from]
    if f_to is not None:
        view = view[pd.to_datetime(view["Created"]).dt.date <= f_to]

    cols = ["Actioned At","Actioned By","Action","Employee","Type","From","To","Expiry","Remark","Req ID","status"]
    cols = [c for c in cols if c in hist.columns]
    view = hist.sort_values(by=[c for c in ["Actioned At","Created"] if c in hist.columns], ascending=[False, False], na_position="last")
    st.dataframe(view[cols].reset_index(drop=True), use_container_width=True, hide_index=True)

# =========================================
# My Stats (no team table here)
# =========================================
# =========================================
# My Stats (always the logged-in person)
# =========================================
else:
    st.header("👤 My Stats")

    # Logged-in identity (required)
    me = (st.session_state.username or "").strip()
    if not me:
        st.warning("You are not logged in.")
        st.stop()

    # Compute strictly from RAW fullview for *this user*
    personal = compute_personal_balance_from_raw(RAW, me)
    earned   = float(personal["earned"])
    used     = float(personal["used"])
    avail    = float(personal["available"])
    util     = float(personal["util"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Earned (h)",    f"{earned:.1f}")
    c2.metric("Used (h)",      f"{used:.1f}")
    c3.metric("Available (h)", f"{avail:.1f}")
    c4.metric("Utilization",   f"{util:.1f}%")
    st.progress(min(max(util / 100.0, 0.0), 1.0), text=f"Utilization: {util:.1f}%")

    # Personal records table (from RAW for this user)
    st.subheader("My Time-Off Records")
    mine = RAW[RAW["Employee"].astype(str).str.lower() == me.lower()].copy()

    if mine.empty:
        st.caption("No personal time-off records found under this supervisor view.")
    else:
        # Consistent, useful columns
        show_cols = [
            "Req ID","Created","From","To","Type","status",
            "Earned (h)","Used (h)","Expiry","Leave Description","attachment_url"
        ]
        show = [c for c in show_cols if c in mine.columns]
        mine = mine.sort_values(by=["Created","From"], ascending=[False, True])
        st.dataframe(mine[show].reset_index(drop=True), use_container_width=True, hide_index=True)

        # Quick attachment downloads (if present)
        has_att = mine[mine.get("attachment_url", pd.Series("", index=mine.index)).astype(str).str.len() > 0]
        if not has_att.empty:
            st.markdown("##### Attachments")
            for _, rr in has_att.iterrows():
                rid = rr.get("Req ID")
                att = rr.get("attachment_url")
                cols = st.columns([6,2,2])
                with cols[0]:
                    st.caption(
                        f"📎 {me} — {rr.get('Leave Description') or rr.get('Type') or 'Time Off'} "
                        f"(Req {rid})"
                    )
                try:
                    data, fname, mime = fetch_attachment(str(att))
                    with cols[1]:
                        st.download_button(
                            "Download",
                            data=data,
                            file_name=fname,
                            mime=mime,
                            key=f"dl_mine_{rid}",
                            use_container_width=True
                        )
                except Exception:
                    with cols[2]:
                        st.caption("⚠️ attachment unavailable")
