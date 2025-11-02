# views/supervisor_app/team.py
from __future__ import annotations
import re
import pandas as pd
import streamlit as st
from helpers import get_supervisor_self_team_balances 


def _staff_num(name: str) -> int:
    """Extract trailing numeric id for natural sorting (Staff 10 before Staff 100)."""
    m = re.match(r".*?(\d+)$", str(name).strip())
    return int(m.group(1)) if m else 10**9

def _pick(df: pd.DataFrame, *cands: str) -> str | None:
    """Return first existing col name from candidates."""
    for c in cands:
        if c in df.columns:
            return c
    return None

def _calc_person_stats(df_person: pd.DataFrame,
                       type_col: str,
                       status_col: str,
                       earned_col: str,
                       used_col: str) -> tuple[float, float, float]:
    """
    My-Stats math:
      earned = sum Earned(h) for approved 'Record time off'
      used   = sum Used(h)   for approved 'Apply for time off'
      available = max(0, earned - used)
    """
    if df_person.empty:
        return 0.0, 0.0, 0.0

    types  = df_person[type_col].astype(str)
    status = df_person[status_col].astype(str).str.lower()

    is_record = types.str.contains("record time off", case=False, na=False)
    is_apply  = types.str.contains("apply for time off",  case=False, na=False)
    approved  = status.eq("approved")

    earned = float(pd.to_numeric(
        df_person.loc[is_record & approved, earned_col],
        errors="coerce"
    ).fillna(0).sum())

    used = float(pd.to_numeric(
        df_person.loc[is_apply & approved, used_col],
        errors="coerce"
    ).fillna(0).sum())

    available = max(0.0, earned - used)
    return earned, used, available


def render(RAW: pd.DataFrame):
    """Render Team Overview using balances API (preferred) with safe local fallback."""
    st.header("👥 Team Overview")

    if RAW is None or RAW.empty:
        st.info("No records for your team yet.")
        return

    sup_col   = _pick(RAW, "Supervisor", "supervisor_name")
    name_col  = _pick(RAW, "staff_name", "Employee")
    type_col  = _pick(RAW, "Type", "request_type")
    status_col= _pick(RAW, "status", "approval_status")
    earned_col= _pick(RAW, "Earned (h)", "hours_earned")
    used_col  = _pick(RAW, "Used (h)",   "hours_to_clear")

    if sup_col is None or name_col is None:
        st.error("Missing required staff/supervisor columns in data.")
        return

    me = (st.session_state.get("username") or "").strip()
    if not me:
        st.warning("You are not logged in.")
        return

    team = RAW[RAW[sup_col].astype(str).str.lower() == me.lower()].copy()
    if team.empty:
        st.info("No records for your team yet.")
        return

    staff_names = sorted(
        team[name_col].dropna().astype(str).unique().tolist(),
        key=_staff_num
    )


    api_ok = False
    try:
        res = get_supervisor_self_team_balances(include_breakdown=False)  # {'items': [{staff_name, earned_hours, used_hours, claimable_hours}, ...]}
        items = (res or {}).get("items") or []
        if isinstance(items, list) and items:
            api_map = {str(it.get("staff_name", "")).strip(): it for it in items}
            rows_api = []
            for nm in staff_names:
                it = api_map.get(nm)
                if not it:
                    continue
                try:
                    earned = float(it.get("earned_hours") or 0.0)
                    used = float(it.get("used_hours") or 0.0)
                    avail = float(it.get("claimable_hours") or max(0.0, earned - used))
                except Exception:
                    earned = used = avail = 0.0
                util = (used / earned * 100.0) if earned > 0 else 0.0
                rows_api.append({
                    "Name": nm,
                    "Earned (h)": round(earned, 1),
                    "Used (h)": round(used, 1),
                    "Available (h)": round(avail, 1),
                    "Utilization %": util,
                })
            out = pd.DataFrame(rows_api)
            if not out.empty:
                api_ok = True
    except Exception:
        api_ok = False


    if not api_ok:
        need = [type_col, status_col, earned_col, used_col]
        if any(c is None for c in need):
            st.error("Balances API not available and missing columns for local fallback.")
            return

        rows_local = []
        for nm in staff_names:
            dfp = team[team[name_col].astype(str) == nm]
            earned, used, avail = _calc_person_stats(dfp, type_col, status_col, earned_col, used_col)
            util = (used / earned * 100.0) if earned > 0 else 0.0
            rows_local.append({
                "Name": nm,
                "Earned (h)": round(earned, 1),
                "Used (h)": round(used, 1),
                "Available (h)": round(avail, 1),
                "Utilization %": util,
            })
        out = pd.DataFrame(rows_local)

    if out.empty:
        st.info("No balances found.")
        return

    out["_order"] = out["Name"].apply(_staff_num)
    out = out.sort_values(["_order", "Name"]).drop(columns=["_order"]).reset_index(drop=True)

    st.dataframe(
        out,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Name": st.column_config.TextColumn("Employee"),
            "Earned (h)": st.column_config.NumberColumn("Earned (h)", format="%.1f"),
            "Used (h)": st.column_config.NumberColumn("Used (h)", format="%.1f"),
            "Available (h)": st.column_config.NumberColumn("Available (h)", format="%.1f"),
            "Utilization %": st.column_config.ProgressColumn(
                "Utilization", help="Used / Earned × 100",
                format="%.1f%%", min_value=0, max_value=100
            ),
        },
    )
