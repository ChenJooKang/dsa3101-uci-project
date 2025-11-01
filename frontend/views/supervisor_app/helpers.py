# helpers.py
from __future__ import annotations
import streamlit as st
import requests
import pandas as pd
from urllib.parse import urlparse, urljoin
from datetime import date
import re
from calendar import monthrange
import os
from collections import defaultdict
import base64
import mimetypes

# =========================================
# Session init
# =========================================
def _ss(k, v):
    if k not in st.session_state:
        st.session_state[k] = v
    return st.session_state[k]

def ensure_state():
    _ss("backend_url", os.getenv("BACKEND_URL", "http://localhost:8000")) 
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

# =========================================
# API helpers 
# =========================================
def api_get(path: str, params: dict | None = None):
    base = st.session_state.backend_url.rstrip("/")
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

def api_post(path: str, json_body: dict | None = None):
    base = st.session_state.backend_url.rstrip("/")
    try:
        r = _http().post(f"{base}{path}", json=json_body or {}, timeout=12, allow_redirects=False)
        if r.status_code in (301,302,303,307,308):
            st.error(f"POST {path} redirected — please login in the sidebar.")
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
        st.error(f"API POST {path} JSON parse failed: {e}")
        return None
    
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
    base = (st.session_state.backend_url or "").strip()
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
    base = st.session_state.backend_url.rstrip("/")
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

# --- replace your current api_logout() with this ---
def api_logout():
    """
    Best-effort backend logout + local session cleanup.
    Keeps backend_url and embedded flag. Re-seeds minimal keys so the UI won't break.
    """
    base = (st.session_state.get("backend_url") or "http://localhost:8000").rstrip("/")
    embedded_flag = st.session_state.get("embedded", False)

    # 1) Try to tell backend we're logging out (ignore errors)
    try:
        _http().post(f"{base}/logout", timeout=6)
    except Exception:
        pass

    # 2) Close HTTP session cleanly
    try:
        if st.session_state.get("http_session"):
            st.session_state["http_session"].close()
    except Exception:
        pass

    # 3) Clear and re-seed minimal keys
    st.session_state.clear()
    st.session_state.backend_url = base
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

def get_fullview():
    return api_get("/api/supervisor/fullview")

def get_supervisor_staff_records(staff_name: str):
    return api_get(f"/api/supervisor/staff/{staff_name}/records")

def api_patch(path: str, json_body: dict | None = None):
    base = st.session_state.backend_url.rstrip("/")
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

    base = (st.session_state.get("backend_url") or os.getenv("BACKEND_URL") or "http://localhost:8000").rstrip("/")

    if s.startswith("/"):
        return base + s

    s_norm = s.replace("\\", "/").lstrip("./")

    if s_norm.startswith("uploads/"):
        return f"{base}/static/{s_norm}"

    if s_norm.startswith("static/"):
        return f"{base}/{s_norm}"

    return f"{base}/static/{s_norm}"

def fetch_fullview_df():
    """Fetch and normalize the supervisor fullview only when called."""
    try:
        rows = get_fullview() or []
        return normalize_records(rows)
    except Exception as e:
        print("Error fetching fullview:", e)
        return pd.DataFrame()

def build_team_list(raw_df: pd.DataFrame) -> list[str]:
    """Build staff list from the given DataFrame."""
    if raw_df is None or raw_df.empty:
        return []
    return sorted([
        str(x)
        for x in raw_df.get("Employee", pd.Series([], dtype=str)).dropna().unique().tolist()
        if str(x).strip()
    ])

def logout_and_rerun():
    api_logout()
    st.success("✅ You have logged out.")
    st.rerun()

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
def approve_request(record_id, supervisor_name, reason=""):
    return api_post(f"/api/supervisor/approve/{record_id}", {"supervisor_name": supervisor_name, "reason": reason})

def reject_request(record_id, supervisor_name, reason=""):
    return api_post(f"/api/supervisor/reject/{record_id}", {"supervisor_name": supervisor_name, "reason": reason})

def auto_extend_requests():
    return api_post("/api/supervisor/auto_extend", {})

def auto_reject_requests():
    return api_post("/api/supervisor/auto_reject", {})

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

# =============================================================
# 🔗 Attachment Fetching + Display Helpers
# =============================================================
import base64
import mimetypes
from urllib.parse import urlparse
import streamlit as st

def fetch_attachment(att_url: str):
    """
    Downloads attachment bytes from the backend using the existing session.
    Returns: (content_bytes, filename, mime_type)
    """
    from helpers import _http  # ensures reuse of session setup

    base = st.session_state.backend_url.rstrip("/")
    if str(att_url).startswith(("http://", "https://")):
        url = str(att_url)
    elif str(att_url).startswith("/"):
        url = base + str(att_url)
    else:
        url = f"{base}/{att_url}"

    try:
        r = _http().get(url, timeout=20)
        r.raise_for_status()
        fname = urlparse(url).path.rsplit("/", 1)[-1] or "attachment"
        mime = r.headers.get("Content-Type", "application/octet-stream")
        return r.content, fname, mime
    except Exception as e:
        st.warning(f"⚠️ Unable to fetch attachment from {url}: {e}")
        return None, None, None


def render_attachment(att_name: str | None = None,
                      att_url: str | None = None,
                      att_b64: str | None = None,
                      key: str = ""):
    """
    Displays attachments in Streamlit.
    Priority: base64 > URL > fallback fetch.
    - Shows inline image preview if possible
    - Offers PDF download or open links
    - Safe to call even if none provided
    """
    def _guess_mime(name: str | None, fallback="application/octet-stream") -> str:
        if not name:
            return fallback
        mt, _ = mimetypes.guess_type(name)
        return mt or fallback

    if not (att_b64 or att_url):
        st.caption("No attachment provided.")
        return

    mime = _guess_mime(att_name)
    content = None

    # --- Case 1: Base64 inline ---
    if att_b64:
        try:
            content = base64.b64decode(att_b64)
        except Exception:
            st.caption(f"Attachment: {att_name or '(invalid base64)'}")
            return
        if mime.startswith("image/"):
            st.image(content, caption=att_name or "attachment", use_container_width=True)
        elif mime == "application/pdf":
            st.download_button(
                label=f"📄 Download {att_name or 'attachment.pdf'}",
                data=content,
                file_name=att_name or "attachment.pdf",
                mime=mime,
                key=f"pdf_{key}"
            )
        else:
            st.download_button(
                label=f"⬇️ Download {att_name or 'attachment'}",
                data=content,
                file_name=att_name or "attachment.bin",
                mime=mime,
                key=f"dl_{key}"
            )
        return

    # --- Case 2: URL fetch fallback ---
    content, fname, mime = fetch_attachment(att_url)
    if not content:
        st.caption("Attachment not available.")
        return

    if mime.startswith("image/"):
        st.image(content, caption=fname, use_container_width=True)
    elif mime == "application/pdf":
        st.download_button(
            label=f"📄 Download {fname}",
            data=content,
            file_name=fname,
            mime=mime,
            key=f"pdf2_{key}"
        )
    else:
        st.download_button(
            label=f"⬇️ Download {fname}",
            data=content,
            file_name=fname,
            mime=mime,
            key=f"dl2_{key}"
        )
