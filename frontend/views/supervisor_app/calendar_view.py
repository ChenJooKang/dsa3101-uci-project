# calendar_view.py — grey out full days but still view who’s on leave
from __future__ import annotations
import streamlit as st
import pandas as pd
import datetime as dt
from calendar import monthrange
from typing import Dict, List, Tuple

from helpers import api_get, fmt_date  # fmt_date is optional; remove if not used

# ------------------------
# Helpers
# ------------------------
def _first_of_month(ref: dt.date) -> dt.date:
    return ref.replace(day=1)

def _month_bounds(ref: dt.date) -> Tuple[dt.date, dt.date]:
    first = _first_of_month(ref)
    last_day = monthrange(first.year, first.month)[1]
    return first, first.replace(day=last_day)

def _daterange(d0: dt.date, d1: dt.date):
    cur = d0
    while cur <= d1:
        yield cur
        cur = cur + dt.timedelta(days=1)

def _valid_row(row) -> bool:
    # We count APPROVED "Apply for time off" by default
    t = str(row.get("Type", "")) or str(row.get("request_type", ""))
    status = str(row.get("status", "")) or str(row.get("approval_status", ""))
    if "apply" not in t.lower():
        return False
    return status.strip().lower() == "approved"

def _parse_date(x):
    try:
        return pd.to_datetime(x, errors="coerce").date()
    except Exception:
        return None

def _collect_daily(RAW: pd.DataFrame, month_start: dt.date, month_end: dt.date) -> Dict[dt.date, List[dict]]:
    """Return {date: [rows]} for approved apply requests overlapping the month window."""
    if RAW is None or RAW.empty:
        return {}

    df = RAW.copy()
    # Unify columns
    df["From"] = df.get("From", df.get("start_date"))
    df["To"]   = df.get("To",   df.get("end_date"))
    df["Employee"] = df.get("Employee", df.get("staff_name"))

    df = df[df.apply(_valid_row, axis=1)].copy()
    if df.empty:
        return {}

    df["From_d"] = df["From"].apply(_parse_date)
    df["To_d"]   = df["To"].apply(_parse_date)
    df = df.dropna(subset=["From_d", "To_d"])
    if df.empty:
        return {}

    out: Dict[dt.date, List[dict]] = {}
    for _, r in df.iterrows():
        start = max(r["From_d"], month_start)
        end   = min(r["To_d"],   month_end)
        if start > end:
            continue
        for d in _daterange(start, end):
            out.setdefault(d, []).append({
                "name": r.get("Employee") or r.get("staff_name") or "Unknown",
                "req_id": r.get("Req ID") or r.get("id"),
                "desc": r.get("Leave Description") or r.get("leave_description") or "",
            })
    return out

@st.cache_data(show_spinner=False, ttl=300)
def _fetch_max_per_day_cached() -> int | None:
    """
    Try once to fetch config from backend.
    Accepts dict or list-of-dicts; returns int or None on failure.
    """
    try:
        cfg = api_get("/api/management/config")
        if isinstance(cfg, dict):
            pool = [cfg]
        elif isinstance(cfg, list):
            pool = cfg
        else:
            pool = []
        for c in pool:
            for k in ("max_off_per_day", "max_per_day", "max_headcount_per_day", "capacity_per_day"):
                v = c.get(k)
                if isinstance(v, (int, float)) and v > 0:
                    return int(v)
    except Exception as e:
        st.session_state["last_config_error"] = str(e)
    return None

def _effective_max_per_day(default_fallback: int = 2) -> int:
    """
    Resolve max/day in this order:
    1) Backend (cached)  2) Sidebar override  3) Default fallback
    """
    v = _fetch_max_per_day_cached()
    if isinstance(v, int) and v > 0:
        return v
    ov = st.session_state.get("override_max_per_day")
    if isinstance(ov, (int, float)) and ov > 0:
        return int(ov)
    return int(default_fallback)

# ------------------------
# UI
# ------------------------
def render(RAW: pd.DataFrame):
    st.header("📅 Team Calendar")

    # ---- CSS (once) ----
    if "cal_css_injected" not in st.session_state:
        st.markdown(
            """
            <style>
            .cal-tile {
                background:#ffffff;
                border:1px solid #ddd;
                border-radius:10px;
                padding:10px 10px 8px 10px;
                min-height:110px;
                color:#222;
            }
            .cal-tile.full {
                background:#e9ecef;   /* GREY */
                color:#444;
                opacity:0.92;
            }
            .cal-tile.outside {
                background:#f7f7f7;
                color:#999;
            }
            .cal-header { font-weight:600; }
            .cal-count { font-size:12px; }
            .badge-full { color:#c00; font-weight:700; font-size:12px; }
            </style>
            """,
            unsafe_allow_html=True,
        )
        st.session_state.cal_css_injected = True

    # Which month to show
    ref: dt.date = st.session_state.get("cal_ref") or dt.date.today()

    # Controls
    c1, c2, c3, c4 = st.columns([1, 2, 1, 2])
    with c1:
        if st.button("← Prev"):
            prev_m = (ref.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
            st.session_state["cal_ref"] = prev_m
            st.rerun()
    with c2:
        st.caption(f"Viewing: **{ref.strftime('%B %Y')}**")
    with c3:
        if st.button("Next →"):
            mdays = monthrange(ref.year, ref.month)[1]
            next_m = (ref.replace(day=mdays) + dt.timedelta(days=1)).replace(day=1)
            st.session_state["cal_ref"] = next_m
            st.rerun()
    with c4:
        max_per_day = _effective_max_per_day()
        st.metric("Max headcount/day", max_per_day)
        if "last_config_error" in st.session_state:
            st.caption("⚠️ Using fallback capacity (config API error).")
        try:
            max_per_day = int(max_per_day)
        except Exception:
            max_per_day = 2
        st.metric("Max headcount/day", max_per_day)

    month_start, month_end = _month_bounds(ref)
    daily = _collect_daily(RAW, month_start, month_end)  # {date: [rows]}
    daily_counts = {d: int(len(rows)) for d, rows in daily.items()}
    full_days = {d for d, cnt in daily_counts.items() if cnt >= max_per_day}

    # Headers (Mon..Sun)
    header_cols = st.columns(7)
    for i, lab in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
        header_cols[i].markdown(f"**{lab}**")

    # Grid start (Monday)
    first_weekday = _first_of_month(ref).weekday()  # Mon=0
    grid_start = month_start - dt.timedelta(days=first_weekday)

    # 6 weeks
    for week in range(6):
        cols = st.columns(7)
        for i in range(7):
            day = grid_start + dt.timedelta(days=week * 7 + i)
            in_month = (day.month == ref.month)
            count = daily_counts.get(day, 0)

            # classes
            classes = ["cal-tile"]
            if not in_month:
                classes.append("outside")
            if day in full_days:
                classes.append("full")
            cls = " ".join(classes)

            # tile body
            with cols[i]:
                st.markdown(
                    f"""
                    <div class="{cls}">
                      <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div class="cal-header">{day.day}</div>
                        <div class="cal-count">{count} / {max_per_day}</div>
                      </div>
                      <div style="margin-top:6px; font-size:12px;">
                        {"<span class='badge-full'>FULL</span>" if day in full_days else "&nbsp;"}
                      </div>
                    """,
                    unsafe_allow_html=True,
                )

                names = [r["name"] for r in daily.get(day, [])]
                if names:
                    inline = ", ".join(names[:2]) + (" …" if len(names) > 2 else "")
                    st.caption(f"👥 {inline}")

                    with st.popover("View"):
                        st.write(f"**{day.strftime('%a, %d %b %Y')}**")
                        for r in daily.get(day, []):
                            rid = r.get("req_id", "—")
                            nm = r.get("name", "Unknown")
                            desc = r.get("desc") or ""
                            st.markdown(f"- **{nm}** (#{rid})" + (f" — _{desc}_" if desc else ""))

                st.markdown("</div>", unsafe_allow_html=True)
