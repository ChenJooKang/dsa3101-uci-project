#views/supervisor_app/team.py
import streamlit as st
import pandas as pd
from helpers import get_supervisor_self_team_balances 

def _staff_num(name: str) -> int:
    import re
    m = re.match(r".*?(\d+)$", str(name).strip())
    return int(m.group(1)) if m else 10**9

def render(RAW):
    """Render the Team Overview view showing all supervised staff, their leave balances, and recent activities."""
    st.header("👥 Team Overview")

    df = RAW.copy()
    if df.empty:
        st.info("No records for your team yet.")
        return

    me = st.session_state.get("username", "")
    df["Supervisor"] = df.get("Supervisor", df.get("supervisor_name"))
    team = df[df["Supervisor"].astype(str).str.lower() == me.lower()].copy()
    if team.empty:
        st.info("No records for your team yet.")
        return

    staff_names = (
        team["staff_name"].dropna().unique().tolist()
        if "staff_name" in team.columns
        else team["Employee"].dropna().unique().tolist()
    )

    balances = get_supervisor_self_team_balances(include_breakdown=False)
    items = balances.get("items") or []
    balance_map = {it.get("staff_name"): it for it in items}
    
    out = pd.DataFrame({"Name": staff_names}).sort_values("Name").reset_index(drop=True)

    def _get(n, k):
        m = balance_map.get(n) or {}
        v = m.get(k)
        try:
            return float(v) if v is not None else 0.0
        except Exception:
            return 0.0

    out["Earned Hours"]    = out["Name"].apply(lambda n: _get(n, "earned_hours"))
    out["Used Hours"]      = out["Name"].apply(lambda n: _get(n, "used_hours"))
    out["Available Hours"] = out["Name"].apply(lambda n: _get(n, "claimable_hours"))
    out["Utilization %"]   = out.apply(
        lambda r: (r["Used Hours"] / r["Earned Hours"] * 100.0) if r["Earned Hours"] > 0 else 0.0,
        axis=1,
    )
    out["_order"] = out["Name"].apply(_staff_num)
    out = out.sort_values(["_order", "Name"]).drop(columns=["_order"]).reset_index(drop=True)

    st.dataframe(
        out.fillna(0),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Name": st.column_config.TextColumn("Employee"),
            "Earned Hours": st.column_config.NumberColumn("Earned (h)", format="%.1f"),
            "Used Hours": st.column_config.NumberColumn("Used (h)", format="%.1f"),
            "Available Hours": st.column_config.NumberColumn("Available (h)", format="%.1f"),
            "Utilization %": st.column_config.ProgressColumn(
                "Utilization", help="Used / Earned × 100", format="%.1f%%", min_value=0, max_value=100
            ),
        },
    )
