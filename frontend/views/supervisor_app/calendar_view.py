# calendar_view.py
import re
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta, date
from calendar import monthrange
from helpers import build_events, fmt_date, fmt1, to_abs_url  # reuse global helpers

def _clean_html(s) -> str:
    """Remove HTML tags to prevent injection."""
    return re.sub(r"<[^>]*>", "", "" if s is None else str(s))

def _week_start(d: date) -> date:
    """Return Monday as start of week."""
    return d - timedelta(days=d.weekday())


# ---------- main render ----------
def render(RAW: pd.DataFrame):
    st.header("📅 Calendar")

    # ---- Month / Year controls ----
    with st.container():
        cols = st.columns([1, 1, 2])
        _today = datetime.today()

        # Expanded ±10-year range
        years = list(range(_today.year - 10, _today.year + 11))
        month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                       "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

        sel_year = cols[0].selectbox("Year", years, index=years.index(_today.year))
        sel_month_label = cols[1].selectbox("Month", month_names, index=_today.month - 1)
        sel_month = month_names.index(sel_month_label) + 1

        month_start = datetime(sel_year, sel_month, 1)
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        st.write(f"**Showing:** {month_start.strftime('%B %Y')}")

    # backward compatibility
    reference_date = month_start.date()

    # ---- Data Prep ----
    if RAW is None or RAW.empty:
        df = pd.DataFrame(columns=["Employee", "Type", "From", "To", "status", "Created"])
    else:
        df = RAW.copy()

    # ensure consistent datetime columns
    for c in ["From", "To", "Created", "Expiry"]:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")

    # keep approved requests only
    status_col = "status" if "status" in df.columns else ("Status" if "Status" in df.columns else None)
    if status_col:
        df = df[df[status_col].astype(str).str.lower().eq("approved")]

    # filter events that overlap selected month
    def overlaps_month(row):
        s, e = row.get("From"), row.get("To")
        if pd.isna(s) and pd.isna(e): return False
        if pd.isna(s): return e >= month_start
        if pd.isna(e): return s <= month_end
        return ((s >= month_start) & (s <= month_end)) or \
               ((e >= month_start) & (e <= month_end)) or \
               ((s <= month_start) & (e >= month_end))

    cal_df = df[df.apply(overlaps_month, axis=1)] if not df.empty else df.copy()

    # build events using shared helper
    ev_all = build_events(cal_df) if not cal_df.empty else pd.DataFrame(columns=["Day"])
    if "Day" not in ev_all.columns:
        ev_all["Day"] = pd.to_datetime(ev_all["From"], errors="coerce").dt.date

    per_day_counts = ev_all.groupby("Day").size().to_dict() if not ev_all.empty else {}
    CAP = int(st.session_state.get("max_off_per_day", 3))

    # view mode
    try:
        granularity = st.segmented_control("View", options=["Month", "Week", "Day"], default="Month")
    except Exception:
        granularity = st.radio("View", ["Month", "Week", "Day"], index=0, horizontal=True)

    if granularity in {"Week", "Day"}:
        default_focus = max(min(date.today(), month_end.date()), month_start.date())
        focus_day = st.date_input("Focus date", value=default_focus, min_value=month_start.date(), max_value=month_end.date())
    else:
        focus_day = None

    # ---------- render event chips ----------
    def render_event_chip(rr: pd.Series):
        emp = _clean_html(rr.get("Employee", "—"))
        typ = _clean_html(rr.get("Type", "—"))
        frm = rr.get("From")
        to = rr.get("To")
        att = rr.get("attachment_url")
        att = to_abs_url(att) if att else None

        with st.container():
            st.markdown(
                f"""
                <div style="
                    border:1px solid #e5e7eb;
                    border-radius:12px;
                    padding:10px 12px;
                    margin-bottom:8px;
                    background:#fff;">
                    <div style="font-weight:600; margin-bottom:2px;">{emp} — {typ}</div>
                    <div style="font-size:0.92rem; color:#374151;">
                        {fmt_date(frm)} → {fmt_date(to)}
                    </div>
                    <div style="font-size:0.82rem; color:#6b7280;">
                        Status: {_clean_html(rr.get("status", "—"))}
                    </div>
                    {"<div style='margin-top:6px'><a href='"+att+"' target='_blank'>📎 Attachment</a></div>" if att else ""}
                </div>
                """,
                unsafe_allow_html=True,
            )

    # ---------- render by granularity ----------
    if granularity == "Month":
        st.caption(f"Capacity per day: {CAP}")

        first_weekday, days_in_month = monthrange(sel_year, sel_month)
        days = [None] * first_weekday + list(range(1, days_in_month + 1))
        weeks = [days[i:i + 7] for i in range(0, len(days), 7)]

        for week in weeks:
            cols = st.columns(7)
            for i, dnum in enumerate(week):
                with cols[i]:
                    if dnum is None:
                        st.write(" ")
                        continue
                    ddate = date(sel_year, sel_month, dnum)
                    n = per_day_counts.get(ddate, 0)
                    over = n > CAP
                    st.markdown(
                        f"""
                        <div style="
                            border:1px solid #e5e7eb;
                            border-radius:10px;
                            padding:10px;
                            min-height:84px;
                            background:#ffffff;">
                            <div style="font-weight:600; margin-bottom:6px;">{dnum}</div>
                            <div style="font-size:0.88rem; color:{'#b91c1c' if over else '#1f2937'};">
                                {n} event{'s' if n != 1 else ''}{' — ⚠️' if over else ''}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    day_events = ev_all[ev_all["Day"] == ddate]
                    if not day_events.empty:
                        with st.expander("View"):
                            for _, rr in day_events.iterrows():
                                render_event_chip(rr)

    elif granularity == "Week":
        base = _week_start(focus_day)
        week_days = [base + timedelta(days=i) for i in range(7)]
        st.markdown(f"**Week of {week_days[0]} to {week_days[-1]}**")
        st.caption(f"Capacity per day: {CAP}")

        cols = st.columns(7)
        for i, ddate in enumerate(week_days):
            with cols[i]:
                n = per_day_counts.get(ddate, 0)
                over = n > CAP
                st.markdown(
                    f"<div style='font-weight:600;margin-bottom:4px'>{ddate.strftime('%a %d')}</div>",
                    unsafe_allow_html=True,
                )
                st.caption(f"{n}/{CAP}{' ⚠️' if over else ''}")
                sub = ev_all[ev_all["Day"] == ddate]
                if sub.empty:
                    st.caption("No events")
                else:
                    for _, rr in sub.iterrows():
                        render_event_chip(rr)

    else:  # Day view
        st.markdown(f"**Day: {focus_day}**")
        n = per_day_counts.get(focus_day, 0)
        over = n > CAP
        st.caption(f"Capacity: {n}/{CAP}{' — ⚠️ Over limit' if over else ''}")

        sub = ev_all[ev_all["Day"] == focus_day]
        if sub.empty:
            st.info("No events on this day.")
        else:
            for _, rr in sub.iterrows():
                render_event_chip(rr)
