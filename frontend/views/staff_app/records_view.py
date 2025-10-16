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
    date = row["Date"]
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
            type_filter = st.multiselect("Type", sorted(df["Type"].dropna().unique().tolist()), default=[])
        with f2:
            status_filter = st.multiselect("Status", sorted(df["Status"].dropna().unique().tolist()), default=[])
        with f3:
            supervisor_filter = st.multiselect("Supervisor", sorted([s for s in df["Supervisor"].dropna().unique().tolist() if s]), default=[])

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

        # --- Display section ---
        if filt.empty:
            st.caption("No matching records.")
            return

        # Sort records
        filt = filt.sort_values(by=["Date", "Type"], ascending=[False, True])

        st.subheader("Filtered Records")

        # card style entries with buttons instead
        for idx, row in filt.iterrows():
            with st.container(border=True):
                c1, c2, c3 = st.columns([2, 1, 1])
                with c1:
                    st.markdown(f"**{row['Type']}** — {row['Date']}")
                    st.caption(f"Supervisor: {row['Supervisor']}")
                    st.write(f"**Hours:** {row['Hours']}")
                    if row['Description']:
                        st.write(f"**Description:** {row['Description']}")
                with c2:
                    st.write(f"**Status:** {row['Status']}")
                    if row.get("Expiry Date"):
                        exp = row["Expiry Date"]
                        if pd.notnull(exp):
                            st.write(f"Expiry: {exp}")
                # with c3:
                #     # Show cancel button for Pending Time Off or Pending Hours Earned
                #     if row["Status"] == "Pending" and row["Type"] in ["Time Off", "Hours Earned"]:
                #         confirm_key = f"confirm_{idx}"
                #         cancel_key = f"cancel_{idx}"

                #         # Step 1: Show initial Cancel button
                #         if st.button("🗑️ Cancel", key=cancel_key):
                #             st.session_state[confirm_key] = True  # set a temporary flag

                #         # Step 2: If flag is set, ask for confirmation
                #         if st.session_state.get(confirm_key, False):
                #             st.warning(f"Are you sure you want to cancel this {row['Type']} entry on {row['Date']}?")
                #             c_yes, c_no = st.columns([1, 1])
                #             with c_yes:
                #                 if st.button("Yes, Cancel", key=f"yes_{idx}"):
                #                     if row["Type"] == "Time Off":
                #                         # Remove from claims
                #                         st.session_state.db["claims"] = [
                #                             c for c in st.session_state.db["claims"]
                #                             if not (
                #                                 c["staff_id"] == STAFF_ID and 
                #                                 c["date"] == row["Date"] and 
                #                                 c.get("reason", "") == row["Description"]
                #                             )
                #                         ]
                #                     elif row["Type"] == "Hours Earned":
                #                         # Remove from earned
                #                         st.session_state.db["earned"] = [
                #                             e for e in st.session_state.db["earned"]
                #                             if not (
                #                                 e["staff_id"] == STAFF_ID and 
                #                                 e["date"] == row["Date"] and 
                #                                 e.get("description", "") == row["Description"]
                #                             )
                #                         ]
                #                     st.success(f"Cancelled {row['Type']} entry on {row['Date']}")
                #                     # clear the flag and rerun
                #                     st.session_state[confirm_key] = False
                #                     st.rerun()
                #             with c_no:
                #                 if st.button("No", key=f"no_{idx}"):
                #                     st.session_state[confirm_key] = False  # clear the flag


                with c3:
                    # Show cancel button for Pending Time Off or Pending Hours Earned
                    if row["Status"] == "Pending" and row["Type"] in ["Time Off", "Hours Earned"]:
                        confirm_key = f"confirm_{idx}"
                        cancel_key = f"cancel_{idx}"
                
                        # Step 1: Show initial Cancel button
                        if st.button("🗑️ Cancel", key=cancel_key):
                            st.session_state[confirm_key] = True  # set a temporary flag
                
                        # Step 2: Ask for confirmation
                        if st.session_state.get(confirm_key, False):
                            st.warning(f"Are you sure you want to cancel this {row['Type']} entry on {row['Date']}?")
                            c_yes, c_no = st.columns([1, 1])
                            with c_yes:
                                if st.button("Yes, Cancel", key=f"yes_{idx}"):
                                    cancel_record(STAFF_ID, row)  # call the helper function
                                    st.session_state[confirm_key] = False
                                    st.rerun()
                            with c_no:
                                if st.button("No", key=f"no_{idx}"):
                                    st.session_state[confirm_key] = False
                