# combined.py — unified shell that mounts your existing Streamlit views
# run: streamlit run frontend/combined.py

import os
import sys
import json
import importlib
import requests
import streamlit as st

DEFAULT_BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")
ROLE_ORDER = ["staff", "supervisor", "management"]

# Make sure we can import your view packages
repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

# Import your three view modules (these are the paths you shared)
STAFF_MOD = importlib.import_module("views.staff_app.main")
SUP_MOD   = importlib.import_module("views.supervisor_app.app")
MGMT_MOD  = importlib.import_module("views.management.management")

# Name of the renderer function expected inside each module
STAFF_RENDER_NAME = "render_staff_view"
SUP_RENDER_NAME   = "render_supervisor_view"
MGMT_RENDER_NAME  = "render_management_view"

def ensure_defaults():
    ss = st.session_state
    ss.setdefault("backend_url", DEFAULT_BACKEND_URL)
    ss.setdefault("user", None)
    ss.setdefault("profile", {})
    # allow all three tabs unless /api/auth/me says otherwise
    ss.setdefault("roles", ["staff", "supervisor", "management"])
    ss.setdefault("login_backend_url", ss["backend_url"])
ensure_defaults()

# Shared HTTP session (so all subviews reuse the same cookies)
def _http() -> requests.Session:
    if "http" not in st.session_state:
        s = requests.Session()
        s.headers.update({"Accept": "application/json", "User-Agent": "UCI-TimeOff-UI/1.0"})
        st.session_state.http = s
    return st.session_state.http

def api_url(path: str) -> str:
    if not path or not isinstance(path, str):
        raise ValueError(f"api_url received invalid path: {path!r}")
    base = (st.session_state.get("backend_url") or DEFAULT_BACKEND_URL).rstrip("/")
    return base + (path if path.startswith("/") else f"/{path}")

def _handle_response(r: requests.Response):
    c = (r.headers.get("Content-Type") or "").lower()
    if 200 <= r.status_code < 300:
        if "json" in c:
            return True, (r.json() if r.text.strip() else {})
        return True, {"raw": r.text}
    try:
        payload = r.json()
    except Exception:
        payload = {"raw": (r.text or "")[:500]}
    return False, {"status": r.status_code, "reason": r.reason, "error": payload}

def api_post(path: str, json=None, **kw):
    try:
        r = _http().post(api_url(path), json=json or {}, timeout=12, **kw)
        return _handle_response(r)
    except requests.RequestException as e:
        return False, {"status": 0, "reason": "Network error", "error": str(e)}

def api_get(path: str, **kw):
    try:
        r = _http().get(api_url(path), timeout=12, **kw)
        return _handle_response(r)
    except requests.RequestException as e:
        return False, {"status": 0, "reason": "Network error", "error": str(e)}

def resp_brief(resp: dict) -> str:
    if not isinstance(resp, dict): return str(resp)
    if "error" in resp and isinstance(resp["error"], dict):
        d = resp["error"].get("detail") or resp["error"]
        return json.dumps(d) if not isinstance(d, str) else d
    if "error" in resp: return str(resp["error"])
    if "status" in resp: return f"{resp.get('status')} {resp.get('reason')}: {resp.get('error')}"
    return json.dumps(resp)[:200]

# Inject backend URL + session into a module if it exposes setters
def inject_backend(mod):
    if not mod:
        return
    set_base_url = getattr(mod, "set_base_url", None)
    if callable(set_base_url):
        set_base_url(st.session_state.backend_url)
    set_http_session = getattr(mod, "set_http_session", None)
    if callable(set_http_session):
        set_http_session(_http())

# Find the renderer function in a module
def get_renderer(mod, name):
    fn = getattr(mod, name, None)
    return fn if callable(fn) else None

def normalize_roles(profile: dict):
    roles = []
    for key in ("roles","role","permissions","scopes"):
        v = profile.get(key)
        if isinstance(v, list): roles.extend(v)
        elif isinstance(v, str): roles.append(v)
    roles = [r.lower() for r in roles]
    ordered = [r for r in ROLE_ORDER if r in roles]
    if not ordered:
        if profile.get("is_management"): ordered.append("management")
        if profile.get("is_supervisor"): ordered.append("supervisor")
        if profile.get("is_staff"): ordered.append("staff")
    return ordered or ["staff","supervisor","management"]

def do_login():
    with st.form("login-form", clear_on_submit=False):
        st.write("### Sign in")
        st.text_input("Backend URL", key="login_backend_url",
                      value=st.session_state.backend_url,
                      help="e.g. http://localhost:8000")
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")
        if not submitted:
            return

        st.session_state.backend_url = (st.session_state.login_backend_url or DEFAULT_BACKEND_URL).strip()

        # Try JSON login, then fall back to HTML form; continue if neither
        ok, _ = api_post("/api/auth/login", json={"username": username, "password": password})
        if not ok:
            try:
                r = _http().post(
                    api_url("/login"),
                    data={"username": username, "password": password},
                    allow_redirects=True,
                    timeout=12,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                if r.status_code not in (200, 302):
                    st.info("No working login endpoint detected; continuing without authentication.")
            except requests.RequestException:
                st.info("No working login endpoint detected; continuing without authentication.")

        st.session_state.user = {"username": username or "user"}

        okm, prof = api_get("/api/auth/me")
        if okm and isinstance(prof, dict):
            st.session_state.profile = prof
            st.session_state.roles = normalize_roles(prof)
        else:
            st.session_state.profile = {"username": username or "user"}
            st.session_state.roles = ["staff","supervisor","management"]

        # IMPORTANT: inject backend URL + shared session into each view module
        inject_backend(STAFF_MOD)
        inject_backend(SUP_MOD)
        inject_backend(MGMT_MOD)

        st.success("Connected.")
        st.rerun()

def render_role_tabs():
    roles = st.session_state.get("roles") or ["staff","supervisor","management"]
    ordered = [r for r in ROLE_ORDER if r in roles] or ROLE_ORDER
    tabs = st.tabs([r.title() for r in ordered])

    staff_render = get_renderer(STAFF_MOD, STAFF_RENDER_NAME)
    sup_render   = get_renderer(SUP_MOD,   SUP_RENDER_NAME)
    mgmt_render  = get_renderer(MGMT_MOD,  MGMT_RENDER_NAME)

    for i, role in enumerate(ordered):
        with tabs[i]:
            if role == "staff":
                if staff_render:
                    try: staff_render()
                    except Exception as e: st.error("Staff view error:"); st.exception(e)
                else:
                    st.warning(f"{STAFF_RENDER_NAME}() not found in staff module.")
            elif role == "supervisor":
                if sup_render:
                    try: sup_render()
                    except Exception as e: st.error("Supervisor view error:"); st.exception(e)
                else:
                    st.warning(f"{SUP_RENDER_NAME}() not found in supervisor module.")
            elif role == "management":
                if mgmt_render:
                    try: mgmt_render()
                    except Exception as e: st.error("Management view error:"); st.exception(e)
                else:
                    st.warning(f"{MGMT_RENDER_NAME}() not found in management module.")

def user_display_name():
    prof = st.session_state.get("profile") or {}
    return prof.get("name") or prof.get("full_name") or prof.get("username") or "User"

def main():
    st.set_page_config(page_title="UCI Time-Off — Unified Portal", layout="wide")

    left, _, right = st.columns([5,1,4])
    with left:
        st.title("UCI Time-Off Portal")
        st.caption("Unified interface · Staff · Supervisor · Management")

    if not st.session_state.get("user"):
        do_login()
        return

    with right:
        with st.popover("Settings ⚙️"):
            st.text_input("Backend URL", key="settings_backend_url",
                          value=st.session_state.backend_url,
                          help="e.g. http://localhost:8000")
            if st.button("Save"):
                st.session_state.backend_url = (st.session_state.settings_backend_url or "").strip() or st.session_state.backend_url
                inject_backend(STAFF_MOD)
                inject_backend(SUP_MOD)
                inject_backend(MGMT_MOD)
                st.success("Saved.")
                st.rerun()
            if st.button("Logout"):
                try: _http().close()
                except Exception: pass
                keep_backend = st.session_state.backend_url
                st.session_state.clear()
                ensure_defaults()
                st.session_state.backend_url = keep_backend
                st.success("Logged out.")
                st.rerun()

    roles = st.session_state.get("roles") or ["staff","supervisor","management"]
    st.write(
        f"**Signed in:** {user_display_name()}  ·  "
        f"**Backend:** `{st.session_state.backend_url}`  ·  "
        f"**Roles:** " + " ".join(f"`{r}`" for r in roles)
    )
    st.divider()

    render_role_tabs()

if __name__ == "__main__":
    main()
