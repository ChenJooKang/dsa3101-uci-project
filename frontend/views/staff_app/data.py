# This file handles data fetching — all communication with backend.

import streamlit as st
from datetime import date
import pandas as pd
from .helpers import (
    DATE_FMT, today, parse_date, add_months, days_until,
    status_color, STATUS_MAP, COLOR_PALETTE, today
)
from datetime import timedelta

# holds all the mock database logic (to be replaced by API calls later)
def ensure_db():
    if "db" not in st.session_state:
        st.session_state.db = {"earned": [], "claims": [], "next_id": 1}

def DB():
    return st.session_state.db

def _new_id():
    db = DB()
    nid = db["next_id"]
    db["next_id"] += 1
    return nid

# to be removed after connecting with real backend
# Need to add GET /api/supervisors to fetch supervisor dynamically once backend API integrated
def seed_data(staff_id: int):
    db = DB()
    if db["earned"] or db["claims"]:
        return
    d1 = today().replace(day=2)
    d2 = today().replace(day=min(10, 28))
    # Hardcoded dates
    work_date = today() - timedelta(days=7)         # 1 week ago
    approval_date = today() - timedelta(days=6)     # 6 days ago
    expiry_date = approval_date + timedelta(days=90)

    db["earned"].append({
        "id": _new_id(), "staff_id": staff_id, "date": work_date, "hours": 3.0,
        "status": "Approved",
        "approval_date": approval_date,
        "expiry_date": expiry_date,
        "supervisor": "Jane Doe", "description": "Event duty",
        "start_time": "18:00", "end_time": "20:00" }
    )
    
    db["earned"].append({
        "id": _new_id(), "staff_id": staff_id, "date": d2, "hours": 2.5,
        "status": "Pending", "expiry_date": add_months(d2, 3),
        "supervisor": "John Tan", "description": "Open house",
        "start_time": "18:00", "end_time": "20:00"
    })
    d3 = today().replace(day=min(18, 28))
    db["claims"].append({
        "id": _new_id(), "staff_id": staff_id, "date": d3, "duration_hours": 2.0,
        "status": "Approved", "supervisor": "Jane Doe", "reason": "Errand",
        "start_time": "18:00", "end_time": "20:00"
    })

# # to replace with GET /balance 
# def get_balance(staff_id: int):
#     db = DB()
#     earned = sum(e["hours"] for e in db["earned"] if e["staff_id"]==staff_id and e["status"]=="Approved")
#     used   = sum(c["duration_hours"] for c in db["claims"] if c["staff_id"]==staff_id and c["status"]=="Approved")
#     remaining = max(0.0, earned - used)
#     expiring = []
#     for e in db["earned"]:
#         if e["staff_id"]==staff_id and e["status"] in {"Approved","Pending"}:
#             dl = days_until(e["expiry_date"])
#             if 0 <= dl <= 14:
#                 expiring.append({"hours": e["hours"], "date": e["expiry_date"].strftime(DATE_FMT),
#                                  "days_left": dl, "status": e["status"]})
#     return {"earned": round(earned,2), "used": round(used,2),
#             "remaining": round(remaining,2), "expiring_soon": expiring}
def compute_expiry(e):
    approval_base = e.get("approval_date", e["date"])
    return approval_base + timedelta(days=90)

def get_balance(staff_id: int):
    db = DB()
    earned = sum(e["hours"] for e in db["earned"] if e["staff_id"]==staff_id and e["status"]=="Approved")
    used   = sum(c["duration_hours"] for c in db["claims"] if c["staff_id"]==staff_id and c["status"]=="Approved")
    remaining = max(0.0, earned - used)
    expiring = []
    for e in db["earned"]:
        if e["staff_id"] == staff_id and e["status"] in {"Approved", "Pending"}:
            expiry_base = e.get("approval_date", e["date"])
            expiry_date = expiry_base + timedelta(days=90)
            dl = days_until(expiry_date)
            if 0 <= dl <= 90:
                expiring.append({
                    "hours": e["hours"],
                    "date": expiry_date.strftime(DATE_FMT),
                    "days_left": dl,
                    "status": e["status"]
                })

    return {
    "earned": round(earned, 2),
    "used": round(used, 2),
    "remaining": round(remaining, 2),
    "expiring_soon": expiring
}

# ---- Capacity limit for time-off ----
DAILY_TIMEOFF_LIMIT = 2

def timeoff_count_on(day: date) -> int:
    db = DB()
    return sum(1 for c in db["claims"] if c["date"] == day and c.get("status") in {"Pending", "Approved"})

# to replace with GET /check_capacity?date=YYYY-MM-DD to check backend if date is full
def day_is_full(day: date) -> bool:
    return timeoff_count_on(day) >= DAILY_TIMEOFF_LIMIT

# ---- Calendar events & day details ----
# to replace with GET/events to fetch all approved/pending/expired events for calendar
def get_calendar_events(staff_id: int):
    db = DB()
    events = []
    for e in db["earned"]:
        if e["staff_id"] != staff_id: 
            continue
        label_status = "(pending)" if e["status"] == "Pending" else ""
        events.append({
            "title": f"💼 Earned {e['hours']}h {label_status}".strip(),
            "start": e["date"].strftime(DATE_FMT),
            "color": status_color(e["status"]),
        })
        exp_label = "🕓 Expiry " + (f"(pending) {e['hours']}h" if e["status"]=="Pending" else f"{e['hours']}h")
        events.append({
            "title": exp_label,
            "start": e["expiry_date"].strftime(DATE_FMT),
            "color": COLOR_PALETTE["expiring_soon"],
        })
    for c in db["claims"]:
        if c["staff_id"] != staff_id: 
            continue
        events.append({
            "title": f"{STATUS_MAP[c['status']]['icon']} Time Off {c['duration_hours']}h",
            "start": c["date"].strftime(DATE_FMT),
            "color": status_color(c["status"])
        })
    # fully-booked flags (global)
    counts = {}
    for c in db["claims"]:
        if c.get("status") in {"Pending", "Approved"}:
            counts[c["date"]] = counts.get(c["date"], 0) + 1
    for d, cnt in counts.items():
        if cnt >= DAILY_TIMEOFF_LIMIT:
            fb = STATUS_MAP["FullyBooked"]
            events.append({"title": f"{fb['icon']} Fully booked ({cnt}/{DAILY_TIMEOFF_LIMIT})",
                           "start": d.strftime(DATE_FMT), "color": fb["color"]})
    return events

# to replace with GET/events?date=YYYY-MM-DD to fetch dday-specific events
def get_day_events_df(staff_id: int, day: date):
    db = DB()
    rows = []
    ds = day.strftime(DATE_FMT)
    for e in db["earned"]:
        if e["staff_id"]==staff_id and e["date"].strftime(DATE_FMT)==ds:
            rows.append({
                "date": ds, "type":"Extra Work", "hours": e["hours"], "status": e["status"],
                "supervisor": e.get("supervisor",""), "description": e.get("description",""),
                "expiry_date": e["expiry_date"].strftime(DATE_FMT),
                "start_time": e.get("start_time",""), "end_time": e.get("end_time",""),
            })
        if e["staff_id"]==staff_id and e["expiry_date"].strftime(DATE_FMT)==ds:
            rows.append({
                "date": ds, "type":"Expiry", "hours": e["hours"], "status": "ExpiringSoon",
                "supervisor": "", "notes": "", "expiry_date": "", "start_time": "", "end_time": "",
            })
    for c in db["claims"]:
        if c["staff_id"]==staff_id and c["date"].strftime(DATE_FMT)==ds:
            rows.append({
                "date": ds, "type":"Time Off", "hours": c["duration_hours"], "status": c["status"],
                "supervisor": c.get("supervisor",""), "description": c.get("reason",""),
                "expiry_date": "", "start_time": c.get("start_time",""), "end_time": c.get("end_time",""),
            })
    return pd.DataFrame(rows)

# ---- Create records ----
# to replace with POST /extra_work to submit extra duty record to execute the HTTP request
# this function now implements the backend request
def create_extra_work(payload: dict):
    db = DB()
    d = parse_date(payload["date_done"])
    hours = float(payload["hours"])
    rec = {
        "id": _new_id(), "staff_id": payload["staff_id"], "date": d,
        "hours": hours, "status": "Pending",
        "expiry_date": add_months(d, 3),
        "supervisor": payload.get("supervisor",""), "description": payload.get("description",""),
        "start_time": payload.get("start_time",""), "end_time": payload.get("end_time",""),
    }
    db["earned"].append(rec)
    return {"ok": True, "record_id": rec["id"], "expiry_date": rec["expiry_date"].strftime(DATE_FMT)}

# to replace with POST /timeoff to submit time-off request
def create_timeoff(payload: dict):
    db = DB()
    d = parse_date(payload["date"])
    if day_is_full(d):
        return {"ok": False, "error": "LIMIT",
                "message": f"Fully booked: {d.strftime(DATE_FMT)} ({timeoff_count_on(d)}/{DAILY_TIMEOFF_LIMIT})."}
    duration = float(payload["duration_hours"])
    rec = {
        "id": _new_id(), "staff_id": payload["staff_id"], "date": d,
        "duration_hours": duration, "status": "Pending",
        "supervisor": payload.get("supervisor",""), "reason": payload.get("reason",""),
        "start_time": payload.get("start_time",""), "end_time": payload.get("end_time",""),
    }
    db["claims"].append(rec)
    return {"ok": True, "claim_id": rec["id"], "status": "Pending"}

# replace w ith POST /approve_extra_work to approve an extra work record
def approve_extra_work(record_id: int):
    db = DB()
    for rec in db["earned"]:
        if rec["id"] == record_id:
            rec["status"] = "Approved"
            rec["approval_date"] = today()  # or any date
            rec["expiry_date"] = add_months(today(), 3)
            return {"ok": True}
    return {"ok": False, "error": "Not found"}