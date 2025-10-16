#

# import streamlit as st
# import pandas as pd

# def show_records_tab(STAFF_ID):
#     st.title("All Past Records 📋")
#     db = st.session_state.db
#     rows = []

#     for e in db["earned"]:
#         if e["staff_id"] != STAFF_ID: 
#             continue
#         rows.append({
#             "Type": "Hours Earned",
#             "Date": e["date"],
#             "Status": e.get("status", ""),
#             "Expiry Date": e.get("expiry_date"),
#             "Supervisor": e.get("supervisor", ""),
#             "Hours": e.get("hours", ""),
#             "Description": e.get("description", ""),
#         })
#     for c in db["claims"]:
#         if c["staff_id"] != STAFF_ID: 
#             continue
#         rows.append({
#             "Type": "Time Off",
#             "Date": c["date"],
#             "Status": c.get("status", ""),
#             "Expiry Date": None,
#             "Supervisor": c.get("supervisor", ""),
#             "Hours": c.get("duration_hours", ""),
#             "Description": c.get("reason", ""),
#         })

#     with st.expander("Show all records"):
#         if not rows:
#             st.caption("No records yet.")
#             return
#         df = pd.DataFrame(rows)

#         # filters
#         f1, f2, f3 = st.columns([1, 1, 1])
#         with f1:
#             type_filter = st.multiselect("Type", sorted(df["Type"].dropna().unique().tolist()), default=[])
#         with f2:
#             status_filter = st.multiselect("Status", sorted(df["Status"].dropna().unique().tolist()), default=[])
#         with f3:
#             supervisor_filter = st.multiselect("Supervisor", sorted([s for s in df["Supervisor"].dropna().unique().tolist() if s]), default=[])

#         cdr1, cdr2 = st.columns(2)
#         with cdr1:
#             min_d = pd.to_datetime(df["Date"]).min().date()
#             max_d = pd.to_datetime(df["Date"]).max().date()
#             date_range = st.date_input("Date range", (min_d, max_d))
#         with cdr2:
#             text_search = st.text_input("Search Description (contains)", "")

#         filt = df.copy()
#         if type_filter: filt = filt[filt["Type"].isin(type_filter)]
#         if status_filter: filt = filt[filt["Status"].isin(status_filter)]
#         if supervisor_filter: filt = filt[filt["Supervisor"].isin(supervisor_filter)]
#         if isinstance(date_range, (list, tuple)) and len(date_range) == 2:
#             start_d, end_d = date_range
#             if start_d and end_d:
#                 filt = filt[(pd.to_datetime(filt["Date"]).dt.date >= start_d) & (pd.to_datetime(filt["Date"]).dt.date <= end_d)]
#         if text_search.strip():
#             mask = filt["Description"].fillna("").str.contains(text_search, case=False, na=False)
#             filt = filt[mask]

#         disp = filt.copy()
#         disp["Date"] = pd.to_datetime(disp["Date"]).dt.strftime("%Y-%m-%d")
#         disp["Expiry Date"] = disp["Expiry Date"].apply(lambda x: x.strftime("%Y-%m-%d") if pd.notnull(x) else "")
#         disp = disp.sort_values(by=["Date", "Type"], ascending=[False, True])
#         st.dataframe(disp[["Type", "Date", "Status", "Expiry Date", "Supervisor", "Hours", "Description"]],
#                      hide_index=True, use_container_width=True)


import streamlit as st
import pandas as pd

def cancel_record(STAFF_ID, row):
    """
    Cancel a pending record (Time Off or Hours Earned) for a staff member.
    """
    record_type = row["Type"]
    date = row["Date"]                 # keep as original type (date/datetime/str as stored)
    description = row.get("Description", "")

    if record_type == "Time Off":
        st.session_state.db["claims"] = [
            c for c in st.session_state.db["claims"]
            if not (
                c["staff_id"] == STAFF_ID and
                c["date"] == date and
                c.get("reason", "") == description
            )
        ]
    elif record_type == "Hours Earned":
        st.session_state.db["earned"] = [
            e for e in st.session_state.db["earned"]
            if not (
                e["staff_id"] == STAFF_ID and
                e["date"] == date and
                e.get("description", "") == description
            )
        ]
    st.success(f"Cancelled {record_type} entry on {date}")


def show_records_tab(STAFF_ID):
    st.title("All Past Records 📋")
    db = st.session_state.db
    rows = []

    # --- Build combined list of earned and claimed records ---
    for e in db["earned"]:
        if e["staff_id"] != STAFF_ID:
            continue
        rows.append({
            "Type": "Hours Earned",
            "Date": e["date"],
            "Status": e.get("status", ""),
            "Expiry Date": e.get("expiry_date"),
            "Supervisor": e.get("supervisor", ""),
            "Hours": e.get("hours", ""),
            "Description": e.get("description", ""),
        })
    for c in db["claims"]:
        if c["staff_id"] != STAFF_ID:
            continue
        rows.append({
            "Type": "Time Off",
            "Date": c["date"],
            "Status": c.get("status", ""),
            "Expiry Date": None,
            "Supervisor": c.get("supervisor", ""),
            "Hours": c.get("duration_hours", ""),
            "Description": c.get("reason", ""),
        })

    with st.expander("Show all records", expanded=True):
        if not rows:
            st.caption("No records yet.")
            return

        df = pd.DataFrame(rows)

        # --- Filters ---
        f1, f2, f3 = st.columns([1, 1, 1])
        with f1:
            type_filter = st.multiselect(
                "Type",
                sorted(df["Type"].dropna().unique().tolist()),
                default=[]
            )
        with f2:
            status_filter = st.multiselect(
                "Status",
                sorted(df["Status"].dropna().unique().tolist()),
                default=[]
            )
        with f3:
            supervisor_filter = st.multiselect(
                "Supervisor",
                sorted([s for s in df["Supervisor"].dropna().unique().tolist() if s]),
                default=[]
            )

        cdr1, cdr2 = st.columns(2)
        with cdr1:
            min_d = pd.to_datetime(df["Date"]).min().date()
            max_d = pd.to_datetime(df["Date"]).max().date()
            date_range = st.date_input("Date range", (min_d, max_d))
        with cdr2:
            text_search = st.text_input("Search Description (contains)", "")

        # --- Apply filters ---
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
                filt = filt[
                    (pd.to_datetime(filt["Date"]).dt.date >= start_d) &
                    (pd.to_datetime(filt["Date"]).dt.date <= end_d)
                ]
        if text_search.strip():
            mask = filt["Description"].fillna("").str.contains(text_search, case=False, na=False)
            filt = filt[mask]

                # --- Display section (single-click; warning stays until approved boxes are unchecked) ---
        if filt.empty:
            st.caption("No matching records.")
            return

        # Keep raw date; sort
        table = filt.copy().reset_index(drop=True)
        table["__raw_date"] = table["Date"]
        table = table.sort_values(by=["Date", "Type"], ascending=[False, True]).reset_index(drop=True)

        # Stable row id to avoid index drift (hidden index in editor)
        table["__rid"] = (
            table["Type"].astype(str) + "|" +
            table["Date"].astype(str) + "|" +
            table["Supervisor"].astype(str) + "|" +
            table["Hours"].astype(str) + "|" +
            table["Description"].astype(str)
        )

        # Pretty display copy
        display = table.copy()
        display["Date"] = pd.to_datetime(display["Date"]).dt.strftime("%Y-%m-%d")
        display["Expiry Date"] = display["Expiry Date"].apply(
            lambda x: x.strftime("%Y-%m-%d") if pd.notnull(x) else ""
        )

        # Only Pending rows are cancelable
        display["Cancelable"] = (display["Status"] == "Pending") & (
            display["Type"].isin(["Time Off", "Hours Earned"])
        )

        st.subheader("Filtered Records")

        # ---- Selection state: dict keyed by __rid ----
        sel_key = "records_select_state_by_id"
        if sel_key not in st.session_state:
            st.session_state[sel_key] = {}
        sel_state: dict = st.session_state[sel_key]

        # Track which approved/rejected rows are currently checked (to control the banner)
        invalid_key = "records_invalid_selected_rids"
        if invalid_key not in st.session_state:
            st.session_state[invalid_key] = set()
        invalid_selected: set = set(st.session_state[invalid_key])

        # Keep only visible keys in both structures
        visible_rids = display["__rid"].tolist()
        for rid in visible_rids:
            sel_state.setdefault(rid, False)
        for old in list(sel_state.keys()):
            if old not in visible_rids:
                sel_state.pop(old, None)
                invalid_selected.discard(old)

        # Build Select column from dict (aligned with current order)
        select_col = [bool(sel_state[rid]) for rid in visible_rids]

        # Editor DF with hidden stable index
        table_for_editor = display.copy()
        table_for_editor.insert(0, "Select", select_col)
        table_for_editor = table_for_editor.set_index("__rid", drop=True)

        edited = st.data_editor(
            table_for_editor[
                ["Select", "Type", "Date", "Status", "Expiry Date", "Supervisor", "Hours", "Description"]
            ],
            hide_index=True,
            use_container_width=True,
            column_config={
                "Select": st.column_config.CheckboxColumn(
                    "Select",
                    help="Pending rows can be cancelled. Checking an approved row will show a warning.",
                    default=False,
                ),
                "Hours": st.column_config.NumberColumn(format="%.2f"),
            },
            disabled=["Type", "Date", "Status", "Expiry Date", "Supervisor", "Hours", "Description"],
            key="records_editor",
        )

        # ---- Apply edits immediately; keep approved selections but mark them as invalid ----
        changed = False

        edited_rids = edited.index.tolist()         # __rid values
        edited_select = edited["Select"].tolist()
        can_by_rid = dict(zip(display["__rid"], display["Cancelable"]))

        for rid, sel in zip(edited_rids, edited_select):
            can_cancel = bool(can_by_rid.get(rid, False))

            # Update selection state
            if sel_state.get(rid, False) != sel:
                sel_state[rid] = sel
                changed = True

            # Maintain the set of invalid (approved/rejected) selections
            if sel and not can_cancel:
                invalid_selected.add(rid)
            elif not sel:
                invalid_selected.discard(rid)

        # Persist state & invalid set
        st.session_state[sel_key] = sel_state
        st.session_state[invalid_key] = invalid_selected

        # Show persistent message ONLY while at least one approved/rejected row is checked
        if invalid_selected:
            st.info("Selected rows are not Pending, so they cannot be cancelled.")

        # Rerun immediately so a single click “sticks”
        if changed:
            st.rerun()

        # Map selected rids -> original indices for cancellation (only pending ones)
        selected_rids = [rid for rid, v in sel_state.items() if v]
        rid_to_idx = {rid: i for i, rid in enumerate(table["__rid"])}
        cancelable_idxs = [
            rid_to_idx[rid] for rid in selected_rids if can_by_rid.get(rid, False)
        ]

        # Confirmation flow
        confirm_flag_key = "confirm_cancel_table"
        if confirm_flag_key not in st.session_state:
            st.session_state[confirm_flag_key] = False

        cA, _ = st.columns([1, 3])
        with cA:
            cancel_btn = st.button("🗑️ Cancel selected", key="cancel_selected_btn", disabled=(len(cancelable_idxs) == 0))

        # Step 1: Trigger confirmation
        if cancel_btn:
            st.session_state[confirm_flag_key] = True
            st.rerun()

        # Step 2: Show confirmation prompt
        if st.session_state[confirm_flag_key]:
            st.warning(f"Are you sure you want to cancel {len(cancelable_idxs)} selected record(s)?")
            cc1, cc2 = st.columns([1, 1])

            # ✅ YES BUTTON
            with cc1:
                if st.button("Yes, cancel now", key="confirm_yes"):
                    for i in cancelable_idxs:
                        row = {
                            "Type": table.loc[i, "Type"],
                            "Date": table.loc[i, "__raw_date"],   # original stored value
                            "Description": table.loc[i, "Description"],
                        }
                        cancel_record(STAFF_ID, row)

                    # Clear selections (including approved) & reset confirmation
                    for rid in list(sel_state.keys()):
                        sel_state[rid] = False
                    st.session_state[confirm_flag_key] = False
                    st.session_state["records_invalid_selected_rids"] = set()
                    st.rerun()

            # ✅ NO BUTTON — uncheck all boxes and close confirmation immediately
            with cc2:
                if st.button("No, keep them", key="confirm_no"):
                    for rid in list(sel_state.keys()):
                        sel_state[rid] = False  # uncheck all
                    st.session_state["records_invalid_selected_rids"] = set()
                    st.session_state[confirm_flag_key] = False
                    st.rerun()
