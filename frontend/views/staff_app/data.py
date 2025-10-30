# This file handles data fetching — all communication with backend.
import os
import requests
import streamlit as st
import pandas as pd
from datetime import date as _date, datetime as _dt
from helpers import (
    DATE_FMT, status_color, COLOR_PALETTE,
    today, parse_date, add_months, days_until, STATUS_MAP
)
from helpers import (
    api_get, api_post, to_abs_url, normalize_records,
    compute_personal_balance_from_raw
)

API_BASE = os.getenv("UCI_API_BASE", "http://localhost:8000")

def _me_name() -> str:
    # Set this once at login, e.g. st.session_state["staff_name"] = "Staff 31"
    return (st.session_state.get("staff_name") or "Staff 31").strip()

def _norm_date_yyyy_mm_dd(d):
    if d is None:
        return None
    if isinstance(d, (_date, _dt)):
        return d.strftime("%Y-%m-%d")
    # assume string; trim to YYYY-MM-DD if needed
    return str(d)[:10]


def _fmt_date_YMD(s):
    """Parse many date formats → 'YYYY-MM-DD' or None."""
    # Try standard YYYY-MM-DD format first
    d = pd.to_datetime(s, format='%Y-%m-%d', errors="coerce")
    
    # If that fails, try dayfirst format (DD/MM/YYYY)
    if pd.isnull(d):
        d = pd.to_datetime(s, dayfirst=True, errors="coerce")
    
    return d.strftime(DATE_FMT) if pd.notnull(d) else None


# Need to add GET /api/supervisors to fetch supervisor dynamically once backend API integrated
def get_staff_supervisors() -> list[dict]:
    """
    Returns a list like:
        [ {"supervisor_name": "Jane Doe", "supervisor_email": "jane@org.com"}, ... ]
    Scoped to the currently logged-in staff.
    Falls back to global /supervisors if needed.
    """
    me = _me_name()

    # 1) Try to derive from this staff’s records (best: shows only their actual supervisors)
    try:
        r = requests.get(f"{API_BASE}/api/staff/{requests.utils.quote(me)}/records", timeout=10)
        r.raise_for_status()
        recs = r.json() or []
        if recs:
            df = pd.DataFrame(recs)
            cols = [c for c in ["supervisor_name", "supervisor_email"] if c in df.columns]
            if cols:
                out = (
                    df[cols]
                    .dropna(subset=["supervisor_name"])
                    .drop_duplicates()
                    .sort_values(by="supervisor_name")
                    .to_dict(orient="records")
                )
                if out:
                    return out
    except Exception:
        pass

    # 2) Fallback to global list from backend /supervisors (names only)
    try:
        r = requests.get(f"{API_BASE}/supervisors", timeout=10)
        r.raise_for_status()
        sup = r.json() or []  # [{'supervisor_name': '...'}]
        # normalize to include email key for UI consistency
        return [
            {"supervisor_name": s.get("supervisor_name", ""), "supervisor_email": s.get("supervisor_email", "")}
            for s in sup if s.get("supervisor_name")
        ]
    except Exception:
        return []
    
def get_staff_records(staff_id: int) -> list[dict]:
    """Fetch all records for the current staff member."""
    me = _me_name()
    try:
        r = requests.get(f"{API_BASE}/api/staff/{requests.utils.quote(me)}/records", timeout=15)
        r.raise_for_status()
        return r.json() or []
    except Exception:
        return []


# -------------------- READS --------------------

# to replace with GET/events to fetch all approved/pending/expired events for calendar
def get_balance(staff_id: int):
    me = _me_name()
    r = requests.get(f"{API_BASE}/api/staff/{requests.utils.quote(me)}/balance", timeout=10)
    r.raise_for_status()
    data = r.json()
    
    # Handle both old and new response formats
    return {
        "earned": float(data.get("earned_hours") or data.get("earned", 0)),
        "used": float(data.get("used_hours") or data.get("used", 0)),
        "remaining": float(data.get("remaining_hours") or data.get("remaining", 0)),
        "earned_hours": float(data.get("earned_hours") or data.get("earned", 0)),
        "used_hours": float(data.get("used_hours") or data.get("used", 0)),
        "total_approved_claims": float(data.get("total_approved_claims", 0)),
        "remaining_hours": float(data.get("remaining_hours") or data.get("remaining", 0)),
        "balance": float(data.get("balance", 0)),
        "expired_hours": float(data.get("expired_hours", 0)),
        "total_non_expired_hours": float(data.get("total_non_expired_hours", 0)),
        "claimable_hours": float(data.get("claimable_hours", 0)),
        "overclaimed_hours": float(data.get("overclaimed_hours", 0)),
        "fifo_breakdown": data.get("fifo_breakdown", []),
        "expiring_soon": data.get("expiring_soon", []),
    }

def get_calendar_events(staff_id: int):
    """Fetch all calendar events for the staff member including earned hours, time off, and expiry markers."""
    me = _me_name()
    r = requests.get(f"{API_BASE}/api/staff/{requests.utils.quote(me)}/records", timeout=15)
    r.raise_for_status()
    recs = r.json()
    
    # Get capacity data
    capacity_data = get_calendar_capacity()
    fully_booked_dates = set(capacity_data.get("fully_booked_dates", []))
    
    events = []
    
    # Add fully booked date markers
    for date_str in fully_booked_dates:
        events.append({
            "title": f"{STATUS_MAP['FullyBooked']['icon']} Fully Booked",
            "start": date_str,
            "color": STATUS_MAP["FullyBooked"]["color"],
            "status": "FullyBooked",
        })
        
    for rec in recs:
        status = rec.get("approval_status", "Pending")
        hours_earned = rec.get("hours_earned")
        date_earned = rec.get("date_earned")
        expiry_date = rec.get("expiry_date")

        # Earned credits → on date_earned
        if hours_earned and date_earned:
            # Build title with status indicator
            icon = STATUS_MAP.get(status, STATUS_MAP["Pending"])["icon"]
            title = f"{icon} Earned {hours_earned}h"
            
            events.append({
                "title": title,
                "start": pd.to_datetime(date_earned).strftime(DATE_FMT),
                "color": status_color(status),
                "status": status,
            })

        # Only show expiry markers for approved credits
        if hours_earned and expiry_date and status == "Approved":
            events.append({
                "title": f"{STATUS_MAP['Expiring']['icon']} Expiry {hours_earned}h",
                "start": pd.to_datetime(expiry_date).strftime(DATE_FMT),
                "color": STATUS_MAP["Expiring"]["color"],
                "status": "Expiring",
            })

        # Time off events
        if (rec.get("request_type") or "").strip() == "Apply for time off":
            start = rec.get("start_date")
            end = rec.get("end_date")
            
            if start:
                start_fmt = _fmt_date_YMD(start)
                if start_fmt:
                    hrs = rec.get("hours_to_clear_num")
                    
                    # Build title with status indicator
                    icon = STATUS_MAP.get(status, STATUS_MAP["Pending"])["icon"]
                    title = f"{icon} Time Off"
                    
                    try:
                        if hrs is not None:
                            title += f" {float(hrs):.1f}h"
                    except Exception:
                        pass
                    
                    # Single day event
                    if not end or start == end:
                        events.append({
                            "title": title,
                            "start": start_fmt,
                            "color": status_color(status),
                            "status": status,
                        })
                    # Multi-day event  
                    else:
                        end_fmt = _fmt_date_YMD(end)
                        if end_fmt:
                            events.append({
                                "title": title,
                                "start": start_fmt,
                                "end": end_fmt,
                                "color": status_color(status),
                                "status": status,
                            })

    return events

# to replace with GET/events?date=YYYY-MM-DD to fetch dday-specific events
def get_day_events_df(staff_id: int, day: _date):
    me = _me_name()
    r = requests.get(f"{API_BASE}/api/staff/{requests.utils.quote(me)}/records", timeout=15)
    r.raise_for_status()
    recs = r.json()
    ds = day.strftime(DATE_FMT)
    rows = []

    for rec in recs:
        status = rec.get("approval_status", "Pending")
        supervisor = rec.get("supervisor_name", "") or ""
        description = rec.get("leave_description", "") or ""

        # Earned on selected day
        if rec.get("date_earned"):
            d = pd.to_datetime(rec["date_earned"]).strftime(DATE_FMT)
            if d == ds:
                rows.append({
                    "date": ds,
                    "type": "Extra Work",
                    "hours": float(rec.get("hours_earned") or 0),
                    "status": status,
                    "supervisor": supervisor,
                    "description": description,
                    "expiry_date": pd.to_datetime(rec["expiry_date"]).strftime(DATE_FMT)
                    if rec.get("expiry_date") else "",
                    "start_time": "",
                    "end_time": ""
                })

        # Expiry on selected day
        if rec.get("expiry_date"):
            d = pd.to_datetime(rec["expiry_date"]).strftime(DATE_FMT)
            if d == ds:
                rows.append({
                    "date": ds,
                    "type": "Expiry",
                    "hours": float(rec.get("hours_earned") or 0),
                    "status": "ExpiringSoon",
                    "supervisor": "",
                    "description": "",
                    "expiry_date": "",
                    "start_time": "",
                    "end_time": ""
                })
        
        # --- Time Off on selected day (using start_date/end_date) ---
        if (rec.get("request_type") or "").strip() == "Apply for time off":
            start = rec.get("start_date")
            end = rec.get("end_date")
            start_fmt = _fmt_date_YMD(start) if start else None
            end_fmt = _fmt_date_YMD(end) if end else None
            
            # Check if the selected day falls within the time-off period
            if start_fmt and end_fmt:
                # Multi-day time off that includes the selected day
                if start_fmt <= ds <= end_fmt:
                    rows.append({
                        "date": ds, "type": "Time Off",
                        "hours": float(rec.get("hours_to_clear_num") or 0),
                        "status": status, "supervisor": supervisor,
                        "description": description,
                        "expiry_date": "", "start_time": "", "end_time": ""
                    })
            elif start_fmt == ds:
                # Single day time off on the selected day
                rows.append({
                    "date": ds, "type": "Time Off",
                    "hours": float(rec.get("hours_to_clear_num") or 0),
                    "status": status, "supervisor": supervisor,
                    "description": description,
                    "expiry_date": "", "start_time": "", "end_time": ""
                })

    # return pd.DataFrame(rows)


# -------------------- WRITES --------------------

# to replace with POST /extra_work to submit extra duty record to execute the HTTP request
# this function now implements the backend request
def create_extra_work(payload: dict):
    """
    POST /api/staff/<staff_id>/extra_work
    Required: hours_earned (float), date_earned (YYYY-MM-DD)
    Optional: supervisor_name, supervisor_email, responder_email, expiry_date, leave_description
    """
    
    me = _me_name()
    
    hours_earned = float(payload["hours_earned"])
    date_earned = _norm_date_yyyy_mm_dd(payload["date_earned"])
    supervisor_name = payload.get("supervisor_name", "")
    supervisor_email = payload.get("supervisor_email", "")
    responder_email = payload.get("responder_email", "")
    expiry_date = _norm_date_yyyy_mm_dd(payload.get("expiry_date"))

    # If you want to auto-compute expiry (+90 days) when not provided:
    if expiry_date is None and date_earned:
        try:
            expiry_date = add_months(_dt.strptime(date_earned, "%Y-%m-%d").date(), 3).strftime("%Y-%m-%d")
        except Exception as e:
            expiry_date = None

    body = {
        "hours_earned": hours_earned,
        "date_earned": date_earned,
        "supervisor_name": supervisor_name,
        "supervisor_email": supervisor_email,
        "responder_email": responder_email,
        "expiry_date": expiry_date,
        "leave_description": payload.get("leave_description", ""),
        "start_time": payload.get("start_time"),  
        "end_time": payload.get("end_time"),      
    }

    url = f"{API_BASE}/api/staff/{requests.utils.quote(me)}/extra_work"

    try:
        resp = requests.post(url, json=body, timeout=15)
        if not resp.ok:
            # Try to extract clear error details
            try:
                err = resp.json()
            except Exception:
                err = {"error": resp.text or "HTTP error"}
            return {
                "ok": False,
                "status": resp.status_code,
                "message": err.get("message") or err.get("error") or "HTTP request failed",
                "details": err,
            }
        return resp.json()  # {"message": "...", "id": <new_id>}
    
    except requests.RequestException as e:
        return {"ok": False, "error": "NETWORK_ERROR", "message": str(e)}


# to replace with POST /timeoff to submit time-off request
def create_timeoff(payload: dict):
    """
    POST /api/staff/<staff_id>/time_off
    Required: hours_to_clear_num (int/float), date_to_clear (YYYY-MM-DD)
    Optional: hours_to_clear, start_date, end_date, supervisor_name, supervisor_email, responder_email
    """
    me = _me_name()
    hours_to_clear_num = float(payload["hours_to_clear_num"])
    date_to_clear = _norm_date_yyyy_mm_dd(payload["date_to_clear"])

    body = {
        "hours_to_clear": payload.get("hours_to_clear", ""),  # "Full Day"/"AM"/"PM"/"4 Hours"
        "hours_to_clear_num": hours_to_clear_num,
        "date_to_clear": date_to_clear,
        "start_date": _norm_date_yyyy_mm_dd(payload.get("start_date")),
        "end_date": _norm_date_yyyy_mm_dd(payload.get("end_date")),
        "start_time": payload.get("start_time"),  # ← THIS LINE
        "end_time": payload.get("end_time"),      # ← THIS LINE
        "supervisor_name": payload.get("supervisor_name", ""),
        "supervisor_email": payload.get("supervisor_email", ""),
        "responder_email": payload.get("responder_email", ""),
    }

    url = f"{API_BASE}/api/staff/{requests.utils.quote(me)}/time_off"
    try:
        resp = requests.post(url, json=body, timeout=15)
        resp.raise_for_status()
        return resp.json()  # {"message": "...", "id": <new_id>}
    except requests.HTTPError as e:
        try:
            return {"ok": False, **resp.json()}
        except Exception:
            return {"ok": False, "error": "HTTP_ERROR", "message": str(e)}
    except Exception as e:
        return {"ok": False, "error": "NETWORK_ERROR", "message": str(e)}


# TIME OFF CAP PER DAY REMOVED BECAUSE NO BE SUPPORT YET
def get_calendar_capacity(start_date=None, end_date=None):
    """
    Fetch dates that are fully booked.
    Returns: {"max_capacity": int, "fully_booked_dates": [list of date strings]}
    """
    params = {}
    if start_date:
        params["start_date"] = start_date.strftime("%Y-%m-%d") if isinstance(start_date, _date) else start_date
    if end_date:
        params["end_date"] = end_date.strftime("%Y-%m-%d") if isinstance(end_date, _date) else end_date
    
    try:
        r = requests.get(f"{API_BASE}/api/calendar/capacity", params=params, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        print(f"Error fetching calendar capacity: {e}")
        return {"max_capacity": 2, "fully_booked_dates": []}
    

def send_extra_work(payload, staff_id):
    """Send the payload to Flask backend via POST request."""
    url = f"{API_URL}/{staff_id}/extra_work"
    try:
        response = requests.post(url, json=payload)
        return response.json()
    except Exception as e:
        return {"ok": False, "error": str(e)}
    
# -------------------- PATCH --------------------
def cancel_pending_request(record_id: int):
    """
    Cancel a pending request by ID.
    PATCH /api/records/<record_id>/cancel
    """
    url = f"{API_BASE}/api/records/{record_id}/cancel"
    
    try:
        resp = requests.patch(url, timeout=15)
        
        if not resp.ok:
            try:
                err = resp.json()
            except Exception:
                err = {"error": resp.text or "HTTP error"}
            
            return {
                "ok": False,
                "message": err.get("message") or err.get("error") or "Failed to cancel request"
            }
        
        result = resp.json()
        return {"ok": True, "message": result.get("message", "Request cancelled successfully")}
        
    except requests.RequestException as e:
        return {"ok": False, "error": "NETWORK_ERROR", "message": str(e)}
    

    #LOGIN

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
            if "session" not in _http().cookies.get_dict():
                _http().get(f"{base}/", timeout=10)
            if "session" in _http().cookies.get_dict():
                st.session_state.logged_in = True
                st.session_state.username = username
                st.session_state.role = "supervisor"
                return True, "Login successful."
            return False, "Login did not return a session cookie."
        except Exception as e:
            return False, f"Login error: {e}"
