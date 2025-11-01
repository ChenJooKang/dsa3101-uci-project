# helpers.py
from __future__ import annotations
import streamlit as st
import requests
import pandas as pd
from urllib.parse import urlparse, urljoin, quote, urlencode
from datetime import date
import datetime as dt
import os, re
from calendar import monthrange
import os
from collections import defaultdict
from typing import Dict, Iterable, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
import traceback
import math
import base64
import streamlit.components.v1 as components

# =========================================
# Session init
# =========================================
def _ss(k, v):
    if k not in st.session_state:
        st.session_state[k] = v
    return st.session_state[k]

def ensure_state():
    _ss("uci_api_base", os.getenv("UCI_API_BASE", "http://localhost:8000")) 
    _ss("http_session", None)
    _ss("logged_in", False)
    _ss("username", None)
    _ss("role", None)
    _ss("main_view", "📊 Dashboard")
    _ss("remarks", {})
    _ss("cal_mode", "Month")
    _ss("cal_ref", date.today())

ensure_state()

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

def bump_data_version():
    st.session_state["data_version"] += 1
# =========================================
# API helpers 
# =========================================
def api_get(path: str, params: dict | None = None):
    base = st.session_state.uci_api_base.rstrip("/")
    try:
        r = _http().get(f"{base}{path}", params=params or {}, timeout=12, allow_redirects=False)
        if r.status_code in (301,302,303,307,308):
            st.error(f"GET {path} redirected — not authenticated.")
            return None
        r.raise_for_status()
        if "application/json" not in (r.headers.get("Content-Type","").lower()):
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

def api_post(path: str, data: dict | None = None, **kwargs):
    """
    Generic POST to backend.
    Accepts both positional dict payload and arbitrary kwargs (e.g. json=...).
    """
    s = _http()
    backend = st.session_state.get("uci_api_base", "http://localhost:8000").rstrip("/")
    url = f"{backend}{path}"

    # allow 'data' to be automatically sent as JSON
    payload = kwargs.pop("json", data)
    try:
        resp = s.post(url, json=payload, timeout=10, **kwargs)
    except Exception as e:
        return False, f"POST failed: {e}"

    try:
        j = resp.json()
    except Exception:
        j = {"message": resp.text}

    ok = resp.ok
    msg = j.get("message") or j.get("error") or resp.reason
    return ok, msg

# --- add/keep at top of helpers.py ---
def _valid_base(url: str) -> bool:
    try:
        u = (url or "").strip()
        return u.startswith("http://") or u.startswith("https://")
    except Exception:
        return False

def api_whoami():
    return api_get("/api/auth/whoami")

def resolve_role_from_backend() -> str | None:
    """
    Ask backend for the current session identity and role via /api/auth/whoami.
    Returns 'admin' | 'supervisor' | 'staff' | None.
    """
    base = (st.session_state.uci_api_base or "").strip()
    if not base:
        return None
    base = base.rstrip("/")

    try:
        r = _http().get(f"{base}/api/auth/whoami", timeout=8, allow_redirects=False)
        if r.status_code == 200 and "application/json" in r.headers.get("Content-Type", "").lower():
            data = r.json()
            if data.get("authenticated"):
                return data.get("role", "staff").lower()
    except Exception as e:
        print(f"resolve_role_from_backend failed: {e}")
        pass

    return None

def api_login(username: str, password: str):
    base = st.session_state.uci_api_base.rstrip("/")
    try:
        r = _http().post(
            f"{base}/login",
            data={"username": username, "password": password},
            timeout=12,
            allow_redirects=False
        )
        if r.status_code not in (200, 302):
            return False, f"Login failed (HTTP {r.status_code}). {_peek(r)}"

        # Probe backend whoami to fetch role
        who = _http().get(f"{base}/api/auth/whoami", timeout=8, allow_redirects=False)
        if who.status_code == 200:
            info = who.json()
            if info.get("authenticated"):
                st.session_state.logged_in = True
                st.session_state.username = info.get("username", username)
                st.session_state.role = info.get("role", "staff")
                return True, f"Login successful as {st.session_state.role.title()}."
        
        return False, "Login succeeded but role could not be determined."
    except Exception as e:
        return False, f"Login error: {e}"

def api_logout():
    """
    Best-effort backend logout + local session cleanup.
    Keeps uci_api_base and embedded flag. Re-seeds minimal keys so the UI won't break.
    """
    base = (st.session_state.get("uci_api_base") or "http://localhost:8000").rstrip("/")
    embedded_flag = st.session_state.get("embedded", False)

    try:
        _http().post(f"{base}/logout", timeout=6)
    except Exception:
        pass
    try:
        if st.session_state.get("http_session"):
            st.session_state["http_session"].close()
    except Exception:
        pass

    # 3) Clear and re-seed minimal keys
    st.session_state.clear()
    st.session_state.uci_api_base = base
    st.session_state.http_session = None
    st.session_state.logged_in = False
    st.session_state.username = None
    st.session_state.role = None
    st.session_state.embedded = embedded_flag
    # optional: keep some UI defaults your app expects
    st.session_state.main_view = "📊 Dashboard"
    st.session_state.remarks = {}
    st.session_state.cal_mode = "Month"

def logout_and_rerun():
    api_logout()
    st.success("✅ You have logged out.")
    st.rerun()

def get_fullview(cache_bust: str | None = None):
    """
    Fetch supervisor fullview. Accepts an optional cache-busting param,
    but falls back to the plain call if the backend chokes on query params.
    Also unwraps {"data": [...]} shapes.
    """
    ver = st.session_state.get("data_version", 0)  # ensures cache-bust on mutations
    params = {"_": cache_bust or ver}              # include version in the URL

    def _unwrap(payload):
        if isinstance(payload, dict) and "data" in payload and isinstance(payload["data"], list):
            return payload["data"]
        return payload

    # 1) Try with cache-buster (always accept lists, even empty)
    payload = _unwrap(api_get("/api/supervisor/fullview", params=params))
    if isinstance(payload, list):
        return payload

    # 2) Fallback: try without params
    payload2 = _unwrap(api_get("/api/supervisor/fullview"))
    if isinstance(payload2, list):
        return payload2

    # Always return a list so callers never crash
    return []

def get_action_timeline(params: dict | None = None):
    """Fetch /api/supervisor/history and return a list of rows."""
    p = dict(params or {})
    # resolve supervisor from session if not provided
    sup = (p.get("supervisor")
           or st.session_state.get("supervisor_name")
           or st.session_state.get("username"))
    if not sup:
        raise RuntimeError("Missing supervisor in session_state (supervisor_name/username).")

    p["supervisor"] = sup
    data = api_get("/api/supervisor/history", params=p)
    # backend returns {"rows":[...]} — unwrap it
    if isinstance(data, dict) and "rows" in data:
        return data["rows"]
    return data or []

def get_supervisor_team_balances_me(include_breakdown: bool = False, q: str = "") -> dict:
    params = {}
    if include_breakdown:
        params["include_breakdown"] = "true"
    if q:
        params["q"] = q
    try:
        return api_get("/api/supervisors/me/team/balances", params=params) or {"items": []}
    except Exception as e:
        print(f"[WARN] team balances (me) failed: {e}")
        return {"items": []}


def get_supervisor_staff_records(staff_name: str):
    return api_get(f"/api/supervisor/staff/{staff_name}/records")

def api_patch(path: str, json_body: dict | None = None):
    base = st.session_state.uci_api_base.rstrip("/")
    try:
        r = _http().patch(f"{base}{path}", json=json_body or {}, timeout=12, allow_redirects=False)
        if r.status_code in (301,302,303,307,308):
            st.error(f"PATCH {path} redirected — please login in the sidebar.")
            return None
        r.raise_for_status()
        if not _is_json(r):
            st.error(f"PATCH {path} returned non-JSON ({r.headers.get('Content-Type')}). First bytes:\n{_peek(r)}")
            return None
        t = (r.text or "").strip()
        return {} if not t else r.json()
    except requests.RequestException as e:
        st.error(f"API PATCH {path} failed: {e}")
        return None
    except ValueError as e:
        st.error(f"API PATCH {path} JSON parse failed: {e}")
        return None

def get_staff_balance_full(staff_name: str) -> Optional[Dict]:
    """
    Fetch the full balance object for a staff member from /api/staff/<staff_name>/balance
    using the existing api_get() helper.
    """
    try:
        data = api_get(f"/api/staff/{staff_name}/balance")
        if isinstance(data, dict):
            return data
        elif isinstance(data, (list, tuple)) and data:
            return data[0]
    except Exception as e:
        print(f"[WARN] get_staff_balance_full({staff_name}): {e}")
    return None

def get_supervisor_self_team_balances(include_breakdown: bool = False, q: str = "") -> dict:
    params = {}
    if include_breakdown:
        params["include_breakdown"] = "true"
    if q:
        params["q"] = q
    try:
        return api_get("/api/supervisor/self/team/balances", params=params) or {"items": []}
    except Exception as e:
        print(f"[WARN] /api/supervisor/self/team/balances failed: {e}")
        return {"items": []}


# =========================================
# Normalization
# =========================================
def normalize_records(rows) -> pd.DataFrame:
    if not isinstance(rows, list) or not rows:
        return pd.DataFrame(columns=[
            "Req ID","Employee","Supervisor","Type","status","Created","From","To","Expiry",
            "Earned (h)","Used (h)","Leave Description","attachment_url"
        ])

    df = pd.DataFrame(rows).copy()

    # unify attachment column to `attachment_url`
    att_aliases = ["attachment_url", "attachment", "attachment_path", "file_url", "file_path", "document_url"]
    att_src = next((a for a in att_aliases if a in df.columns), None)
    if att_src:
        df["attachment_url"] = df[att_src]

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

    # ensure columns exist
    for c in ["Req ID","Employee","Supervisor","Type","status","Created","From","To","Expiry",
              "Earned (h)","Used (h)","Leave Description","attachment_url"]:
        if c not in df.columns:
            df[c] = None

    return df

# =========================================
# Helpers
# =========================================
def status_color(status: str) -> str:
    """Return a consistent color code for each status."""
    if not status:
        return "#6c757d"  # grey fallback
    s = status.lower()
    if "pending" in s:
        return "#f0ad4e"  # amber/orange
    if "approved" in s or "accepted" in s:
        return "#5cb85c"  # green
    if "rejected" in s or "denied" in s:
        return "#d9534f"  # red
    if "expired" in s:
        return "#999999"  # greyed out
    return "#0275d8"      # blue default


def status_icon(status: str) -> str:
    """Return a small emoji/icon for each status."""
    if not status:
        return "❓"
    s = status.lower()
    if "pending" in s:
        return "⏳"
    if "approved" in s or "accepted" in s:
        return "✅"
    if "rejected" in s or "denied" in s:
        return "❌"
    if "expired" in s:
        return "⌛"
    return "📄"

STAFF_NUM_RE = re.compile(r".*?(\d+)$")
def _staff_num(name: str) -> int:
    if not name: return 10**9
    m = STAFF_NUM_RE.match(str(name).strip())
    return int(m.group(1)) if m else 10**9

def compute_personal_balance_from_raw(raw_df: pd.DataFrame, person: str) -> dict:
    if raw_df is None or raw_df.empty or not person:
        return {"earned": 0.0, "used": 0.0, "available": 0.0, "util": 0.0}
    df = raw_df.copy()
    df["Employee"] = df.get("Employee", df.get("staff_name"))
    df["Type"] = df.get("Type", df.get("request_type"))
    df["status"] = df.get("status", df.get("approval_status"))
    df["Earned (h)"] = pd.to_numeric(df.get("Earned (h)", df.get("hours_earned")), errors="coerce")
    df["Used (h)"] = pd.to_numeric(df.get("Used (h)", df.get("hours_to_clear")), errors="coerce")
    mine = df[df["Employee"].astype(str).str.lower() == str(person).lower()]
    if mine.empty: return {"earned": 0.0, "used": 0.0, "available": 0.0, "util": 0.0}
    lower = mine["status"].astype(str).str.lower()
    is_record = mine["Type"].astype(str).str.contains("record time off", case=False, na=False)
    is_apply  = mine["Type"].astype(str).str.contains("apply for time off", case=False, na=False)
    earned = float(mine[is_record & (lower == "approved")]["Earned (h)"].fillna(0).sum())
    used   = float(mine[is_apply  & (lower == "approved")]["Used (h)"].fillna(0).sum())
    avail  = max(0.0, earned - used)
    util   = (used / earned * 100.0) if earned > 0 else 0.0
    return {"earned": earned, "used": used, "available": avail, "util": util}

def fmt1(val):
    """One-line formatter used in KPI metrics: numbers, dates, and fallbacks."""
    # blanks
    if val is None:
        return "—"
    if isinstance(val, float) and math.isnan(val):
        return "—"

    # datelike
    if isinstance(val, (pd.Timestamp, dt.datetime, dt.date)):
        ts = pd.to_datetime(val, errors="coerce")
        return ts.strftime("%-d %b %Y") if not pd.isna(ts) else "—"

    # numbers
    if isinstance(val, (int, float)):
        return f"{val:,.1f}"

    # fallback
    return str(val)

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

def fmt_ampm(dt: datetime | str) -> str:
    """Return time portion in 12-hour format with AM/PM, or empty if not valid."""
    if dt is None:
        return ""
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except Exception:
            return ""
    return dt.strftime("%I:%M %p").lstrip("0")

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

def to_abs_url(val: str | None) -> str | None:

    if not val:
        return None
    s = str(val).strip()

    if s.lower().startswith("http://") or s.lower().startswith("https://"):
        return s
    if s.startswith("//"):  
        return "https:" + s

    base = (st.session_state.get("uci_api_base") or os.getenv("UCI_API_BASE") or "http://localhost:8000").rstrip("/")

    if s.startswith("/"):
        return base + s

    s_norm = s.replace("\\", "/").lstrip("./")

    if s_norm.startswith("uploads/"):
        return f"{base}/static/{s_norm}"

    if s_norm.startswith("static/"):
        return f"{base}/{s_norm}"

    return f"{base}/static/{s_norm}"

def build_team_list(raw_df: pd.DataFrame) -> list[str]:
    """Build staff list from the given DataFrame."""
    if raw_df is None or raw_df.empty:
        return []
    return sorted([
        str(x)
        for x in raw_df.get("Employee", pd.Series([], dtype=str)).dropna().unique().tolist()
        if str(x).strip()
    ])


# ---- CONFIG HELPER (frontend) ----
def get_admin_config_value() -> dict:
    """
    Reads config from /api/management/config (your current backend route).
    Accepts either a list of rows [{'setting_key':..,'setting_value':..}, ...]
    or a dict {'min_hours': '1', ...}. Always returns ints with safe defaults.
    """
    data = {}
    try:
        r = api_get("/api/management/config")
        if r is not None and getattr(r, "ok", False):
            raw = r.json() or {}
            # normalize to dict
            if isinstance(raw, list):
                tmp = {}
                for row in raw:
                    k = row.get("setting_key") or row.get("config_key")
                    v = row.get("setting_value") or row.get("config_value")
                    if k is not None:
                        tmp[k] = v
                data = tmp
            elif isinstance(raw, dict):
                data = raw
    except Exception:
        data = {}

    def _i(x, d):
        try:
            return int(x)
        except Exception:
            return d

    return {
        "min_hours":     _i(data.get("min_hours", 1), 1),
        "max_staff_day": _i(data.get("max_staff_day", 3), 3),
        "expiry_months": _i(data.get("expiry_months", 3), 3),
        "notify_days":   _i(data.get("notify_days", 14), 14),
    }


def get_supervisor_approved(start_iso: str, end_iso: str) -> list[dict]:
    resp = api_get(f"/api/supervisor/approved?start={start_iso}&end={end_iso}")
    try:
        if resp and resp.ok:
            data = resp.json()
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []   # ← always a list so rendering never short-circuits

# Supervisor actions
def approve_request(record_id, supervisor_name, supervisor_email="", reason=""):
    payload = {
        "supervisor_name": supervisor_name,
        "supervisor_email": supervisor_email,
        "reason": reason,
    }
    return api_post(f"/api/supervisor/approve/{record_id}", payload)

def reject_request(record_id, supervisor_name, supervisor_email="", reason=""):
    payload = {
        "supervisor_name": supervisor_name,
        "supervisor_email": supervisor_email,
        "reason": reason,
    }
    return api_post(f"/api/supervisor/reject/{record_id}", payload)

def auto_extend_requests():
    return api_post("/api/supervisor/auto_extend", {})

def auto_reject_requests():
    return api_post("/api/supervisor/auto_reject", {})

def get_fullview(cache_bust: str | None = None):
    """
    Fetch supervisor fullview. Accepts an optional cache-busting param,
    but falls back to the plain call if the backend chokes on query params.
    Also unwraps {"data": [...]} shapes.
    """
    params = {"_": cache_bust} if cache_bust else None

    def _unwrap(payload):
        if isinstance(payload, dict) and "data" in payload and isinstance(payload["data"], list):
            return payload["data"]
        return payload

    # 1) Try with cache-buster (if provided)
    payload = api_get("/api/supervisor/fullview", params=params)
    payload = _unwrap(payload)
    if isinstance(payload, list) and payload:
        return payload

    # 2) Fallback: try without params
    payload2 = api_get("/api/supervisor/fullview")
    payload2 = _unwrap(payload2)
    if isinstance(payload2, list):
        return payload2

    # Always return a list (even if empty) so callers never crash
    return []
def fetch_fullview_df() -> pd.DataFrame:
    """
    Fetch supervisor full view data (all staff requests) and return as a DataFrame.
    Gracefully handles missing/invalid responses.
    """
    try:
        data = api_get("/api/supervisor/fullview")
        if not data:
            return pd.DataFrame()
        if isinstance(data, dict) and "records" in data:
            rows = data["records"]
        else:
            rows = data if isinstance(data, list) else []
        return pd.DataFrame(rows)
    except Exception as e:
        st.error(f"Failed to fetch fullview: {e}")
        return pd.DataFrame()


# ------------- Supervisor-side notifications (frontend-only) -------------
def _ensure_sup_notif_store():
    ss = st.session_state
    ss.setdefault("supervisor_notifications", {})  # {supervisor_username: [ {record_id, message, ts} ]}

def add_cancel_notifications(supervisor_username: str, records: list[dict]):
    """Scan fullview rows and push notifications for cancelled requests."""
    if not supervisor_username:
        return
    _ensure_sup_notif_store()
    inbox = st.session_state["supervisor_notifications"].setdefault(supervisor_username, [])
    seen = {n["record_id"] for n in inbox}
    for r in records or []:
        rid = r.get("id") or r.get("record_id")
        status = str(r.get("approval_status") or "").strip().lower()
        if rid and status in ("cancelled", "cancelledbystaff") and rid not in seen:
            staff = r.get("staff_name", "Unknown")
            desc  = r.get("leave_description") or ""
            inbox.insert(0, {
                "record_id": rid,
                "message": f"{staff} cancelled request #{rid}" + (f" — {desc}" if desc else ""),
                "ts": datetime.now().isoformat(timespec="seconds"),
            })

def show_supervisor_notifications(supervisor_username: str):
    _ensure_sup_notif_store()
    inbox = st.session_state["supervisor_notifications"].get(supervisor_username, [])
    if inbox:
        st.info(f"🔔 {len(inbox)} cancellation notice(s)")
        with st.expander("View notifications"):
            for n in inbox:
                st.write(f"- [{n['ts']}] {n['message']}")
        if st.button("Clear notifications"):
            st.session_state["supervisor_notifications"][supervisor_username] = []
            st.rerun()
    else:
        st.caption("No new cancellation notifications.")

#Attachment
def backend_base_url() -> str:
    # already set by your ensure_state(); this is a safe fallback
    return st.session_state.get("uci_api_base", os.getenv("UCI_API_BASE", "http://localhost:8000"))

def attachment_url(record_id: int, inline: bool = True) -> str:
    qs = urlencode({"inline": "1"}) if inline else ""
    base = backend_base_url().rstrip("/")
    return f"{base}/api/records/{record_id}/attachment" + (f"?{qs}" if qs else "")

def _extract_filename_from_disposition(disposition: str | None) -> str | None:
    if not disposition:
        return None
    m = re.search(r"filename\*=UTF-8''([^;]+)", disposition)
    if m:
        return m.group(1)
    m = re.search(r'filename="?([^"]+)"?', disposition)
    if m:
        return m.group(1)
    return None

def fetch_attachment_bytes(record_id: int):
    """
    GET the file bytes from backend and return (bytes, content_type, filename).
    Raises if 4xx/5xx.
    """
    url = attachment_url(record_id, inline=True)
    r = _http().get(url, timeout=30)
    r.raise_for_status()

    # filename from Content-Disposition if present
    disp = r.headers.get("Content-Disposition", "")
    m = re.search(r'filename\*=UTF-8\'\'([^;]+)', disp)
    if m:
        fname = m.group(1)
    else:
        m = re.search(r'filename="?([^"]+)"?', disp)
        fname = m.group(1) if m else None

    ctype = r.headers.get("Content-Type", "application/octet-stream")
    return r.content, ctype, fname or "attachment"

def preview_attachment_inline(record_id: int):
    """
    Inline preview for images/PDFs; for other types show a download button.
    """
    try:
        data, ctype, fname = fetch_attachment_bytes(record_id)
    except Exception as e:
        st.error(f"Failed to load attachment: {e}")
        return

    if ctype.startswith("image/"):
        st.image(data, caption=fname)
    elif ctype == "application/pdf":
        b64 = base64.b64encode(data).decode("utf-8")
        components.html(
            f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="600" style="border:none;"></iframe>',
            height=620,
            scrolling=True
        )
        st.download_button("Download PDF", data, file_name=fname, mime=ctype)
    else:
        st.info(f"Preview not supported for {ctype}.")
        st.download_button(f"Download {fname}", data, file_name=fname, mime=ctype)
