# no backend dependencies here, just UI support

import streamlit as st
from datetime import datetime, date, time as dtime
from dateutil.relativedelta import relativedelta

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
    # Normalize status string
    status_key = status.strip() if status else "Pending"
    
    # Get color from STATUS_MAP, default to pending
    return STATUS_MAP.get(status_key, STATUS_MAP["Pending"])["color"]

def status_icon(status: str) -> str:
    """Return icon based on approval status."""
    status_key = status.strip() if status else "Pending"
    return STATUS_MAP.get(status_key, STATUS_MAP["Pending"])["icon"]

def legend(compact: bool = False):
    """Render a legend for status colors and icons."""

    st.markdown("**Legend**")
    for name, d in STATUS_MAP.items():
        st.markdown(f"{d['icon']} **{name}**", unsafe_allow_html=True)
        st.markdown(
            f"<div style='height:6px;background:{d['color']};margin-bottom:4px;'></div>",
            unsafe_allow_html=True,
        )

# ---- Dates / formatting ----
DATE_FMT = "%Y-%m-%d"

def today():
    """Return today's date."""

    return datetime.today().date()

def parse_date(s: str):
    """Parse a date string in YYYY-MM-DD format to a date object."""

    return datetime.strptime(s, DATE_FMT).date()

def add_months(d: date, months=3) -> date:
    """Add months to a date object and return the new date."""

    return (datetime.combine(d, dtime()) + relativedelta(months=months)).date()

def days_until(d: date) -> int:
    """Return number of days from today until date d."""

    return (d - today()).days

def within_working_hours(start_t: dtime, end_t: dtime, start_hour=8, end_hour=18):
    """Check if given start and end times are within working hours."""

    start_ok = (start_t.hour*60 + start_t.minute) >= start_hour*60
    end_ok   = (end_t.hour*60   + end_t.minute)   <= end_hour*60
    return start_ok and end_ok and (datetime.combine(today(), end_t) > datetime.combine(today(), start_t))

def fmt_ampm(hhmm: str) -> str:
    """Format HH:MM string to 12-hour AM/PM format."""

    if not hhmm:
        return ""
    try:
        h, m = map(int, hhmm.split(":")[:2])
        t = dtime(h, m)
        return t.strftime("%I:%M %p").lstrip("0")
    except Exception:
        return hhmm
    
def format_time_12hr(time_str):
    """
    Convert 24-hour time string to 12-hour AM/PM format.
    Examples: "18:00:00" -> "6:00 PM", "09:30:00" -> "9:30 AM"
    """
    if not time_str or time_str in ("", "None", None, "—"):
        return "—"
    
    try:
        # Parse the time string (assuming HH:MM:SS format)
        if isinstance(time_str, str) and ":" in time_str:
            parts = time_str.split(":")
            hour = int(parts[0])
            minute = int(parts[1])
            
            # Convert to 12-hour format
            period = "AM" if hour < 12 else "PM"
            hour_12 = hour % 12
            if hour_12 == 0:
                hour_12 = 12
            
            return f"{hour_12}:{minute:02d} {period}"
        else:
            return str(time_str)
    except Exception:
        return str(time_str) if time_str else "—"

# ---- Success or failed request pop up msg instead of dismiss button ----
def set_notice(scope: str, kind: str, msg: str):
    """Show a toast notification - no dismiss button needed, auto-disappears"""
    icon_map = {
        "success": "✅",
        "error": "❌", 
        "warning": "⚠️",
        "info": "ℹ️"
    }
    icon = icon_map.get(kind, "ℹ️")
    st.toast(f"{icon} {msg}", icon=icon)

def clear_notice(scope: str):
    """Clear any existing notice - no action needed with toasts."""

    pass  # Not needed with toasts

def show_notice(scope: str, *, in_form: bool = False):
    """Display the notice - no action needed with toasts."""
    
    pass  # Not needed with toasts - messages show immediately


from datetime import datetime as _dt

def http_dt_to_date(s: str):
    """Convert BE/Flask-style dates to date(); returns None on failure."""
    if not s:
        return None
    for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return _dt.strptime(s, fmt).date()
        except Exception:
            pass
    try:
        # last resort—let pandas or fromisoformat try (if you import them)
        return _dt.fromisoformat(s.replace("Z","+00:00")).date()
    except Exception:
        return None