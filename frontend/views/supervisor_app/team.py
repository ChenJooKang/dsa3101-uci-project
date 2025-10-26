# team.py
import streamlit as st
import pandas as pd

def _staff_num(name: str) -> int:
    import re
    m = re.match(r".*?(\d+)$", str(name).strip())
    return int(m.group(1)) if m else 10**9

def render(RAW):
    st.header("👥 Team Overview")

    df = RAW.copy()
    if df.empty:
        st.info("No records for your team yet.")
        return

    df["Supervisor"] = df.get("Supervisor", df.get("supervisor_name"))
    df["Employee"]   = df.get("Employee", df.get("staff_name"))
    df["Type"]       = df.get("Type", df.get("request_type"))
    df["status"]     = df.get("status", df.get("approval_status"))
    df["Earned (h)"] = pd.to_numeric(df.get("Earned (h)"), errors="coerce")
    df["Used (h)"]   = pd.to_numeric(df.get("Used (h)"),   errors="coerce")

    me = st.session_state.get("username","")
    team = df[df["Supervisor"].astype(str).str.lower() == me.lower()].copy()
    if team.empty:
        st.info("No records for your team yet.")
        return

    team["is_record"] = team["Type"].astype(str).str.contains("record time off", case=False, na=False)
    team["is_apply"]  = team["Type"].astype(str).str.contains("apply for time off", case=False, na=False)
    team["ok"]        = team["status"].astype(str).str.lower().eq("approved")

    earned = team[team["is_record"] & team["ok"]].groupby("Employee")["Earned (h)"].sum(min_count=1)
    used   = team[team["is_apply"]  & team["ok"]].groupby("Employee")["Used (h)"].sum(min_count=1)

    out = pd.DataFrame({"Name": earned.index.union(used.index)}).sort_values("Name")
    out["Earned Hours"]    = out["Name"].map(earned).fillna(0.0).astype(float)
    out["Used Hours"]      = out["Name"].map(used).fillna(0.0).astype(float)
    out["Cleared Hours"]   = (out["Earned Hours"] - out["Used Hours"]).clip(lower=0.0)
    out["Available Hours"] = out["Cleared Hours"]
    out["Utilization %"]   = out.apply(lambda r: (r["Used Hours"]/r["Earned Hours"]*100.0) if r["Earned Hours"]>0 else 0.0, axis=1)
    out["_order"]          = out["Name"].apply(_staff_num)
    out = out.sort_values(["_order","Name"]).drop(columns=["_order"]).reset_index(drop=True)

    st.dataframe(
        out,
        use_container_width=True, hide_index=True,
        column_config={
            "Name": st.column_config.TextColumn("Employee"),
            "Earned Hours": st.column_config.NumberColumn("Earned (h)", format="%.1f"),
            "Used Hours": st.column_config.NumberColumn("Used (h)", format="%.1f"),
            "Cleared Hours": st.column_config.NumberColumn("Cleared (h)", format="%.1f"),
            "Available Hours": st.column_config.NumberColumn("Available (h)", format="%.1f"),
            "Utilization %": st.column_config.ProgressColumn(
                "Utilization", help="Used / Earned × 100", format="%.1f%%", min_value=0, max_value=100
            ),
        },
    )
