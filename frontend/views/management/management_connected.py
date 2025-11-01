# UCI TIME-OFF MANAGEMENT DASHBOARD (STREAMLIT) — CLEANED

from __future__ import annotations
import os
from datetime import datetime
import pandas as pd
import numpy as np
import requests
import streamlit as st

# ----------------------------
# Helpers & Session bootstrap
# ----------------------------
try:
    # Prefer shared helpers from your project
    from helpers import ensure_state, api_logout
except Exception:
    # Fallback minimal ensure_state if helpers not importable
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
        _ss("embedded", False)

    def api_logout():
        # best effort; real logout lives in backend + helpers
        for k in ("user_id", "username", "role", "logged_in", "authenticated"):
            st.session_state.pop(k, None)

ensure_state()

def _backend_base() -> str:
    return (st.session_state.get("backend_url") or "http://localhost:8000").rstrip("/")

# ----------------------------
# Standalone-only sidebar bits
# ----------------------------
def logout_and_rerun():
    try:
        api_logout()
    except Exception:
        pass
    st.success("✅ You have logged out.")
    st.rerun()

def _sidebar_when_standalone():
    """Show sidebar controls only when NOT embedded in the unified portal."""
    if not bool(st.session_state.get("embedded", False)):
        with st.sidebar:
            st.title("Management Panel")
            if st.button("Logout", key="mgmt_logout"):
                logout_and_rerun()

# ----------------------------
# Data loaders (cached)
# ----------------------------
@st.cache_data(show_spinner=False)
def load_overview_df(base_url: str) -> pd.DataFrame:
    """Loads /api/management/overview and normalizes."""
    try:
        res = requests.get(f"{base_url}/api/management/overview", timeout=20)
        if res.status_code != 200:
            return pd.DataFrame()

        df = pd.DataFrame(res.json())

        # Normalize columns
        df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

        # Parse as date only (avoids timezone and auto-shift issues)
        date_cols = ["date_earned", "expiry_date", "start_date", "end_date", "created_date"]
        for col in date_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce").dt.date

        # Numerics
        for col in ("hours_earned", "hours_used", "remaining_hours"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

        return df

    except Exception:
        return pd.DataFrame()


@st.cache_data(show_spinner=False)
def load_timeoff_records(base_url: str) -> pd.DataFrame:
    """
    Pull detailed time-off records if available,
    else fall back to aggregated trends.
    Returns a DataFrame with a '_source' column in {'detailed','aggregated'}.
    """
    # 1) Detailed endpoint
    try:
        res = requests.get(f"{base_url}/api/management/timeoff_records", timeout=20)
    except Exception:
        res = None

    if res is not None and res.status_code == 200:
        df_full = pd.DataFrame(res.json())

        if not df_full.empty:
            # parse dates
            for col in ("start_date", "end_date", "expiry_date"):
                if col in df_full.columns:
                    df_full[col] = pd.to_datetime(df_full[col], errors="coerce")
            # numerics
            df_full["hours_to_clear_num"] = pd.to_numeric(
                df_full["hours_to_clear_num"] if "hours_to_clear_num" in df_full.columns
                else pd.Series(0, index=df_full.index),
                errors="coerce"
            ).fillna(0)
            df_full["hours_earned"] = pd.to_numeric(
                df_full["hours_earned"] if "hours_earned" in df_full.columns
                else pd.Series(0, index=df_full.index),
                errors="coerce"
            ).fillna(0)
            df_full["_source"] = "detailed"
            return df_full

    # 2) Aggregated trends
    try:
        res2 = requests.get(f"{base_url}/api/management/timeoff_trends", timeout=20)
        if res2.status_code == 200:
            df_trend = pd.DataFrame(res2.json())
            if "week_of_month" in df_trend.columns:
                df_trend["week_of_month"] = pd.to_numeric(df_trend["week_of_month"], errors="coerce")
            if "total_hours_taken" in df_trend.columns:
                df_trend["total_hours_taken"] = pd.to_numeric(df_trend["total_hours_taken"], errors="coerce")
            if "day_of_week" in df_trend.columns:
                weekday_order = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
                df_trend["day_of_week"] = pd.Categorical(df_trend["day_of_week"], categories=weekday_order, ordered=True)
            df_trend["_source"] = "aggregated"
            return df_trend
    except Exception:
        pass

    return pd.DataFrame()

# ----------------------------
# Main renderer (used by portal & standalone)
# ----------------------------
def render_management_view():
    """
    Draw the full management UI (KPI + tabs).
    No page_config here; no login here.
    """
    # Ensure embedded flag is respected when imported by combined portal
    embedded = bool(st.session_state.get("embedded", False))

    # Import Altair safely (py3.14 TypedDict quirk guard)
    try:
        import typing, typing_extensions
        if hasattr(typing_extensions, "TypedDict"):
            typing.TypedDict = typing_extensions.TypedDict  # shim
    except Exception:
        pass
    import altair as alt

    base_url = _backend_base()
       # Only configure page and logout if standalone

    if not embedded:
        st.set_page_config(page_title="UCI Time-Off Management Dashboard", layout="wide")

        # Sidebar logout button
        with st.sidebar:
            st.markdown("### ⚙️ Session")
            if st.button("Logout"):
                st.session_state.clear()
                st.session_state["embedded"] = False
                st.session_state["logged_in"] = False
                st.success("✅ Logged out successfully.")
                st.rerun()

    st.title("👔 UCI Time-Off Management Dashboard")
    st.write("Monitor, approve, and analyze time-off usage across all staff teams.")

    # ---------- KPI SUMMARY ----------
    df_overview = load_overview_df(base_url)

    # Try backend statistics first
    try:
        r_stats = requests.get(f"{base_url}/api/management/statistics", timeout=20)
        if r_stats.status_code == 200:
            stats = r_stats.json()
            total_approved = int(stats.get("approved_count", 0))
            total_pending  = int(stats.get("pending_count", 0))
            total_rejected = int(stats.get("rejected_count", 0))
            avg_utilisation = float(stats.get("utilisation_rate", 0) or 0.0)
        else:
            raise RuntimeError("stats fallback")
    except Exception:
        # Fallback from df_overview
        status = df_overview.get("approval_status", pd.Series(dtype=str)).astype(str)
        total_approved = int((status == "Approved").sum())
        total_pending  = int((status == "Pending").sum())
        total_rejected = int((status == "Rejected").sum())
        denom = float(df_overview.get("hours_earned", pd.Series(dtype=float)).sum()) or 0.0
        avg_utilisation = float(
            (df_overview.loc[(status == "Approved"), "hours_earned"].sum() / denom * 100.0) if denom else 0.0
        )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("✅ Approved", total_approved)
    c2.metric("🕒 Pending", total_pending)
    c3.metric("❌ Rejected", total_rejected)
    c4.metric("📈 Avg Utilisation Rate", f"{avg_utilisation:.1f}%")

    # ---------- TABS ----------
    tabs = st.tabs([
        "🧾 Requests Overview",
        "📅 Team Balance",
        "📊 Management Analytics",
        "⚙️ Admin Configuration",
    ])

    # ===== TAB 1: REQUESTS OVERVIEW =====
    with tabs[0]:
        st.subheader("🧾 All Time-Off Requests")

        # Filters
        with st.expander("Filter Options", expanded=True):
            cA, cB = st.columns(2)
            with cA:
                supervisors = ["All"] + sorted(df_overview.get("supervisor_name", pd.Series(dtype=str)).dropna().unique().tolist())
                supervisor = st.selectbox("Filter by Supervisor", supervisors, key="mgmt_filter_supervisor")
                staff_names = ["All"] + sorted(df_overview.get("staff_name", pd.Series(dtype=str)).dropna().unique().tolist())
                staff_filter = st.selectbox("Filter by Staff", staff_names, key="mgmt_filter_staff")
            with cB:
                status_filter = st.multiselect(
                    "Filter by Status",
                    ["Approved","Pending","Rejected"],
                    default=["Approved","Pending","Rejected"],
                    key="mgmt_filter_status"
                )
                if "date_earned" in df_overview.columns and not df_overview["date_earned"].dropna().empty:
                    min_date = df_overview["date_earned"].min()
                    max_date = df_overview["date_earned"].max()
                else:
                    min_date = pd.Timestamp.today() - pd.Timedelta(days=90)
                    max_date = pd.Timestamp.today()
                date_range = st.date_input(
                    "Filter by Date Earned Range",
                    value=(min_date, max_date),
                    key="mgmt_filter_date"
                )
            keyword = st.text_input("Search by Leave Description or Remarks", key="mgmt_filter_keyword")

        # Apply filters
        filtered = df_overview.copy()
        if supervisor != "All" and "supervisor_name" in filtered.columns:
            filtered = filtered[filtered["supervisor_name"] == supervisor]
        if staff_filter != "All" and "staff_name" in filtered.columns:
            filtered = filtered[filtered["staff_name"] == staff_filter]
        if status_filter and "approval_status" in filtered.columns:
            filtered = filtered[filtered["approval_status"].isin(status_filter)]
        if date_range and "date_earned" in filtered.columns:
            start = pd.to_datetime(date_range[0]).date()
            end = pd.to_datetime(date_range[1]).date()

            filtered = filtered[
                (filtered["date_earned"] >= start) &
            (filtered["date_earned"] <= end)
                    ]

        if keyword:
            col = "leave_description" if "leave_description" in filtered.columns else None
            if col:
                filtered = filtered[filtered[col].astype(str).str.contains(keyword, case=False, na=False)]

        if not filtered.empty:
            cols_to_show = [c for c in [
                "staff_name","hours_earned","leave_description","approval_status",
                "supervisor_name","date_earned","expiry_date"
            ] if c in filtered.columns]
            st.dataframe(
                filtered[cols_to_show].sort_values("date_earned", ascending=False).reset_index(drop=True),
                use_container_width=True
            )
            st.download_button(
                "⬇️ Download filtered results as CSV",
                data=filtered.to_csv(index=False).encode("utf-8"),
                file_name="filtered_time_off_requests.csv",
                mime="text/csv",
                key="mgmt_dl_csv"
            )
            st.caption("Use the filters above to explore requests by staff, supervisor, date, and status. Keyword search supported.")
        else:
            st.warning("No requests match the selected filters.")

    # ===== TAB 2: TEAM BALANCE =====
    with tabs[1]:
        st.subheader("💰 Staff Balances and Expiry Summary (Detailed per earning batch)")

        try:
            cfg = requests.get(f"{base_url}/admin/settings", timeout=10).json()
        except:
                cfg = {}

        admin_config = {
        "expiry_months": int(cfg.get("expiry_months", 3)),
        "notify_days": int(cfg.get("notify_days", 14)),
        "min_hours": int(cfg.get("min_hours", 1)),
        "max_staff_day": int(cfg.get("max_staff_day", 2))
                        }
        expiry_months = int(admin_config.get("expiry_months", 3))
        window_days = int(admin_config.get("notify_days", 14))
        st.caption(f"🛠 Using Admin Config — Expiry: {expiry_months} month(s), Notification window: {window_days} days")

        view_option = st.radio(
            "View Options:",
            ["Active & Non-Expired", "Historical (Expired or Fully Used)"],
            horizontal=True,
            key="mgmt_view_radio"
        )
        view_param = "active" if "Active" in view_option else "historical"

        try:
            res = requests.get(f"{base_url}/api/management/lot_breakdown", params={"view": view_param}, timeout=30)

            if res.status_code == 200:
                per_lot = pd.DataFrame(res.json())

                if per_lot.empty:
                    st.info("No active time-off batches found.")
                    st.stop()

                per_lot.rename(columns={"days_to_expire": "days_to_expiry"}, inplace=True)

                for col in ("expiry_date", "date_earned"):
                    if col in per_lot.columns:
                        per_lot[col] = pd.to_datetime(per_lot[col], errors="coerce")
                if "days_to_expiry" in per_lot.columns:
                    per_lot["days_to_expiry"] = pd.to_numeric(per_lot["days_to_expiry"], errors="coerce")
                if "hours_remaining" in per_lot.columns:
                    per_lot["hours_remaining"] = pd.to_numeric(per_lot["hours_remaining"], errors="coerce").fillna(0)

                # ✅ FILTER
                today = pd.Timestamp.today().date()

                # ✅ Ensure expiry_date is date, not Timestamp
                if "expiry_date" in per_lot.columns:
                    per_lot["expiry_date"] = pd.to_datetime(per_lot["expiry_date"], errors="coerce").dt.date

                # ✅ Active vs Historical filter
                if view_param == "active":
                    per_lot = per_lot[
                        (per_lot.get("hours_remaining", 0) > 0)
                        & (per_lot["expiry_date"].notna())
                        & (per_lot["expiry_date"] >= today)   # ✅ date vs date
                    ]
                else:  # historical
                    per_lot = per_lot[
                        (per_lot["expiry_date"].notna())
                        & (
                            (per_lot["expiry_date"] < today)
                            | (per_lot.get("hours_remaining", 0) <= 0)
                        )
                 ]

                # ✅ Convert date to string ONLY before display (prevents Arrow crash)
                if "expiry_date" in per_lot.columns:
                    per_lot["expiry_date"] = per_lot["expiry_date"].astype(str)

                # ✅ Sort for readability
                if "expiry_date" in per_lot.columns:
                    per_lot = per_lot.sort_values("expiry_date", ascending=(view_param == "active"))


                # ✅ COLUMNS TO SHOW
                desired = ["staff_name", "hours_earned", "hours_used", "hours_remaining", "expiry_date", "days_to_expiry"]
                per_lot = per_lot[[c for c in desired if c in per_lot.columns]]

                if per_lot.empty:
                    st.info(f"No records found for **{view_option}** view.")
                else:
                    if "expiry_date" in per_lot.columns:
                        per_lot["expiry_date"] = per_lot["expiry_date"].astype(str)
                    st.dataframe(per_lot.reset_index(drop=True), width="stretch")

            else:
                st.warning(f"⚠️ Failed to load team balance data ({res.status_code})")
                try:
                    st.json(res.json())
                except Exception:
                    pass

        except Exception as e:
            st.error(f"❌ Error fetching team balance data: {e}")




    # ===== TAB 3: MANAGEMENT ANALYTICS =====
    with tabs[2]:
        st.subheader("📊 Management Dashboard — Utilisation & Trends")
        trends = load_timeoff_records(base_url)
        if trends.empty:
            st.warning("No time-off record data available from backend.")
            st.stop()

        # Detailed vs aggregated heatmap
        st.markdown("### 🌞 Time-Off Heatmap (by Week & Day)")
        if trends.get("_source").eq("aggregated").any():
            heatmap = (
                alt.Chart(trends)
                .mark_rect()
                .encode(
                    x=alt.X("week_of_month:O", title="Week of Month"),
                    y=alt.Y("day_of_week:O", title="Day of Week"),
                    color=alt.Color("total_hours_taken:Q", title="Total Hours Taken", scale=alt.Scale(scheme="oranges")),
                    tooltip=[
                        alt.Tooltip("week_of_month:O", title="Week"),
                        alt.Tooltip("day_of_week:O", title="Day"),
                        alt.Tooltip("total_hours_taken:Q", title="Hours Taken", format=".1f"),
                        alt.Tooltip("unique_staff:Q", title="Unique Staff")
                    ]
                ).properties(height=300)
            )
            st.altair_chart(heatmap, use_container_width=True)
            st.caption("Aggregated view — total hours taken per weekday/week.")
        else:
            # Build heatmap from detailed spans
            if not {"start_date","end_date"}.issubset(trends.columns):
                st.info("No valid records with start/end dates found.")
            else:
                detailed = trends.copy()
                if "approval_status" in detailed.columns:
                    detailed = detailed[detailed["approval_status"].astype(str).str.lower() == "approved"]
                detailed = detailed[detailed["start_date"].notna() & detailed["end_date"].notna()]

                expanded_rows = []
                for _, r in detailed.iterrows():
                    for d in pd.date_range(r["start_date"], r["end_date"]):
                        if d.weekday() >= 5:  # skip weekend
                            continue
                        expanded_rows.append({
                            "staff_name": r.get("staff_name", "Unknown"),
                            "date": d,
                            "hours_taken": abs(r.get("hours_to_clear_num", 0))
                        })
                expanded = pd.DataFrame(expanded_rows)
                if expanded.empty:
                    st.info("No weekday spans to plot.")
                else:
                    expanded["week_of_month"] = expanded["date"].dt.day.sub(1).floordiv(7).add(1)
                    expanded["day_of_week"] = expanded["date"].dt.day_name()
                    summary = (
                        expanded.groupby(["week_of_month","day_of_week"], as_index=False)
                        .agg(total_hours=("hours_taken","sum"), total_staff=("staff_name","nunique"))
                    )
                    weekday_order = ["Monday","Tuesday","Wednesday","Thursday","Friday"]
                    summary["day_of_week"] = pd.Categorical(summary["day_of_week"], categories=weekday_order, ordered=True)
                    heatmap = (
                        alt.Chart(summary).mark_rect().encode(
                            x=alt.X("week_of_month:O", title="Week of Month"),
                            y=alt.Y("day_of_week:O", title="Day of Week", sort=weekday_order),
                            color=alt.Color("total_hours:Q", title="Total Hours Taken", scale=alt.Scale(scheme="oranges")),
                            tooltip=[
                                alt.Tooltip("week_of_month:O", title="Week"),
                                alt.Tooltip("day_of_week:O", title="Day"),
                                alt.Tooltip("total_hours:Q", title="Hours Taken", format=".1f"),
                                alt.Tooltip("total_staff:Q", title="Unique Staff")
                            ]
                        ).properties(height=300)
                    )
                    st.altair_chart(heatmap, use_container_width=True)
                    st.caption("Each cell shows total hours of approved leave taken during that weekday/week.")

        # Density by month
        st.markdown("### 🗓️ Time-Off Density by Month")
        try:
            res = requests.get(f"{base_url}/api/management/timeoff_density", timeout=30)
            if res.status_code == 200:
                density = pd.DataFrame(res.json())
                if not density.empty:
                    density["month_year"] = pd.to_datetime(
                        density["year"].astype(str) + "-" + density["month_number"].astype(str) + "-01",
                        errors="coerce"
                    )
                    density = density.sort_values("month_year")
                    chart_density = (
                        alt.Chart(density)
                        .mark_bar(size=30)
                        .encode(
                            x=alt.X("month_year:T", title="Month", axis=alt.Axis(format="%b %Y")),
                            y=alt.Y("total_hours_taken:Q", title="Total Hours Taken"),
                            color=alt.Color("total_hours_taken:Q", title="Total Hours Taken", scale=alt.Scale(scheme="blues")),
                            tooltip=[
                                alt.Tooltip("month_name:N", title="Month"),
                                alt.Tooltip("year:O", title="Year"),
                                alt.Tooltip("total_hours_taken:Q", title="Total Hours", format=".1f"),
                                alt.Tooltip("unique_staff:Q", title="Unique Staff")
                            ]
                        ).properties(height=400)
                    )
                    st.altair_chart(chart_density, use_container_width=True)
                    st.caption("Total time-off hours by month (darker = higher utilisation).")
                else:
                    st.info("No time-off density data available.")
            else:
                st.error(f"Failed to fetch data ({res.status_code}): {res.text}")
        except Exception as e:
            st.error(f"Error fetching time-off density data: {e}")

        # Expiry timeline
        st.markdown("### ⏳ Expiry and At-Risk Hours Timeline")
        try:
            res = requests.get(f"{base_url}/api/management/expiry_timeline", timeout=30)
            if res.status_code == 200:
                expiry = pd.DataFrame(res.json())
                if not expiry.empty:
                    expiry["expiry_month"] = pd.to_datetime(expiry["expiry_month"], errors="coerce")
                    expiry = expiry.sort_values("expiry_month")
                    bars = (
                        alt.Chart(expiry).mark_bar(size=25).encode(
                            x=alt.X("expiry_month:T", title="Expiry Month", axis=alt.Axis(format="%b %Y")),
                            y=alt.Y("hours_expiring:Q", title="Total Hours Expiring"),
                            tooltip=[
                                alt.Tooltip("month_name:N", title="Month"),
                                alt.Tooltip("year:O", title="Year"),
                                alt.Tooltip("hours_expiring:Q", format=".1f", title="Hours Expiring"),
                                alt.Tooltip("at_risk_hours:Q", format=".1f", title="At-Risk Hours (≤ notify window)")
                            ]
                        )
                    )
                    line = (
                        alt.Chart(expiry).mark_line(color="red", point=True, strokeWidth=2)
                        .encode(x="expiry_month:T", y=alt.Y("at_risk_hours:Q", title="At-Risk Hours (≤ notify window)"))
                    )
                    st.altair_chart((bars + line).properties(height=400), use_container_width=True)
                    st.caption("Bars = total expiring hours. Red line = hours at risk within the notify window.")
                else:
                    st.info("No expiry data available from backend.")
            else:
                st.error(f"Failed to fetch expiry timeline ({res.status_code}): {res.text}")
        except Exception as e:
            st.error(f"Error fetching expiry timeline data: {e}")

    # ===== TAB 4: ADMIN CONFIG =====
    with tabs[3]:
        st.subheader("⚙️ Company Configuration Settings")
        st.write("Customize company-wide and BU-specific time-off policies.")

        with st.spinner("Loading existing settings..."):
            try:
                res = requests.get(f"{base_url}/admin/settings", timeout=20)
                if res.status_code == 200:
                    config_data = res.json()
                    st.success("✅ Loaded settings from backend successfully.")
                else:
                    st.warning(f"⚠️ Failed to load settings ({res.status_code}) — using defaults.")
                    config_data = {}
            except Exception as e:
                st.error(f"Error loading settings: {e}")
                config_data = {}

        min_hours = int(config_data.get("min_hours", 2))
        max_staff_day = int(config_data.get("max_staff_day", 3))
        expiry_months = int(config_data.get("expiry_months", 3))
        notify_days = int(config_data.get("notify_days", 14))

        st.markdown("### 🏢 General Time-Off Policies")
        c1, c2 = st.columns(2)
        with c1:
            min_hours = st.number_input("Minimum Claimable Hours", 1, 12, min_hours, key="mgmt_min_hours")
            expiry_months = st.number_input("Expiry Period (Months)", 1, 12, expiry_months, key="mgmt_expiry_months")
        with c2:
            max_staff_day = st.number_input("Maximum Staff Allowed Off per Day", 1, 20, max_staff_day, key="mgmt_max_staff_day")
            notify_days = st.slider("Notify Before Expiry (Days)", 1, 30, notify_days, key="mgmt_notify_days")

        if st.button("💾 Save Company Configuration", key="mgmt_save_company_cfg"):
            payload = {
                "min_hours": int(min_hours),
                "max_staff_day": int(max_staff_day),
                "expiry_months": int(expiry_months),
                "notify_days": int(notify_days)
            }
            try:
                res = requests.post(f"{base_url}/admin/settings", json=payload, timeout=20)
                if res.status_code == 200:
                    st.success("✅ Settings saved to backend successfully!")
                    st.session_state["admin_config"] = payload
                    st.cache_data.clear()
                    st.rerun()
                else:
                    st.error(f"❌ Save failed ({res.status_code}): {res.text}")
            except Exception as e:
                st.error(f"Error saving settings: {e}")

        st.markdown("---")

        st.markdown("### 🧩 Business Unit (BU)–Specific Rules & Configurations")
        st.caption("Each Business Unit can define its own time-off rules below (mock for now).")

        bu_list = ["Headquarters", "Operations", "Finance", "Engineering", "Marketing"]
        selected_bu = st.selectbox("Select Business Unit", bu_list, key="mgmt_bu")
        st.markdown(f"#### Settings for: **{selected_bu}**")

        unit_options = ["5 minutes", "10 minutes", "15 minutes", "30 minutes", "1 hour"]
        bu_min_unit = st.selectbox("Minimum Claimable Unit", unit_options, index=2, key="mgmt_bu_min_unit")

        c3, c4 = st.columns(2)
        with c3:
            bu_max_timeoffs = st.number_input(
                "Maximum Concurrent Time-Offs per Day", 1, 10, 2,
                help="Maximum number of time-off requests allowed per day for this BU.",
                key="mgmt_bu_max_timeoffs"
            )
        with c4:
            bu_max_hours_day = st.number_input(
                "Maximum Total Time-Off Hours per Day", 1, 24, 8,
                help="Total hours of time-off allowed per day in this BU.",
                key="mgmt_bu_max_hours_day"
            )

        st.markdown("#### Allowed Days & Working Hours")
        bu_start_time = st.time_input("Allowed Start Time", datetime.strptime("08:00", "%H:%M").time(), key="mgmt_bu_start")
        bu_end_time = st.time_input("Allowed End Time", datetime.strptime("18:00", "%H:%M").time(), key="mgmt_bu_end")
        bu_weekdays = st.multiselect(
            "Allowed Days",
            ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"],
            default=["Monday","Tuesday","Wednesday","Thursday","Friday"],
            key="mgmt_bu_days"
        )

        if st.button("💾 Save BU Settings", key="mgmt_save_bu_cfg"):
            st.info("⚙️ Mock save — backend endpoint for BU settings not implemented yet.")
            st.success(f"✅ {selected_bu} configuration saved locally (temporary).")

        st.markdown("### 🧾 Summary of BU-Specific Settings")
        bu_summary = {
            "Business Unit": selected_bu,
            "Min Claimable Unit": bu_min_unit,
            "Max Concurrent Time-Offs": bu_max_timeoffs,
            "Max Hours/Day": bu_max_hours_day,
            "Allowed Start Time": bu_start_time.strftime("%H:%M"),
            "Allowed End Time": bu_end_time.strftime("%H:%M"),
            "Allowed Days": ", ".join(bu_weekdays)
        }
        bu_summary_df = pd.DataFrame(bu_summary.items(), columns=["Setting", "Value"]).astype(str)
        st.table(bu_summary_df)


#login for standalone run
if not st.session_state.get("embedded", False) and not st.session_state.get("logged_in", False):
    st.title("🔐 UCI Time-Off Management — Login")
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        try:
            res = requests.post("http://localhost:8000/login",
                                data={"username": username, "password": password})
            if res.status_code == 200:
                st.session_state.logged_in = True
                st.session_state.role = "admin"
                st.session_state.username = username
                st.success("✅ Login successful!")
                st.rerun()
            else:
                st.error("Invalid username or password.")
        except Exception as e:
            st.error(f"Backend connection failed: {e}")
    st.stop()
    
# ----------------------------
# Standalone entrypoint
# ----------------------------
def main():
    role = (st.session_state.get("role") or "").lower()
    if role != "admin":
        st.info("You need admin privileges to view the Management dashboard.")
        return
    render_management_view()

# If run directly OR imported but not embedded, allow running as a page
if __name__ == "__main__" or (not st.session_state.get("embedded", False)):
    main()




