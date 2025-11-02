import streamlit as st
import pandas as pd
from urllib.parse import quote as _q
import requests

from .data import API_BASE, _me_name, get_balance, cancel_pending_request  # Add cancel_pending_request here
from .helpers import DATE_FMT, format_time_12hr

def _fetch_records() -> list[dict]:
    """Fetch all records for the logged-in staff from backend API."""

    me = _me_name()
    r = requests.get(f"{API_BASE}/api/staff/{_q(me)}/records", timeout=15)
    r.raise_for_status()
    return r.json() or []

def _records_to_rows(raw: list[dict], fifo_breakdown: list[dict]) -> pd.DataFrame:
    """
    Convert raw records to displayable dataframe rows.
    Uses the backend's FIFO breakdown to populate Claimed/Remaining columns.
    
    Args:
        raw: Raw records from /api/staff/{name}/records
        fifo_breakdown: FIFO allocation from /api/staff/{name}/balance
    """
    
    # Build a lookup map: earned_id -> {total_claimed, remaining}
    fifo_map = {}
    
    for entry in fifo_breakdown:
        earned_id = entry.get("earned_id")
        if earned_id:
            if earned_id not in fifo_map:
                fifo_map[earned_id] = {"total_claimed": 0.0, "remaining": None}
            
            fifo_map[earned_id]["total_claimed"] += entry.get("hours_deducted", 0.0)
            fifo_map[earned_id]["remaining"] = entry.get("remaining_hours_after", 0.0)
    
    rows = []
    for r in raw:
        rtype  = (r.get("request_type") or "").strip()
        status = r.get("approval_status") or ""
        sup    = r.get("supervisor_name") or ""
        desc   = r.get("leave_description") or ""

        # Safe float parser
        def _f(x):
            try:
                return float(x)
            except Exception:
                return None
        
        # Helper to format time or return empty string
        def format_time(time_val):
            if not time_val or time_val in ("", "None", None):
                return ""
            # If it's already in HH:MM format, return as is
            if isinstance(time_val, str) and ":" in time_val:
                return time_val
            return str(time_val)

        if rtype == "Record time off":
            # Extra work (earned credits)
            record_id = r.get("id")
            date_earned = r.get("date_earned")
            expiry_date = r.get("expiry_date")
            hours_earned = _f(r.get("hours_earned"))
            
            # Get claimed/remaining from backend FIFO calculation using record ID
            claimed = None
            remaining = None
            
            if status == "Approved" and hours_earned is not None:
                if record_id and record_id in fifo_map:
                    claimed = round(fifo_map[record_id]["total_claimed"], 2)
                    remaining = round(fifo_map[record_id]["remaining"], 2)
                else:
                    claimed = 0.0
                    remaining = round(hours_earned, 2)
            elif status == "Pending":
                claimed = 0.0
                remaining = round(hours_earned, 2) if hours_earned is not None else 0.0

            # Store the raw record data for cancellation
            raw_record = {
                "request_type": r.get("request_type"),
                "created_date": r.get("created_date"),
                "leave_description": r.get("leave_description", "")
            }

            rows.append({
                "id": record_id,
                "Type": "Hours Earned",
                "Date": pd.to_datetime(date_earned) if date_earned else pd.NaT,
                "Status": status,
                "Expiry Date": (pd.to_datetime(expiry_date) if expiry_date else pd.NaT),
                "Supervisor": sup,
                "Hours": hours_earned,
                "Claimed": claimed,
                "Remaining": remaining,
                "Description": desc,
                "start_time": format_time_12hr(r.get("start_time")),  # Should convert to AM/PM
                "end_time": format_time_12hr(r.get("end_time")),  
                "raw_record": raw_record,
            })

        elif rtype == "Apply for time off":
            # Time off (claims)
            record_id = r.get("id")
            d = r.get("start_date") or r.get("date_to_clear")
            
            # Store the raw record data for cancellation
            raw_record = {
                "request_type": r.get("request_type"),
                "created_date": r.get("created_date"),
                "leave_description": r.get("leave_description", "")
            }
            
            rows.append({
                "id": record_id,
                "Type": "Time Off",
                "Date": pd.to_datetime(d) if d else pd.NaT,
                "Status": status,
                "Expiry Date": pd.NaT,
                "Supervisor": sup,
                "Hours": _f(r.get("hours_to_clear_num")),
                "Claimed": None,
                "Remaining": None,
                "Description": desc,
                "start_time": format_time_12hr(r.get("start_time")),  # Should convert to AM/PM
                "end_time": format_time_12hr(r.get("end_time")),  
                "raw_record": raw_record,
            })
        else:
            continue

    df = pd.DataFrame(rows)
    if not df.empty:
        # For display / filtering
        df["Date_str"] = df["Date"].dt.strftime("%Y-%m-%d")
        df["Expiry_str"] = df["Expiry Date"].dt.strftime("%Y-%m-%d").fillna("")
        # Cancelable = pending only
        df["Cancelable"] = (df["Status"] == "Pending") & df["Type"].isin(["Time Off", "Hours Earned"])
        
        # Replace empty strings with a display value
        df["start_time"] = df["start_time"].replace("", "—")
        df["end_time"] = df["end_time"].replace("", "—")
        
    return df


def show_records_tab(STAFF_ID: int):
    """Render the Staff Records tab."""
    
    st.title("All Past Records 📋")

    try:
        raw = _fetch_records()
        
        # Get FIFO breakdown from backend balance endpoint
        balance_data = get_balance(STAFF_ID)
        fifo_breakdown = balance_data.get("fifo_breakdown", [])
        
    except Exception as e:
        st.error(f"Failed to load records from backend: {e}")
        return
    
    df = _records_to_rows(raw, fifo_breakdown)
    if df.empty:
        st.caption("No records yet.")
        return

    # ---- Filters ----
    with st.expander("Show all records", expanded=True):
        f1, f2, f3 = st.columns([1, 1, 1])
        with f1:
            type_filter = st.multiselect("Type", sorted(df["Type"].dropna().unique().tolist()), default=[])
        with f2:
            status_filter = st.multiselect("Status", sorted(df["Status"].dropna().unique().tolist()), default=[])
        with f3:
            supervisor_filter = st.multiselect("Supervisor",
                                               sorted([s for s in df["Supervisor"].dropna().unique().tolist() if s]),
                                               default=[])

        cdr1, cdr2 = st.columns(2)
        with cdr1:
            min_d = df["Date"].min().date() if not df["Date"].isna().all() else None
            max_d = df["Date"].max().date() if not df["Date"].isna().all() else None
            if min_d and max_d:
                date_range = st.date_input("Date range", (min_d, max_d))
            else:
                date_range = None
        with cdr2:
            text_search = st.text_input("Search Description (contains)", "")

        # ---- Apply filters ----
        filt = df.copy()
        if type_filter:
            filt = filt[filt["Type"].isin(type_filter)]
        if status_filter:
            filt = filt[filt["Status"].isin(status_filter)]
        if supervisor_filter:
            filt = filt[filt["Supervisor"].isin(supervisor_filter)]
        if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
            start_d, end_d = date_range
            if start_d and end_d:
                mask = (filt["Date"].dt.date >= start_d) & (filt["Date"].dt.date <= end_d)
                filt = filt[mask]
        if text_search.strip():
            mask = filt["Description"].fillna("").str.contains(text_search, case=False, na=False)
            filt = filt[mask]

        if filt.empty:
            st.caption("No matching records.")
            return

        # Sort newest first
        filt = filt.sort_values(by=["Date", "Type"], ascending=[False, True]).reset_index(drop=True)
        
        display = filt.copy()
        display_table = (
            display
            .drop(columns=["Date", "Expiry Date", "id", "Cancelable"], errors="ignore")
            .rename(columns={"Date_str": "Date", "Expiry_str": "Expiry Date"})
        )[["Type", "Date", "Status", "Expiry Date", "Supervisor", "Hours", "Claimed", "Remaining", "start_time", "end_time", "Description"]]

        # Rename the time columns for better display
        display_table = display_table.rename(columns={
            "start_time": "Start Time",
            "end_time": "End Time"
        })

        st.subheader("Filtered Records")
        st.dataframe(display_table, use_container_width=True)

        # ----- CANCEL SECTION -----
        st.divider()
        st.subheader("🗑️ Cancel Pending Requests")

        cancelable = filt[filt["Cancelable"] == True]

        if cancelable.empty:
            st.info("No pending requests available to cancel.")
        else:
            st.caption(f"{len(cancelable)} pending request(s) available to cancel")
            
            # Use form to prevent reruns
            with st.form("cancel_form"):
                selected_indices = []
                
                # List checkboxes neatly - Type, Date, Hours format
                for row_idx, row in cancelable.iterrows():
                    checkbox_label = f"{row['Type']} / {row['Date_str']} / {row['Hours']:.1f}h"
                    if st.checkbox(checkbox_label, key=f"cancel_{row_idx}"):
                        selected_indices.append(row_idx)
                
                # Cancel button
                submitted = st.form_submit_button(
                    "🗑️ Cancel Selected",
                    type="primary",
                    use_container_width=True
                )
            
            if submitted:
                if not selected_indices:
                    st.warning("⚠️ Please select at least one request to cancel.")
                else:
                    success_count = 0
                    error_count = 0
                    error_messages = []
                    
                    with st.spinner(f"Cancelling {len(selected_indices)} request(s)..."):
                        for idx in selected_indices:
                            record_id = cancelable.loc[idx, "id"]
                            result = cancel_pending_request(record_id)
                            
                            if result.get("ok", False):
                                success_count += 1
                            else:
                                error_count += 1
                                error_messages.append(result.get("message", "Unknown error"))
                    
                    # Show results
                    if success_count > 0:
                        st.toast(f"Successfully cancelled {success_count} request(s)", icon="✅")
                    if error_count > 0:
                        st.toast(f"❌ Failed to cancel {error_count} request(s)", icon="❌")
                        with st.expander("❌ Error Details"):
                            for msg in error_messages:
                                st.error(msg)
                    
                    # Clear cache and rerun
                    st.cache_data.clear()
                    st.rerun()
        