# frontend/helpers.py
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

# Default display format (falls back if no fmt is given)
try:
    DATE_FMT
except NameError:
    DATE_FMT = "%Y-%m-%d"
    
# =========================================================
# Session state bootstrap
# =========================================================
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
    _ss("profile", {})
    _ss("embedded", False)
    _ss("main_view", "📊 Dashboard")
    _ss("data_version", 0)
    _ss("remarks", {})
    _ss("cal_mode", "Month")
    _ss("cal_ref", date.today())

# Seed immediately on import
ensure_state()

def bump_data_version():
    st.session_state["data_version"] += 1

def _http() -> requests.Session:
    if st.session_state.http_session is None:
        s = requests.Session()
        s.headers.update({"Accept": "application/json"})
        st.session_state.http_session = s
    return st.session_state.http_session

# Cached GET that invalidates when data_version changes
@st.cache_data(ttl=15, show_spinner=False)
def _get_json_cached(url: str, version: int):
    r = _http().get(url, timeout=30)
    r.raise_for_status()
    return r.json()

def api_get_json(path: str):
    base = st.session_state.uci_api_base.rstrip("/")
    ver  = st.session_state["data_version"]
    return _get_json_cached(f"{base}/{path.lstrip('/')}", ver)# =========================================================
# API helpers
# =========================================================
def _is_json(resp: requests.Response) -> bool:
    return "application/json" in (resp.headers.get("Content-Type", "").lower())

def _peek(resp: requests.Response, n=160) -> str:
    try:
        return (resp.text or "")[:n]
    except Exception:
        return ""

def _base() -> str:
    return (st.session_state.get("uci_api_base") or "http://localhost:8000").rstrip("/")

def api_get(path: str, params: dict | None = None):
    base = st.session_state.uci_api_base.rstrip("/")
    url = f"{base}{path}"
    try:
        r = _http().get(url, params=params or {}, timeout=12, allow_redirects=False)

        # If not OK, surface the backend body so we can see the real error
        if not (200 <= r.status_code < 300):
            body = (r.text or "").strip()
            ctype = (r.headers.get("Content-Type","") or "").lower()
            # try to parse JSON if possible for nicer display
            try:
                payload = r.json() if "json" in ctype and body else {"raw": body[:1000]}
            except Exception:
                payload = {"raw": body[:1000]}
            st.error(f"API GET {path} failed: {r.status_code} {r.reason}")
            st.write(payload)  # 👈 show detail
            return None

        # OK case: insist on JSON, but be forgiving if server sets a weird content-type
        t = (r.text or "").strip()
        if not t:
            return {}
        if "json" in (r.headers.get("Content-Type","") or "").lower():
            return r.json()
        # Best effort: sometimes dev servers send text/html with JSON content
        try:
            return r.json()
        except Exception:
            st.warning(f"GET {path} returned non-JSON content-type; showing raw text.")
            st.code(t)
            return None

    except requests.RequestException as e:
        st.error(f"API GET {path} network error: {e}")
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

def api_patch(path: str, json_body: dict | None = None):
    try:
        r = _http().patch(f"{_base()}{path}", json=json_body or {}, timeout=12, allow_redirects=False)
        if r.status_code in (301, 302, 303, 307, 308):
            st.error(f"PATCH {path} redirected — authentication required.")
            return None
        r.raise_for_status()
        if not _is_json(r):
            st.error(f"PATCH {path} returned non-JSON ({r.headers.get('Content-Type')}). First bytes:\n{_peek(r)}")
            return None
        return r.json() if r.text.strip() else {}
    except requests.RequestException as e:
        st.error(f"API PATCH {path} failed: {e}")
        return None

# =========================================================
# Auth helpers
# =========================================================
def today() -> date:
    """Return today's date (local server time)."""
    return date.today()

def parse_date(val) -> date | None:
    """
    Safely parse various date formats (string, datetime, date) into a date object.
    Returns None if parsing fails.
    """
    if val is None:
        return None

    # Already a date or datetime
    if isinstance(val, date):
        return val
    if isinstance(val, datetime):
        return val.date()

    # Try string parsing
    if isinstance(val, str):
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%b %d, %Y", "%d-%b-%Y"):
            try:
                return datetime.strptime(val.strip(), fmt).date()
            except Exception:
                continue
    return None

def add_months(src_date: date, months: int) -> date:
    """
    Return a new date shifted forward or backward by N months.
    Handles year rollover and month-end edge cases.
    Example:
        add_months(date(2024,1,31), 1) -> date(2024,2,29)
    """
    if not isinstance(src_date, date):
        return src_date

    # Calculate target month/year
    month = src_date.month - 1 + months
    year = src_date.year + month // 12
    month = month % 12 + 1

    # Clamp day to last valid day of target month
    day = min(
        src_date.day,
        [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
         31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1],
    )
    return date(year, month, day)

def days_until(target: date) -> int | None:
    """
    Return the number of days from today until the target date.
    Negative if the date is in the past.
    Returns None if target is invalid or None.
    """
    if not target or not isinstance(target, date):
        return None

    return (target - date.today()).days

def _normalize_role(v: str | None) -> str | None:
    if not v:
        return None
    r = str(v).strip().lower()
    # ✅ normalize all admin-ish labels to "admin"
    if r in {"admin", "administrator", "management", "manager"}:
        return "admin"
    if r in {"supervisor", "approver"}:
        return "supervisor"
    if r in {"staff", "employee", "user"}:
        return "staff"
    return r or None

def legend(status_map=None, compact=False):
    """
    Render a visual legend showing color + icon + label for each status.
    Supports both compact and full layout.
    """
    if status_map is None:
        status_map = STATUS_MAP

    if compact:
        # Inline horizontal compact layout
        st.markdown(
            " ".join(
                f"<span style='margin-right:12px;'>"
                f"{meta['icon']} "
                f"<span style='color:{meta['color']};font-weight:600'>{label}</span>"
                f"</span>"
                for label, meta in status_map.items()
            ),
            unsafe_allow_html=True,
        )
        return

    # Default: multi-column layout
    st.markdown("### 🗂️ Legend")
    cols = st.columns(len(status_map))
    for i, (label, meta) in enumerate(status_map.items()):
        with cols[i]:
            st.markdown(
                f"<div style='text-align:center;'>"
                f"<span style='font-size:24px;'>{meta['icon']}</span><br>"
                f"<span style='color:{meta['color']};font-weight:600'>{label}</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

def status_icon(status: str) -> str:
    """
    Return the emoji/icon associated with a given status.
    Falls back to ⏳ Pending if unknown.
    """
    status = (status or "Pending").strip().capitalize()
    icons = {
        "Approved": "✅",
        "Pending": "⏳",
        "Rejected": "❌",
        "Cancelled": "🚫",
        "Expiring": "🕓",
        "Fullybooked": "🚫",
    }
    return icons.get(status, "⏳")

def fmt_ampm(time_str: str) -> str:
    """Convert 'HH:MM' or 'HH:MM:SS' 24-hour time into 12-hour AM/PM format."""
    if not time_str:
        return ""
    try:
        t = datetime.strptime(time_str.strip(), "%H:%M:%S")
    except ValueError:
        try:
            t = datetime.strptime(time_str.strip(), "%H:%M")
        except Exception:
            return time_str
    return t.strftime("%I:%M %p").lstrip("0")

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

def fmt_date(val, fmt="%d %b %Y"):
    """
    Safely format a date or timestamp.
    Handles None, NaT, invalid strings gracefully.
    """
    if val is None or val == "" or pd.isna(val):
        return ""
    try:
        if isinstance(val, str):
            val = pd.to_datetime(val, errors="coerce")
        if pd.isna(val):
            return ""
        return val.strftime(fmt)
    except Exception:
        return ""

def fmt_pct(val, digits: int = 1):
    """
    Format a numeric value as a percentage string.

    Examples:
        fmt_pct(87.234)   -> "87.2%"
        fmt_pct(0.87234)  -> "87.2%"
        fmt_pct(None)     -> "—"
    """
    try:
        if val is None:
            return "—"
        # If it's a fraction (e.g. 0.84), scale to %
        if abs(val) <= 1:
            val *= 100
        return f"{val:.{digits}f}%"
    except Exception:
        return "—"

def _extract_role(payload: dict | None) -> str | None:
    if not isinstance(payload, dict):
        return None
    # common fields in different backends
    for k in ("role", "user_role", "account_role", "type"):
        if k in payload:
            r = _normalize_role(payload.get(k))
            if r:
                return r
    # array-style roles
    roles = payload.get("roles") or payload.get("scopes") or payload.get("permissions")
    if isinstance(roles, (list, tuple)) and roles:
        for v in roles:
            r = _normalize_role(v)
            if r:
                return r
    # boolean hints
    hints = {
        "is_admin": "admin",
        "is_management": "admin",
        "is_supervisor": "supervisor",
        "is_staff": "staff",
        "authenticated": None,
    }
    for k, mapped in hints.items():
        if payload.get(k) and mapped:
            return mapped
    return None

def resolve_role_from_backend() -> str | None:
    """
    Probe several endpoints to detect the logged-in role and normalize it.
    """
    base = (st.session_state.get("uci_api_base") or "").rstrip("/")
    if not base:
        return None
    s = _http()
    endpoints = [
        "/api/auth/whoami",
        "/api/auth/me",
        "/api/whoami",
        "/whoami",
    ]
    for ep in endpoints:
        try:
            r = s.get(f"{base}{ep}", timeout=8, allow_redirects=True)
            if r.status_code == 200 and "json" in (r.headers.get("Content-Type","").lower()):
                data = r.json() or {}
                # some backends use {"authenticated": true/false}
                if data.get("authenticated") is False:
                    continue
                role = _extract_role(data)
                if role:
                    return role
        except Exception:
            continue
    return None

def api_login(username: str, password: str):
    base = (st.session_state.get("uci_api_base") or "").rstrip("/")
    if not base:
        return False, "Backend URL is empty."

    tried = []

    # Prefer JSON-style logins
    json_candidates = ["/api/auth/login", "/auth/login", "/api/login"]
    for ep in json_candidates:
        url = f"{base}{ep}"
        tried.append(f"POST {url} (json)")
        try:
            r = _http().post(
                url,
                json={"username": username, "password": password},
                timeout=12,
                allow_redirects=True,
            )
            if 200 <= r.status_code < 300 and _is_json(r):
                role = resolve_role_from_backend()
                if role:
                    st.session_state.logged_in = True
                    st.session_state.username = username
                    st.session_state.role = role
                    return True, f"Login successful as {role.title()} (via {ep})."
        except Exception:
            pass

    # Fallback HTML form logins
    form_candidates = ["/login", "/auth/login"]
    for ep in form_candidates:
        url = f"{base}{ep}"
        tried.append(f"POST {url} (form)")
        try:
            r = _http().post(
                url,
                data={"username": username, "password": password},
                timeout=12,
                allow_redirects=True,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if r.status_code in (200, 302):
                role = resolve_role_from_backend()
                if role:
                    st.session_state.logged_in = True
                    st.session_state.username = username
                    st.session_state.role = role
                    return True, f"Login successful as {role.title()} (via {ep})."
                # In rare cases, the response body itself carries role JSON
                try:
                    if _is_json(r):
                        role = _extract_role(r.json())
                        if role:
                            st.session_state.logged_in = True
                            st.session_state.username = username
                            st.session_state.role = role
                            return True, f"Login successful as {role.title()} (via {ep})."
                except Exception:
                    pass
        except Exception:
            pass

    return False, "Login failed. Tried:\n- " + "\n- ".join(tried) + "\nCheck your backend URL and that either /api/auth/login or /login exists."

def api_logout():
    """
    Best-effort backend logout + local session cleanup.
    Keeps uci_api_base and embedded flag. Re-seeds minimal keys so the app won't break.
    """
    base = _base()
    embedded_flag = st.session_state.get("embedded", False)

    # Tell backend (ignore failures)
    for ep in ("/api/auth/logout", "/logout"):
        try:
            _http().post(f"{base}{ep}", timeout=6)
        except Exception:
            pass

    # Close HTTP session
    try:
        if st.session_state.get("http_session"):
            st.session_state["http_session"].close()
    except Exception:
        pass

    # Clear & reseed
    st.session_state.clear()
    st.session_state.uci_api_base = base
    st.session_state.http_session = None
    st.session_state.logged_in = False
    st.session_state.username = None
    st.session_state.role = None
    st.session_state.profile = {}
    st.session_state.embedded = embedded_flag
    st.session_state.main_view = "📊 Dashboard"
    st.session_state.remarks = {}
    st.session_state.cal_mode = "Month"
    st.session_state.cal_ref = date.today()

def logout_and_rerun():
    api_logout()
    st.success("✅ You have logged out.")
    st.rerun()

# =========================================================
# Common utilities
# =========================================================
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

def build_team_list(df: pd.DataFrame, supervisor_name: str | None = None) -> list[str]:
    """
    Build a list of staff under a given supervisor from the fullview DataFrame.
    If supervisor_name is None, returns all unique staff.
    """
    if df is None or df.empty:
        return []

    # Normalize column names
    df = df.rename(columns={c.lower(): c for c in df.columns})
    staff_col = next((c for c in df.columns if "staff" in c.lower() and "name" in c.lower()), None)
    supervisor_col = next((c for c in df.columns if "supervisor" in c.lower()), None)

    if not staff_col:
        return []

    if supervisor_name and supervisor_col:
        filtered = df[df[supervisor_col].astype(str).str.lower() == str(supervisor_name).lower()]
        names = sorted(filtered[staff_col].dropna().unique())
    else:
        names = sorted(df[staff_col].dropna().unique())

    return names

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

def get_supervisor_approved(start_iso: str, end_iso: str) -> list[dict]:
    resp = api_get(f"/api/supervisor/approved?start={start_iso}&end={end_iso}")
    try:
        if resp and resp.ok:
            data = resp.json()
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []   # ← always a list so rendering never short-circuits

# =========================================================
# Normalization & shared data helpers
# =========================================================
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
        "leave_description":"Leave Description",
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
    if mine.empty:
        return {"earned": 0.0, "used": 0.0, "available": 0.0, "util": 0.0}
    lower = mine["status"].astype(str).str.lower()
    is_record = mine["Type"].astype(str).str.contains("record time off", case=False, na=False)
    is_apply  = mine["Type"].astype(str).str.contains("apply for time off", case=False, na=False)
    earned = float(mine[is_record & (lower == "approved")]["Earned (h)"].fillna(0).sum())
    used   = float(mine[is_apply  & (lower == "approved")]["Used (h)"].fillna(0).sum())
    avail  = max(0.0, earned - used)
    util   = (used / earned * 100.0) if earned > 0 else 0.0
    return {"earned": earned, "used": used, "available": avail, "util": util}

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

# ---- Colors & Status map (used by calendar + legend) ----
COLOR_PALETTE = {
    "approved": "#4CAF50",      # Green
    "pending": "#FFC107",       # Yellow
    "rejected": "#F44336",      # Red
    "cancelled": "#9E9E9E",     # Grey
    "expiring": "#FF8800",      # Orange
    "fully_booked": "#9C27B0",  # Purple
}

STATUS_MAP = {
    "Approved":     {"color": COLOR_PALETTE["approved"],      "icon": "✅"},
    "Pending":      {"color": COLOR_PALETTE["pending"],       "icon": "⏳"},
    "Rejected":     {"color": COLOR_PALETTE["rejected"],      "icon": "❌"},
    "Cancelled":    {"color": COLOR_PALETTE["cancelled"],     "icon": "🚫"},
    "Expiring":     {"color": COLOR_PALETTE["expiring"],      "icon": "🕓"},
    "FullyBooked":  {"color": COLOR_PALETTE["fully_booked"],  "icon": "🚫"},
}

def status_color(status: str) -> str:
    """Return color based on approval status."""
    status_key = status.strip() if status else "Pending"
    return STATUS_MAP.get(status_key, STATUS_MAP["Pending"])["color"]

# =========================================================
# Supervisor-specific API calls 
# =========================================================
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

def get_supervisor_staff_records(staff_name: str):
    return api_get(f"/api/supervisor/staff/{staff_name}/records")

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


# Admin Config
# =========================================================
def get_admin_config_value() -> dict:
    """
    Reads config from /api/management/config (Flask backend route).
    Accepts:
      • list of rows [{'setting_key':..,'setting_value':..}, ...]
      • or dict {'min_hours': '1', ...}
    Returns all values coerced to int with safe numeric fallbacks.
    """
    data = {}
    try:
        r = api_get("/api/management/config")
        # api_get likely wraps requests.get and returns a Response-like object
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
    except Exception as e:
        print(f"[WARN] Failed to load admin config: {e}")
        data = {}

    # fallback-safe integer coercion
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

def to_abs_url(val: str | None) -> str | None:
    """
    Resolve app-relative asset URLs against backend base.
    """
    if not val:
        return None
    s = val.strip()
    if s.startswith(("http://","https://")):
        return s
    base = _backend_base()
    if s.startswith("/"):
        return base + s
    # common static conventions
    if s.startswith("static/"):
        return f"{base}/{s}"
    if s.startswith("uploads/"):
        return f"{base}/static/{s}"
    # otherwise treat as path under backend
    return f"{base}/{s}"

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
