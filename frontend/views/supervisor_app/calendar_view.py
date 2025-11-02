# calendar_view.py
import re
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta, date
from calendar import monthrange

from helpers import build_events, fmt_date, fmt1, to_abs_url
from helpers import get_admin_config_value, get_supervisor_approved 


# ----------------- Utilities -----------------
def _clean_html(s) -> str:
    # remove any HTML tags from user-provided fields so they don't leak into the UI
    return re.sub(r"<[^>]*>", "", "" if s is None else str(s))

def _fmt_dt(d):
    try:
        return fmt_date(d)
    except Exception:
        if pd.isna(d):
            return "-"
        if isinstance(d, (datetime, pd.Timestamp)):
            return d.strftime("%Y-%m-%d %H:%M")
        if isinstance(d, date):
            return d.strftime("%Y-%m-%d")
        return str(d)

def _safe_to_abs(url: str) -> str:
    try:
        return to_abs_url(url)
    except Exception:
        return url or ""

def _normalize_datetime_cols(df: pd.DataFrame, cols=("From","To","Created","Expiry")) -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        if c in out.columns and not pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = pd.to_datetime(out[c], errors="coerce")
    return out

def _event_overlaps_month(row, mstart: datetime, mend: datetime) -> bool:
    # An event is visible in month if it overlaps the month window at all.
    s = row.get("From")
    e = row.get("To")
    if pd.isna(s) and pd.isna(e):
        return False
    if pd.isna(s):  # only end given
        return e >= mstart
    if pd.isna(e):  # only start given
        return s <= mend
    return ((s >= mstart) and (s <= mend)) or ((e >= mstart) and (e <= mend)) or ((s <= mstart) and (e >= mend))

def _week_start(d: date) -> date:
    # Monday as start of week
    return d - timedelta(days=d.weekday())

def _rows_to_df(rows: list[dict]) -> pd.DataFrame:
    """
    Accepts a list[dict] from /api/supervisor/approved and returns a DataFrame
    with columns: Employee, Type, From, To, Created, Expiry, status, attachment_url.
    """
    if not rows:
        return pd.DataFrame(columns=["Employee","Type","From","To","Created","Expiry","status","attachment_url"])

    def pick(d, *keys, default=None):
        for k in keys:
            if k in d and d[k] not in (None, ""):
                return d[k]
        return default

    out = []
    for r in rows:
        out.append({
            "Employee": pick(r, "employee", "staff_name", "name", "user", default=""),
            "Type": pick(r, "type", "request_type", "leave_type", default=""),
            "From": pick(r, "from", "start", "start_date", "date_from"),
            "To": pick(r, "to", "end", "end_date", "date_to"),
            "Created": pick(r, "created", "created_at", "submitted_at"),
            "Expiry": pick(r, "expiry", "expiry_date", "expires_at"),
            "status": (pick(r, "status", "approval_status", default="") or "").lower(),
            "attachment_url": pick(r, "attachment_url", "attachment", "attachment_link", default=None),
        })
    df = pd.DataFrame(out)
    # coerce datetimes
    df = _normalize_datetime_cols(df, cols=("From","To","Created","Expiry"))
    return df


# ----------------- UI subcomponents -----------------
def render_event_chip(rr: pd.Series):
    """
    Render a card (chip) for an event row, showing:
      • Header: Employee — Type
      • Date range: From → To
      • Optional Attachment link
    """
    emp = _clean_html(rr.get("Employee", ""))
    typ = _clean_html(rr.get("Type", ""))
    frm = rr.get("From")
    to = rr.get("To")

    attachment = rr.get("attachment_url") or rr.get("attachment") or rr.get("attachment_link")
    attachment = _safe_to_abs(attachment) if attachment and str(attachment).lower() != "none" else None

    st.markdown(
        f"""
        <div style="
            border:1px solid var(--cal-empty-bd);
            border-radius:12px;
            padding:10px 12px;
            margin-bottom:8px;
            background:var(--cal-card-bg);">
            <div style="font-weight:600; margin-bottom:4px;">{emp} — {typ}</div>
            <div style="font-size:0.92rem; color:var(--cal-text-sub);">
                {_clean_html(_fmt_dt(frm))} → {_clean_html(_fmt_dt(to))}
            </div>
            {"<div style='margin-top:6px'><a href=\"" + attachment + "\" target=\"_blank\">Attachment</a></div>" if attachment else ""}
        </div>
        """,
        unsafe_allow_html=True,
    )


#MAIN
def render(RAW: pd.DataFrame | None):
    st.header("📅 Calendar")
    
    # --- Light/Dark theme variables for calendar colors ---
    st.markdown("""
    <style>
    :root{
      /* Light defaults */
      --cal-empty-bg:   #FFFFFF;
      --cal-empty-bd:   #E5E7EB;
      --cal-partial-bg: #FEF9C3; /* light yellow */
      --cal-partial-bd: #FDE68A;
      --cal-full-bg:    #FEE2E2; /* light red */
      --cal-full-bd:    #FCA5A5;
      --cal-today-ring: #6366F1; /* indigo-500 */
      --cal-card-bg:    #FFFFFF;
      --cal-text-main:  #111827; /* gray-900 */
      --cal-text-sub:   #374151; /* gray-700 */
      --cal-pill-bg:    #FFFFFF;
      --cal-pill-text:  #111827;
    }

    /* Dark theme */
    @media (prefers-color-scheme: dark){
      :root{
        --cal-empty-bg:   #0B0F17;
        --cal-empty-bd:   #374151;
        --cal-partial-bg: #3B2F0B;
        --cal-partial-bd: #A16207;
        --cal-full-bg:    #3F0E10;
        --cal-full-bd:    #B91C1C;
        --cal-today-ring: #818CF8;
        --cal-card-bg:    #111827;
        --cal-text-main:  #F3F4F6; /* light gray */
        --cal-text-sub:   #D1D5DB;
        --cal-pill-bg:    #1F2937;
        --cal-pill-text:  #F3F4F6;
      }
    }
    </style>
    """, unsafe_allow_html=True)

    # ---- Month / Year controls ----
    with st.container():
        ss = st.session_state

        # canonical month reference (always day=1)
        if "cal_ref" not in ss or not isinstance(ss["cal_ref"], date):
            ss["cal_ref"] = date.today().replace(day=1)

        month_names = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

        def _shift_month(d: date, delta: int) -> date:
            y = d.year + (d.month - 1 + delta) // 12
            m = (d.month - 1 + delta) % 12 + 1
            return date(y, m, 1)

        cols = st.columns([0.6, 1, 1, 0.6])

        # Arrow buttons FIRST
        prev_clicked = cols[0].button("←", key="cal_prev_btn", help="Previous month")
        next_clicked = cols[3].button("→", key="cal_next_btn", help="Next month")

        # Apply arrow clicks BEFORE creating dropdowns
        ref = ss["cal_ref"]
        if prev_clicked:
            ref = _shift_month(ref, -1)
        if next_clicked:
            ref = _shift_month(ref, +1)
        ss["cal_ref"] = ref  # update canonical ref

        # Prepare backing values for dropdowns; set/update BEFORE widget creation
        ss.setdefault("cal_year_sel", ref.year)
        ss.setdefault("cal_month_sel", month_names[ref.month - 1])
        if prev_clicked or next_clicked:
            ss["cal_year_sel"]  = ref.year
            ss["cal_month_sel"] = month_names[ref.month - 1]

        # Build dropdowns
        years = list(range(ref.year - 10, ref.year + 11))
        sel_year = cols[1].selectbox("Year", years, index=years.index(ss["cal_year_sel"]), key="cal_year_sel")
        sel_month_label = cols[2].selectbox("Month", month_names, index=month_names.index(ss["cal_month_sel"]), key="cal_month_sel")

        # Convert safely: label → 1..12 (also tolerate accidental ints)
        if isinstance(sel_month_label, str) and sel_month_label in month_names:
            m = month_names.index(sel_month_label) + 1
        elif isinstance(sel_month_label, int) and 1 <= sel_month_label <= 12:
            m = sel_month_label
        else:
            m = ref.month  # fallback

        new_ref = date(sel_year, m, 1)
        if new_ref != ss["cal_ref"]:
            ss["cal_ref"] = new_ref

        # Compute month start & end from canonical ref
        month_start = datetime(ss["cal_ref"].year, ss["cal_ref"].month, 1)
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)

        # Display "Showing: mmm-yyyy"
        st.write(f"**Showing:** {month_start.strftime('%b-%Y')}")

    # Keep compatibility for downstream code
    reference_date = month_start.date()  # noqa: F841
    
    sel_year  = ss["cal_ref"].year
    sel_month = ss["cal_ref"].month
    first_weekday, days_in_month = monthrange(sel_year, sel_month)

    # ---------- Capacity & data fetch ----------
    cfg = get_admin_config_value()
    CAP = int(cfg.get("max_staff_day", 3))
    st.caption(f"Max Capacity Per Day: {CAP}")

    # Data prep – prefer provided RAW, else fetch from API for the window
    if RAW is None or (isinstance(RAW, pd.DataFrame) and RAW.empty):
        # fetch only approved between month window (inclusive)
        start_iso = month_start.date().isoformat()
        end_iso = month_end.date().isoformat()
        rows = get_supervisor_approved(start_iso, end_iso)  # list[dict]
        df = _rows_to_df(rows)
    else:
        df = _normalize_datetime_cols(RAW)

    # filter approved only (tolerate Status/status case)
    status_col = "status" if "status" in df.columns else ("Status" if "Status" in df.columns else None)
    if status_col:
        df = df[df[status_col].astype(str).str.lower().eq("approved")].copy()
    else:
        # if no column present, assume already approved since endpoint should be approved-only
        pass

    # Month overlap filter (keep showing grid even if empty)
    if not df.empty:
        mask = df.apply(_event_overlaps_month, axis=1, args=(month_start, month_end))
        cal_df = df[mask].copy()
    else:
        cal_df = df.copy()

    # Build events for chips
    if not cal_df.empty:
        ev_all = build_events(cal_df)
    else:
        ev_all = pd.DataFrame(columns=["Employee","Type","From","To","Created","Expiry","Day"])

    # Ensure Day col (date only)
    if "Day" not in ev_all.columns:
        ev_all["Day"] = pd.to_datetime(ev_all["From"], errors="coerce").dt.date

    # Precompute daily counts
    per_day_counts = ev_all.groupby("Day").size().to_dict() if not ev_all.empty else {}

    # ---- View control ----
    try:
        granularity = st.segmented_control("View", options=["Month", "Week", "Day"], default="Month")
    except Exception:
        granularity = st.radio("View", options=["Month", "Week", "Day"], index=0, horizontal=True)

    # Optional navigation for Week/Day views
    if granularity in {"Week", "Day"}:
        default_focus = max(min(date.today(), month_end.date()), month_start.date())
        focus_day = st.date_input("Focus date", value=default_focus, min_value=month_start.date(), max_value=month_end.date())

        nav_cols = st.columns([1, 1, 4])
        if nav_cols[0].button("← Prev"):
            focus_day = focus_day - timedelta(days=7 if granularity == "Week" else 1)
            if focus_day < month_start.date():
                focus_day = month_start.date()
        if nav_cols[1].button("Next →"):
            focus_day = focus_day + timedelta(days=7 if granularity == "Week" else 1)
            if focus_day > month_end.date():
                focus_day = month_end.date()
        st.session_state["calendar_focus_day"] = focus_day
    else:
        focus_day = None

# -------------------- Render by granularity --------------------
    if granularity == "Month":
        # derive selected year/month for grid building
        sel_year = st.session_state["cal_ref"].year
        sel_month = st.session_state["cal_ref"].month

        # --- helper to render each day card safely ---
        def _render_day_card(ddate, n, CAP, full, initials, outline, bg, bd):
            pill = "Full" if full else f"{n}/{CAP}"
            card_html = f"""
            <div style="border:1px solid {bd}; border-radius:12px; padding:10px 12px;
                        min-height:100px; background:{bg}; {outline} position:relative; color:var(--cal-text-main);">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <div style="font-weight:700;color:var(--cal-text-main)">{ddate.day}</div>
                <div style="font-size:0.80rem;padding:2px 8px;border-radius:999px;
                            border:1px solid {bd};background:var(--cal-pill-bg);color:var(--cal-pill-text);">
                  {pill}
                </div>
              </div>
            </div>
            """
            st.markdown(card_html, unsafe_allow_html=True)
    # --- Controls above the month grid ---

        st.markdown("""
        <div style="display:flex;gap:12px;justify-content:flex-end;font-size:0.85rem">
          <span><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--cal-empty-bg);border:1px solid var(--cal-empty-bd);vertical-align:middle;margin-right:6px"></span>Empty</span>
          <span><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--cal-partial-bg);border:1px solid var(--cal-partial-bd);vertical-align:middle;margin-right:6px"></span>Partial</span>
          <span><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--cal-full-bg);border:1px solid var(--cal-full-bd);vertical-align:middle;margin-right:6px"></span>Full</span>
        </div>
        """, unsafe_allow_html=True)


        # --- Weekday headers (Mon..Sun) ---
        weekday_cols = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
        cols = st.columns(7)
        for i, wd in enumerate(weekday_cols):
            with cols[i]:
                st.markdown(
                    "<div style='text-align:center;color:#6B7280;font-weight:600;margin:4px 0 8px 0'>"
                    f"{wd}</div>",
                    unsafe_allow_html=True
                )

        # --- Build month grid (Python's monthrange: Monday=0) ---
        first_weekday, days_in_month = monthrange(sel_year, sel_month)
        days = [None] * first_weekday + list(range(1, days_in_month + 1))
        weeks = [days[i:i+7] for i in range(0, len(days), 7)]

        today_d = date.today()

        for week in weeks:
            cols = st.columns(7)
            for i, dnum in enumerate(week):
                with cols[i]:
                    if dnum is None:
                        st.write(" ")
                        continue

                    ddate = date(sel_year, sel_month, dnum)
                    n = per_day_counts.get(ddate, 0)
                    full = (n >= CAP)

                    # color states
                    if n == 0:
                        bg, bd = "var(--cal-empty-bg)", "var(--cal-empty-bd)"
                    elif full:
                        bg, bd = "var(--cal-full-bg)",  "var(--cal-full-bd)"
                    else:
                        bg, bd = "var(--cal-partial-bg)", "var(--cal-partial-bd)"

                    # highlight today
                    outline = "box-shadow:0 0 0 2px var(--cal-today-ring) inset;" if ddate == today_d else ""

                    # initials preview (unique, order-preserving)
                    if not ev_all.empty:
                        day_rows = ev_all[ev_all["Day"] == ddate]
                        names = [str(x).strip() for x in day_rows.get("Employee", []) if pd.notna(x)]
                        # build initials like "CL, AT"
                        def _ini(nm: str) -> str:
                            parts = nm.split()
                            return "".join(p[0].upper() for p in parts[:2]) if parts else ""
                        initials_list = [_ini(nm) for nm in names if _ini(nm)]
                        # dedupe preserving order
                        seen = set()
                        initials_list = [x for x in initials_list if not (x in seen or seen.add(x))]
                        initials = ", ".join(initials_list)
                    else:
                        initials = ""

                    # render card
                    _render_day_card(ddate, n, CAP, full, initials, outline, bg, bd)

                    # details expander (chips)
                    if n > 0:
                        with st.expander("View"):
                            for _, rr in ev_all[ev_all["Day"] == ddate].sort_values(["Employee","Type"]).iterrows():
                                render_event_chip(rr)


    # ===== Week =====
    elif granularity == "Week":
        # figure out the focused week (Mon-Sun)
        focus = st.session_state.get(
            "calendar_focus_day",
            max(min(date.today(), month_end.date()), month_start.date())
        )
        base = _week_start(focus)
        week_days = [base + timedelta(days=i) for i in range(7)]

        # heading + legend
        st.markdown(
            f"**Week of {week_days[0].strftime('%b %d')} – {week_days[-1].strftime('%b %d')}**"
        )
        st.markdown("""
        <div style="display:flex;gap:12px;justify-content:flex-end;font-size:0.85rem">
          <span><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--cal-empty-bg);border:1px solid var(--cal-empty-bd);vertical-align:middle;margin-right:6px"></span>Empty</span>
          <span><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--cal-partial-bg);border:1px solid var(--cal-partial-bd);vertical-align:middle;margin-right:6px"></span>Partial</span>
          <span><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--cal-full-bg);border:1px solid var(--cal-full-bd);vertical-align:middle;margin-right:6px"></span>Full</span>
        </div>
        """, unsafe_allow_html=True)


        # small helper to render a week-day card (no initials)
        def _render_week_day_card(ddate, n, CAP):
            full = (n >= CAP)
            if n == 0:
                bg, bd = "var(--cal-empty-bg)", "var(--cal-empty-bd)"
            elif full:
                bg, bd = "var(--cal-full-bg)",  "var(--cal-full-bd)"
            else:
                bg, bd = "var(--cal-partial-bg)", "var(--cal-partial-bd)"
            outline = "box-shadow:0 0 0 2px var(--cal-today-ring) inset;" if ddate == date.today() else ""
            pill = "Full" if full else f"{n}/{CAP}"

            wd = ddate.strftime("%a")  # Mon, Tue...
            card_html = f"""
            <div style="border:1px solid {bd}; border-radius:12px; padding:10px 12px;
                        min-height:100px; background:{bg}; {outline} position:relative; color:var(--cal-text-main);">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <div style="font-weight:700;color:var(--cal-text-main)">{wd} {ddate.day}</div>
                <div style="font-size:0.80rem;padding:2px 8px;border-radius:999px;
                            border:1px solid {bd};background:var(--cal-pill-bg);color:var(--cal-pill-text);">
                  {pill}
                </div>
              </div>
            </div>
            """
            st.markdown(card_html, unsafe_allow_html=True)

        # render the week grid in one row of 7 columns
        cols = st.columns(7)
        for i, ddate in enumerate(week_days):
            with cols[i]:
                n = per_day_counts.get(ddate, 0)
                _render_week_day_card(ddate, n, CAP)

                # details (chips) only if there are events
                if n > 0:
                    with st.expander("View"):
                        day_rows = ev_all[ev_all["Day"] == ddate] if not ev_all.empty else pd.DataFrame()
                        for _, rr in day_rows.sort_values(["Employee", "Type"]).iterrows():
                            render_event_chip(rr)

    # ===== Day =====
    else:
        base_date = st.session_state.get(
            "calendar_focus_day",
            max(min(date.today(), month_end.date()), month_start.date())
        )
        st.markdown(f"**{base_date.strftime('%B %-d, %Y')} — {base_date.strftime('%A')}**")

        # capacity badge
        n = per_day_counts.get(base_date, 0)
        full = (n >= CAP)
        st.caption(f"Capacity: {n}/{CAP}" + (" — ⚠️ Full" if full else ""))

        # helper: detect if an event has meaningful time (not just date)
        def _has_time(x):
            return isinstance(x, (datetime, pd.Timestamp)) and not (
                x.hour == 0 and x.minute == 0 and x.second == 0
            )

        # pick events that overlap this day (not only exact 'Day' == base_date)
        if ev_all.empty:
            st.info("No events on this day.")
        else:
            # rows where [From, To] touches the day
            day_start = datetime.combine(base_date, datetime.min.time())
            day_end   = datetime.combine(base_date, datetime.max.time())

            rows = ev_all.copy()
            s = pd.to_datetime(rows["From"], errors="coerce")
            e = pd.to_datetime(rows["To"], errors="coerce")
            mask = (
                (s.isna() & e.dt.date.eq(base_date)) |
                (e.isna() & s.dt.date.eq(base_date)) |
                ((s <= day_end) & (e >= day_start))
            )
            rows = rows[mask].copy()

            if rows.empty:
                st.info("No events on this day.")
            else:
                # classify all-day vs timed
                rows["has_from_time"] = s.apply(_has_time)
                rows["has_to_time"]   = e.apply(_has_time)

                all_day = rows[~(rows["has_from_time"] | rows["has_to_time"])].copy()

                timed = rows[rows["has_from_time"] | rows["has_to_time"]].copy()
                # clamp display times to within the day and sort
                timed["_disp_start"] = pd.to_datetime(timed["From"], errors="coerce").fillna(day_start)
                timed["_disp_end"]   = pd.to_datetime(timed["To"], errors="coerce").fillna(day_end)
                timed["_disp_start"] = timed["_disp_start"].clip(lower=day_start, upper=day_end)
                timed["_disp_end"]   = timed["_disp_end"].clip(lower=day_start, upper=day_end)
                timed = timed.sort_values(["_disp_start", "Employee", "Type"])

                # renderer helpers
                def _t(dtobj):
                    return dtobj.strftime("%H:%M")

                def _time_badge(a, b):
                    return f"<span style='font-size:0.80rem;padding:2px 8px;border-radius:999px;border:1px solid #E5E7EB;background:#FFFFFF'>{_t(a)}–{_t(b)}</span>"

                # All-day section (if any)
                if not all_day.empty:
                    st.markdown("<div style='color:#6B7280;font-weight:600;margin:8px 0 4px 0'>All-day</div>", unsafe_allow_html=True)
                    for _, rr in all_day.iterrows():
                        # compact inline card: Employee — Type
                        emp = _clean_html(rr.get("Employee", ""))
                        typ = _clean_html(rr.get("Type", ""))
                        st.markdown(
                            f"""
                            <div style="border:1px solid #E5E7EB;border-radius:10px;padding:8px 10px;margin-bottom:6px;background:#F9FAFB;">
                              <div style="font-weight:600">{emp} — {typ}</div>
                            </div>
                            """,
                            unsafe_allow_html=True
                        )

                # Timed section (if any)
                if not timed.empty:
                    st.markdown("<div style='color:#6B7280;font-weight:600;margin:12px 0 4px 0'>Timed</div>", unsafe_allow_html=True)
                    for _, rr in timed.iterrows():
                        emp = _clean_html(rr.get("Employee", ""))
                        typ = _clean_html(rr.get("Type", ""))
                        a = rr["_disp_start"].to_pydatetime()
                        b = rr["_disp_end"].to_pydatetime()
                        badge = _time_badge(a, b)
                        st.markdown(
                            f"""
                            <div style="border:1px solid #E5E7EB;border-radius:10px;padding:8px 10px;margin-bottom:6px;background:#FFFFFF;display:flex;justify-content:space-between;align-items:center;">
                              <div style="font-weight:600;margin-right:8px">{emp} — {typ}</div>
                              {badge}
                            </div>
                            """,
                            unsafe_allow_html=True
                        )

                # fallback: if neither existed (shouldn't happen), show info
                if all_day.empty and timed.empty:
                    st.info("No events on this day.")

