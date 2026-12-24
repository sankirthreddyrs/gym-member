"""Streamlit frontend for the Campus Gym Membership Manager.

All data operations communicate exclusively with the FastAPI REST API via HTTP.
"""

from datetime import date, timedelta
import os
from typing import Any

import pandas as pd
import requests
import streamlit as st

API_BASE_URL: str = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT_SECONDS: int = 10

PLAN_OPTIONS: tuple[str, ...] = ("Monthly", "Quarterly", "Half-Yearly", "Annual")
STATUS_OPTIONS: tuple[str, ...] = ("Active", "Expired", "Frozen")
PLAN_DURATION_DAYS: dict[str, int] = {
    "Monthly": 30,
    "Quarterly": 90,
    "Half-Yearly": 180,
    "Annual": 365,
}


def format_api_error(response: requests.Response) -> str:
    """Extract a readable error message from a FastAPI error response."""
    try:
        payload = response.json()
    except ValueError:
        return f"Request failed (HTTP {response.status_code}): {response.text or 'Unknown error'}"

    detail = payload.get("detail")
    if isinstance(detail, list):
        messages = []
        for err in detail:
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            msg = err.get("msg", "Invalid value")
            messages.append(f"{loc}: {msg}" if loc else msg)
        return f"Validation error (HTTP {response.status_code}): " + "; ".join(messages)
    if isinstance(detail, dict):
        return f"Error (HTTP {response.status_code}): {detail.get('message', detail)}"
    if detail:
        return f"Error (HTTP {response.status_code}): {detail}"
    return f"Request failed (HTTP {response.status_code})."


def api_request(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> requests.Response | None:
    """Send an HTTP request to the FastAPI backend and handle connectivity errors."""
    url = f"{API_BASE_URL}{path}"
    try:
        return requests.request(
            method=method,
            url=url,
            params=params,
            json=json_body,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.exceptions.RequestException as exc:
        st.error(
            f"Unable to reach the FastAPI backend at `{API_BASE_URL}`. "
            f"Ensure the server is running and try again.\n\nDetails: {exc}"
        )
        return None


def calculate_expiry_date(join_date_str: str, plan_type: str) -> date:
    """Estimate membership expiry date from join_date (YYYY-MM-DD) and plan_type."""
    join_dt = date.fromisoformat(join_date_str)
    duration = PLAN_DURATION_DAYS.get(plan_type, 30)
    return join_dt + timedelta(days=duration)


def build_members_dataframe(members: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert raw member dicts into a pandas DataFrame with calculated expiry dates."""
    if not members:
        return pd.DataFrame()

    today = date.today()
    rows = []
    for member in members:
        expiry = calculate_expiry_date(member["join_date"], member["plan_type"])
        days_remaining = (expiry - today).days
        rows.append(
            {
                "ID": member["member_id"],
                "Member Name": member["member_name"],
                "Plan Type": member["plan_type"],
                "Join Date": member["join_date"],
                "Status": member["membership_status"],
                "Expiry Date": expiry.isoformat(),
                "Days Remaining": days_remaining,
            }
        )
    return pd.DataFrame(rows)


def fetch_analytics() -> dict[str, Any] | None:
    """Fetch aggregate membership analytics from GET /analytics/summary."""
    resp = api_request("GET", "/analytics/summary")
    if resp is None:
        return None
    if resp.status_code != 200:
        st.error(format_api_error(resp))
        return None
    return resp.json()


def fetch_members(
    status: str | None = None,
    plan_type: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]] | None:
    """Fetch members from GET /members with optional filter query parameters."""
    params: dict[str, str] = {}
    if status and status != "All":
        params["status"] = status
    if plan_type and plan_type != "All":
        params["plan_type"] = plan_type
    if search and search.strip():
        params["search"] = search.strip()

    resp = api_request("GET", "/members", params=params or None)
    if resp is None:
        return None
    if resp.status_code != 200:
        st.error(format_api_error(resp))
        return None
    return resp.json()


def show_flash_message() -> None:
    """Display and clear a one-time status message stored before st.rerun()."""
    flash = st.session_state.pop("flash_message", None)
    if flash:
        level, text = flash
        if level == "success":
            st.success(text)
        else:
            st.error(text)


def render_dashboard_view() -> None:
    """Render KPI metrics, status/plan charts, and renewal alerts."""
    st.subheader("Dashboard & Analytics")

    summary = fetch_analytics()
    members = fetch_members()
    if summary is None or members is None:
        return

    status_summary = summary.get("status_summary", {})
    plan_breakdown = summary.get("plan_breakdown", {})

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Total Members", summary.get("total_members", 0))
    col2.metric("Most Popular Plan", summary.get("most_popular_plan") or "N/A")
    col3.metric("Active Members", status_summary.get("Active", 0))
    col4.metric("Expired Members", status_summary.get("Expired", 0))
    col5.metric("Frozen Members", status_summary.get("Frozen", 0))

    st.divider()

    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.markdown("#### Membership Status Summary")
        status_df = pd.DataFrame(
            {
                "Status": list(STATUS_OPTIONS),
                "Members": [status_summary.get(s, 0) for s in STATUS_OPTIONS],
            }
        ).set_index("Status")
        st.bar_chart(status_df)

    with chart_col2:
        st.markdown("#### Plan Type Breakdown")
        plan_df = pd.DataFrame(
            {
                "Plan Type": list(PLAN_OPTIONS),
                "Members": [plan_breakdown.get(p, 0) for p in PLAN_OPTIONS],
            }
        ).set_index("Plan Type")
        st.bar_chart(plan_df)

    st.divider()
    st.markdown("#### Renewal Alerts")

    if not members:
        st.info("No members found yet. Add members to track renewal alerts.")
        return

    df = build_members_dataframe(members)
    expired_df = df[(df["Status"] == "Expired") | (df["Days Remaining"] < 0)].copy()
    expiring_soon_df = df[
        (df["Status"] == "Active")
        & (df["Days Remaining"] >= 0)
        & (df["Days Remaining"] <= 7)
    ].copy()

    if expired_df.empty and expiring_soon_df.empty:
        st.success("All active memberships are up to date with no renewals due within 7 days.")
        return

    if not expired_df.empty:
        st.warning(f"Expired / Past-Due Members ({len(expired_df)})")
        st.dataframe(expired_df, use_container_width=True, hide_index=True)

    if not expiring_soon_df.empty:
        st.info(f"Active Members Expiring Within 7 Days ({len(expiring_soon_df)})")
        st.dataframe(expiring_soon_df, use_container_width=True, hide_index=True)


def render_add_member_view() -> None:
    """Render the form for creating a new gym member via POST /members."""
    st.subheader("Add New Member")

    with st.form("add_member_form", clear_on_submit=True):
        member_name = st.text_input("Member Name", max_chars=100, placeholder="e.g. Jordan Lee")
        plan_type = st.selectbox("Plan Type", options=PLAN_OPTIONS)
        join_date = st.date_input("Join Date", value=date.today())
        membership_status = st.selectbox("Membership Status", options=STATUS_OPTIONS)
        submitted = st.form_submit_button("Add Member", type="primary")

    if submitted:
        cleaned_name = member_name.strip()
        if not cleaned_name:
            st.error("Member Name is required and cannot be blank.")
            return

        payload = {
            "member_name": cleaned_name,
            "plan_type": plan_type,
            "join_date": join_date.isoformat(),
            "membership_status": membership_status,
        }
        resp = api_request("POST", "/members", json_body=payload)
        if resp is None:
            return
        if resp.status_code == 201:
            created = resp.json()
            st.success(
                f"Added member #{created['member_id']}: {created['member_name']} "
                f"({created['plan_type']} - {created['membership_status']})."
            )
        else:
            st.error(format_api_error(resp))


def render_manage_members_view() -> None:
    """Render search/filter controls, member table, edit/renew form, and delete section."""
    st.subheader("Manage Members")
    show_flash_message()

    filter_col1, filter_col2, filter_col3 = st.columns([2, 1, 1])
    with filter_col1:
        search_query = st.text_input("Search by Name", placeholder="Type a member name...")
    with filter_col2:
        status_filter = st.selectbox("Filter by Status", options=("All", *STATUS_OPTIONS))
    with filter_col3:
        plan_filter = st.selectbox("Filter by Plan Type", options=("All", *PLAN_OPTIONS))

    members = fetch_members(
        status=status_filter,
        plan_type=plan_filter,
        search=search_query,
    )
    if members is None:
        return

    if not members:
        st.info("No members match the selected filters.")
        return

    st.markdown(f"**Showing {len(members)} member(s)**")
    df = build_members_dataframe(members)
    st.dataframe(df, use_container_width=True, hide_index=True)

    member_options = {
        f"{m['member_id']} - {m['member_name']}": m for m in members
    }
    labels = list(member_options.keys())

    st.divider()
    st.markdown("#### Edit / Renew Member")
    edit_label = st.selectbox("Select member to edit or renew", options=labels, key="edit_select")
    selected_edit = member_options[edit_label]

    with st.form(f"edit_member_form_{selected_edit['member_id']}"):
        new_name = st.text_input(
            "Member Name",
            value=selected_edit["member_name"],
            max_chars=100,
        )
        new_plan = st.selectbox(
            "Plan Type",
            options=PLAN_OPTIONS,
            index=PLAN_OPTIONS.index(selected_edit["plan_type"]),
        )
        new_join_date = st.date_input(
            "Join Date",
            value=date.fromisoformat(selected_edit["join_date"]),
        )
        new_status = st.selectbox(
            "Membership Status",
            options=STATUS_OPTIONS,
            index=STATUS_OPTIONS.index(selected_edit["membership_status"]),
        )
        update_submitted = st.form_submit_button("Save Changes", type="primary")

    if update_submitted:
        cleaned_name = new_name.strip()
        if not cleaned_name:
            st.error("Member Name is required and cannot be blank.")
        else:
            payload = {
                "member_name": cleaned_name,
                "plan_type": new_plan,
                "join_date": new_join_date.isoformat(),
                "membership_status": new_status,
            }
            resp = api_request("PUT", f"/members/{selected_edit['member_id']}", json_body=payload)
            if resp is not None:
                if resp.status_code == 200:
                    updated = resp.json()
                    st.session_state["flash_message"] = (
                        "success",
                        f"Updated member #{updated['member_id']} ({updated['member_name']}).",
                    )
                    st.rerun()
                else:
                    st.error(format_api_error(resp))

    st.divider()
    st.markdown("#### Delete Member")
    delete_label = st.selectbox("Select member to delete", options=labels, key="delete_select")
    selected_delete = member_options[delete_label]

    confirm_delete = st.checkbox(
        "I confirm I want to delete this member",
        key=f"confirm_delete_{selected_delete['member_id']}",
    )
    if st.button("Delete Member", type="secondary", disabled=not confirm_delete):
        resp = api_request("DELETE", f"/members/{selected_delete['member_id']}")
        if resp is not None:
            if resp.status_code == 200:
                st.session_state["flash_message"] = (
                    "success",
                    f"Deleted member #{selected_delete['member_id']} ({selected_delete['member_name']}).",
                )
                st.rerun()
            else:
                st.error(format_api_error(resp))


def main() -> None:
    """Configure the Streamlit page and render the selected navigation view."""
    st.set_page_config(
        page_title="Campus Gym Membership Manager",
        layout="wide",
    )

    st.title("Campus Gym Membership Manager")
    st.caption("Track memberships, renewals, and plan analytics via the FastAPI backend.")

    with st.sidebar:
        st.header("Navigation")
        selected_view = st.radio(
            "Go to",
            options=("Dashboard & Analytics", "Add Member", "Manage Members"),
            label_visibility="collapsed",
        )
        st.divider()
        st.caption(f"API Endpoint:\n`{API_BASE_URL}`")

    if selected_view == "Dashboard & Analytics":
        render_dashboard_view()
    elif selected_view == "Add Member":
        render_add_member_view()
    else:
        render_manage_members_view()


if __name__ == "__main__":
    main()
