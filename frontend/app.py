"""Streamlit frontend for Campus Gym.

All data operations communicate exclusively with the FastAPI REST API over HTTP.
"""

from datetime import date, timedelta
import html
import os
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API_BASE_URL: str = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT_SECONDS: int = 10
HEALTH_TIMEOUT_SECONDS: int = 2
STYLES_PATH: Path = Path(__file__).resolve().parent / "styles.css"

PLAN_OPTIONS: tuple[str, ...] = ("Monthly", "Quarterly", "Half-Yearly", "Annual")
STATUS_OPTIONS: tuple[str, ...] = ("Active", "Expired", "Frozen")
PLAN_DURATION_DAYS: dict[str, int] = {
    "Monthly": 30,
    "Quarterly": 90,
    "Half-Yearly": 180,
    "Annual": 365,
}
MUTED_BAR_COLOR: str = "#5C7068"


def load_styles() -> None:
    """Load IBM Plex Sans from Google Fonts and inject the single minimal stylesheet."""
    st.markdown(
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">',
        unsafe_allow_html=True,
    )
    if STYLES_PATH.exists():
        css = STYLES_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def format_api_error(response: requests.Response) -> str:
    """Extract a concise error message from a FastAPI error response."""
    try:
        payload = response.json()
    except ValueError:
        return f"Request failed (HTTP {response.status_code})."

    detail = payload.get("detail")
    if isinstance(detail, list):
        messages = []
        for err in detail:
            loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
            msg = err.get("msg", "Invalid value")
            messages.append(f"{loc}: {msg}" if loc else msg)
        return "; ".join(messages)
    if isinstance(detail, dict):
        return str(detail.get("message", detail))
    if detail:
        return str(detail)
    return f"Request failed (HTTP {response.status_code})."


def is_api_online() -> bool:
    """Check whether the FastAPI backend responds to GET /health."""
    try:
        resp = requests.get(f"{API_BASE_URL}/health", timeout=HEALTH_TIMEOUT_SECONDS)
        return resp.status_code == 200
    except requests.exceptions.RequestException:
        return False


def render_offline_banner() -> None:
    """Show an offline notice with exact instructions to start the backend."""
    st.markdown(
        f"""
        <div class="offline-notice">
            <strong>Backend API is offline</strong><br>
            Could not reach <code>{html.escape(API_BASE_URL)}</code>.
            Start the FastAPI server with
            <code>.venv\\Scripts\\uvicorn.exe backend.main:app --reload</code>
            or run <code>run_app.bat</code>, then refresh this page.
        </div>
        """,
        unsafe_allow_html=True,
    )


def api_request(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> requests.Response | None:
    """Send an HTTP request to the FastAPI backend."""
    url = f"{API_BASE_URL}{path}"
    try:
        return requests.request(
            method=method,
            url=url,
            params=params,
            json=json_body,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.exceptions.RequestException:
        render_offline_banner()
        return None


def calculate_expiry_date(join_date_str: str, plan_type: str) -> date:
    """Calculate estimated expiry date from join_date (YYYY-MM-DD) and plan_type."""
    join_dt = date.fromisoformat(join_date_str)
    duration = PLAN_DURATION_DAYS.get(plan_type, 30)
    return join_dt + timedelta(days=duration)


def format_display_date(value: date | str) -> str:
    """Format a date as '31 Mar 2027' (no leading zero on day)."""
    dt = date.fromisoformat(value) if isinstance(value, str) else value
    return f"{dt.day} {dt.strftime('%b %Y')}"


def format_renewal_label(membership_status: str, days_remaining: int) -> tuple[str, str, str]:
    """Return (label, css_class, note) for a renewal table row.

    - Past-due expiry date (days_remaining < 0) shows "Xd overdue".
    - Manually expired with a future/today expiry date shows "Marked expired" plus a short note.
    - Active due today shows "Due today".
    - Active expiring in 1..7 days shows "Xd left".
    """
    if days_remaining < 0:
        return (f"{abs(days_remaining)}d overdue", "status-expired", "")
    if membership_status == "Expired":
        note = (
            "Expiry date hasn't passed. Check status."
            if days_remaining > 0
            else "Expiry date is today. Check status."
        )
        return ("Marked expired", "status-expired", note)
    if days_remaining == 0:
        return ("Due today", "status-expiring", "")
    return (f"{days_remaining}d left", "status-expiring", "")


def build_members_dataframe(members: list[dict[str, Any]]) -> pd.DataFrame:
    """Convert raw member records into a pandas DataFrame with expiry calculations."""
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
                "Name": member["member_name"],
                "Plan": member["plan_type"],
                "Join date": format_display_date(member["join_date"]),
                "Status": member["membership_status"],
                "Expiry date": format_display_date(expiry),
                "Days remaining": days_remaining,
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
    """Display and clear a one-time message saved before st.rerun()."""
    flash = st.session_state.pop("flash_message", None)
    if flash:
        level, text = flash
        if level == "success":
            st.success(text)
        else:
            st.error(text)


def build_plan_bar_chart(plan_breakdown: dict[str, int]) -> go.Figure:
    """Build a compact horizontal bar chart with no vertical gridlines and thin muted bars."""
    plans = list(PLAN_OPTIONS)
    counts = [int(plan_breakdown.get(plan, 0)) for plan in plans]
    max_count = max(counts) if counts else 0

    fig = go.Figure(
        data=[
            go.Bar(
                x=counts,
                y=plans,
                orientation="h",
                width=0.45,
                marker=dict(color=MUTED_BAR_COLOR, line=dict(width=0)),
                text=counts,
                textposition="outside",
                textfont=dict(family="IBM Plex Sans, sans-serif", color="#E8ECEA", size=12),
                hovertemplate="%{y}: %{x} member(s)<extra></extra>",
            )
        ]
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="IBM Plex Sans, sans-serif", color="#9AA5A0", size=12),
        margin=dict(t=6, b=6, l=4, r=32),
        height=185,
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            showline=False,
            showticklabels=False,
            range=[0, max(max_count + 0.8, 2.5)],
        ),
        yaxis=dict(
            autorange="reversed",
            showgrid=False,
            showline=False,
            tickfont=dict(family="IBM Plex Sans, sans-serif", color="#E8ECEA", size=13),
        ),
    )
    return fig


def render_dashboard_page() -> None:
    """Render the main Dashboard view focused on renewals."""
    with st.container(key="dashboard_header"):
        title_col, action_col = st.columns([5, 1.3], vertical_alignment="center")
        with title_col:
            st.markdown('<h1 class="page-title">Dashboard</h1>', unsafe_allow_html=True)
        with action_col:
            if st.button("Add member", type="primary", use_container_width=True):
                add_page = st.session_state.get("add_member_page")
                if add_page is not None:
                    st.switch_page(add_page)

    show_flash_message()

    if not is_api_online():
        render_offline_banner()
        return

    summary = fetch_analytics()
    members = fetch_members()
    if summary is None or members is None:
        return

    total_members = int(summary.get("total_members", 0))
    status_summary = summary.get("status_summary", {})
    plan_breakdown = summary.get("plan_breakdown", {})

    active_count = int(status_summary.get("Active", 0))
    expired_count = int(status_summary.get("Expired", 0))
    frozen_count = int(status_summary.get("Frozen", 0))

    st.markdown(
        f"""
        <div class="summary-row" id="summary-row">
            <div class="summary-item">
                <p class="summary-value">{total_members}</p>
                <p class="summary-label">Total</p>
            </div>
            <div class="summary-item">
                <p class="summary-value">{active_count}</p>
                <p class="summary-label">Active</p>
            </div>
            <div class="summary-item">
                <p class="summary-value">{expired_count}</p>
                <p class="summary-label">Expired</p>
            </div>
            <div class="summary-item">
                <p class="summary-value">{frozen_count}</p>
                <p class="summary-label">Frozen</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.container(key="needs_renewal_heading"):
        st.markdown('<h2 class="section-heading">Needs renewal</h2>', unsafe_allow_html=True)

    if not members:
        st.markdown(
            """
            <div class="empty-state">
                <strong>No members yet</strong>
                Use "Add member" to register your first gym member and start tracking renewals.
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        df = build_members_dataframe(members)
        expiring_soon_count = int(
            (
                (df["Status"] == "Active")
                & (df["Days remaining"] >= 0)
                & (df["Days remaining"] <= 7)
            ).sum()
        )
        needs_renewal = df[
            (df["Status"] == "Expired")
            | (df["Days remaining"] < 0)
            | ((df["Status"] == "Active") & (df["Days remaining"] <= 7))
        ].copy()

        if needs_renewal.empty:
            st.markdown(
                """
                <div class="empty-state">
                    <strong>Everyone is up to date</strong>
                    No members are expired or due within 7 days. Open "Manage members" to review all records.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            needs_renewal["is_expired_group"] = (
                (needs_renewal["Status"] == "Expired") | (needs_renewal["Days remaining"] < 0)
            )
            needs_renewal = needs_renewal.sort_values(
                by=["is_expired_group", "Days remaining", "Name"],
                ascending=[False, True, True],
            ).reset_index(drop=True)

            with st.container(key="renewal_table"):
                with st.container(key="renewal_header_row"):
                    header_cols = st.columns(
                        [2.0, 1.2, 1.3, 2.3, 0.9],
                        vertical_alignment="center",
                    )
                    header_labels = ("Name", "Plan", "Expiry date", "Status", "Action")
                    for col, label in zip(header_cols, header_labels):
                        col.markdown(
                            f'<div class="renewal-header">{label}</div>',
                            unsafe_allow_html=True,
                        )
                st.markdown('<hr class="renewal-header-divider">', unsafe_allow_html=True)

                last_idx = len(needs_renewal) - 1
                for idx, row in needs_renewal.iterrows():
                    member_id = int(row["ID"])
                    label_text, label_cls, note_text = format_renewal_label(
                        row["Status"], int(row["Days remaining"])
                    )
                    note_html = (
                        f'<span class="renewal-note">{html.escape(note_text)}</span>'
                        if note_text
                        else ""
                    )

                    with st.container(key=f"renewal_row_{member_id}"):
                        row_cols = st.columns(
                            [2.0, 1.2, 1.3, 2.3, 0.9],
                            vertical_alignment="center",
                        )
                        row_cols[0].markdown(
                            f'<div class="renewal-cell">{html.escape(row["Name"])}</div>',
                            unsafe_allow_html=True,
                        )
                        row_cols[1].markdown(
                            f'<div class="renewal-cell-muted">{html.escape(row["Plan"])}</div>',
                            unsafe_allow_html=True,
                        )
                        row_cols[2].markdown(
                            f'<div class="renewal-cell-muted">{html.escape(row["Expiry date"])}</div>',
                            unsafe_allow_html=True,
                        )
                        row_cols[3].markdown(
                            f'<div class="renewal-cell">'
                            f'<span class="{label_cls}">{html.escape(label_text)}</span>'
                            f"{note_html}</div>",
                            unsafe_allow_html=True,
                        )
                        if row_cols[4].button("Renew", key=f"renew_{member_id}"):
                            payload = {
                                "join_date": date.today().isoformat(),
                                "membership_status": "Active",
                            }
                            resp = api_request("PUT", f"/members/{member_id}", json_body=payload)
                            if resp is not None:
                                if resp.status_code == 200:
                                    st.session_state["flash_message"] = (
                                        "success",
                                        f"Renewed {row['Name']} on the {row['Plan']} plan starting {format_display_date(date.today())}.",
                                    )
                                    st.rerun()
                                else:
                                    st.error(format_api_error(resp))

                    if idx < last_idx:
                        st.markdown('<hr class="renewal-row-divider">', unsafe_allow_html=True)

            if expiring_soon_count == 0:
                st.markdown(
                    '<p class="renewal-footnote">No active members expiring within 7 days.</p>',
                    unsafe_allow_html=True,
                )

    st.markdown('<hr class="hairline">', unsafe_allow_html=True)
    with st.container(key="members_per_plan_heading"):
        st.markdown('<h2 class="section-heading">Members per plan</h2>', unsafe_allow_html=True)

    if total_members == 0:
        st.markdown(
            """
            <div class="empty-state">
                <strong>No plan data yet</strong>
                Add members to see how memberships are distributed across plans.
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        chart_col, _ = st.columns([1, 1])
        with chart_col:
            st.plotly_chart(
                build_plan_bar_chart(plan_breakdown),
                use_container_width=True,
                config={"displayModeBar": False},
            )


def render_add_member_page() -> None:
    """Render the single narrow column form for adding a new member."""
    st.markdown('<h1 class="page-title">Add member</h1>', unsafe_allow_html=True)
    st.markdown(
        '<p class="muted-copy" style="margin-top:4px;margin-bottom:20px;">'
        "Register a new member. Expiry date is calculated from the join date and plan duration."
        "</p>",
        unsafe_allow_html=True,
    )

    if not is_api_online():
        render_offline_banner()
        return

    form_col, _ = st.columns([3, 2])
    with form_col:
        with st.container(border=True):
            member_name = st.text_input(
                "Member name",
                max_chars=100,
                placeholder="Full name",
                key="add_name_input",
            )
            plan_type = st.selectbox("Plan", options=PLAN_OPTIONS, key="add_plan_input")
            join_date = st.date_input("Join date", value=date.today(), key="add_join_date_input")
            membership_status = st.selectbox(
                "Status",
                options=STATUS_OPTIONS,
                key="add_status_input",
            )

            expiry_date = join_date + timedelta(days=PLAN_DURATION_DAYS[plan_type])
            st.markdown(
                f'<p class="muted-copy" style="margin:8px 0 16px 0;">'
                f"Estimated expiry: <span style='color:#E8ECEA'>{format_display_date(expiry_date)}</span> "
                f"({PLAN_DURATION_DAYS[plan_type]} days)</p>",
                unsafe_allow_html=True,
            )

            if st.button("Add member", type="primary", key="submit_add_member"):
                cleaned_name = member_name.strip()
                if not cleaned_name:
                    st.error("Enter a member name before submitting.")
                elif len(cleaned_name) < 2:
                    st.error("Member name must be at least 2 characters.")
                else:
                    payload = {
                        "member_name": cleaned_name,
                        "plan_type": plan_type,
                        "join_date": join_date.isoformat(),
                        "membership_status": membership_status,
                    }
                    resp = api_request("POST", "/members", json_body=payload)
                    if resp is not None:
                        if resp.status_code == 201:
                            created = resp.json()
                            st.success(
                                f"Added {created['member_name']} on the {created['plan_type']} plan."
                            )
                        else:
                            st.error(format_api_error(resp))


def render_manage_members_page() -> None:
    """Render searchable member table with filters, edit form, and confirmed delete."""
    st.markdown('<h1 class="page-title">Manage members</h1>', unsafe_allow_html=True)
    st.markdown(
        '<p class="muted-copy" style="margin-top:4px;margin-bottom:20px;">'
        "Search, filter, update, or remove member records."
        "</p>",
        unsafe_allow_html=True,
    )

    show_flash_message()

    if not is_api_online():
        render_offline_banner()
        return

    filter_col1, filter_col2, filter_col3 = st.columns([2.2, 1, 1])
    with filter_col1:
        search_query = st.text_input("Search by name", placeholder="Type a name")
    with filter_col2:
        status_filter = st.selectbox("Status", options=("All", *STATUS_OPTIONS))
    with filter_col3:
        plan_filter = st.selectbox("Plan", options=("All", *PLAN_OPTIONS))

    members = fetch_members(
        status=status_filter,
        plan_type=plan_filter,
        search=search_query,
    )
    if members is None:
        return

    if not members:
        has_filters = bool(
            (search_query and search_query.strip())
            or status_filter != "All"
            or plan_filter != "All"
        )
        if has_filters:
            st.markdown(
                """
                <div class="empty-state">
                    <strong>No matching members</strong>
                    Clear the search box or change the status and plan filters to see all records.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                """
                <div class="empty-state">
                    <strong>No members yet</strong>
                    Go to "Add member" to create the first record.
                </div>
                """,
                unsafe_allow_html=True,
            )
        return

    df = build_members_dataframe(members)
    st.markdown(
        f'<p class="muted-copy" style="margin:8px 0;">{len(members)} member(s)</p>',
        unsafe_allow_html=True,
    )
    st.dataframe(
        df.drop(columns=["Days remaining"]),
        use_container_width=True,
        hide_index=True,
        column_config={
            "ID": st.column_config.NumberColumn("ID", width="small"),
            "Name": st.column_config.TextColumn("Name", width="medium"),
            "Plan": st.column_config.TextColumn("Plan", width="small"),
            "Join date": st.column_config.TextColumn("Join date", width="small"),
            "Status": st.column_config.TextColumn("Status", width="small"),
            "Expiry date": st.column_config.TextColumn("Expiry date", width="small"),
        },
    )

    st.markdown('<hr class="hairline">', unsafe_allow_html=True)

    member_options = {
        f"{m['member_id']} - {m['member_name']}": m for m in members
    }
    labels = list(member_options.keys())

    edit_col, delete_col = st.columns([3, 2])
    with edit_col:
        st.markdown('<h2 class="section-heading">Edit member</h2>', unsafe_allow_html=True)
        with st.container(border=True):
            edit_label = st.selectbox("Select member", options=labels, key="edit_member_select")
            selected_edit = member_options[edit_label]

            with st.form(f"edit_form_{selected_edit['member_id']}"):
                new_name = st.text_input(
                    "Member name",
                    value=selected_edit["member_name"],
                    max_chars=100,
                )
                row_a, row_b = st.columns(2)
                with row_a:
                    new_plan = st.selectbox(
                        "Plan",
                        options=PLAN_OPTIONS,
                        index=PLAN_OPTIONS.index(selected_edit["plan_type"]),
                    )
                    new_join_date = st.date_input(
                        "Join date",
                        value=date.fromisoformat(selected_edit["join_date"]),
                    )
                with row_b:
                    new_status = st.selectbox(
                        "Status",
                        options=STATUS_OPTIONS,
                        index=STATUS_OPTIONS.index(selected_edit["membership_status"]),
                    )
                save_clicked = st.form_submit_button("Save changes", type="primary")

            if save_clicked:
                cleaned_name = new_name.strip()
                if not cleaned_name:
                    st.error("Member name cannot be blank.")
                elif len(cleaned_name) < 2:
                    st.error("Member name must be at least 2 characters.")
                else:
                    payload = {
                        "member_name": cleaned_name,
                        "plan_type": new_plan,
                        "join_date": new_join_date.isoformat(),
                        "membership_status": new_status,
                    }
                    resp = api_request(
                        "PUT",
                        f"/members/{selected_edit['member_id']}",
                        json_body=payload,
                    )
                    if resp is not None:
                        if resp.status_code == 200:
                            updated = resp.json()
                            st.session_state["flash_message"] = (
                                "success",
                                f"Saved changes for {updated['member_name']}.",
                            )
                            st.rerun()
                        else:
                            st.error(format_api_error(resp))

    with delete_col:
        st.markdown('<h2 class="section-heading">Delete member</h2>', unsafe_allow_html=True)
        with st.container(border=True):
            delete_label = st.selectbox("Select member", options=labels, key="delete_member_select")
            selected_delete = member_options[delete_label]

            st.markdown(
                f'<p class="muted-copy" style="margin:4px 0 12px 0;">'
                f"Permanently removes <span style='color:#E8ECEA'>{html.escape(selected_delete['member_name'])}</span>. "
                f"This cannot be undone.</p>",
                unsafe_allow_html=True,
            )
            confirmed = st.checkbox(
                "I confirm I want to delete this member",
                key=f"confirm_delete_{selected_delete['member_id']}",
            )
            if st.button("Delete member", type="secondary", disabled=not confirmed):
                resp = api_request("DELETE", f"/members/{selected_delete['member_id']}")
                if resp is not None:
                    if resp.status_code == 200:
                        st.session_state["flash_message"] = (
                            "success",
                            f"Deleted {selected_delete['member_name']}.",
                        )
                        st.rerun()
                    else:
                        st.error(format_api_error(resp))


def main() -> None:
    """Configure page settings, navigation, and minimal chrome."""
    st.set_page_config(
        page_title="Campus Gym",
        layout="wide",
    )
    load_styles()

    dashboard_page = st.Page(
        render_dashboard_page,
        title="Dashboard",
        url_path="dashboard",
        default=True,
    )
    add_member_page = st.Page(
        render_add_member_page,
        title="Add member",
        url_path="add-member",
    )
    manage_members_page = st.Page(
        render_manage_members_page,
        title="Manage members",
        url_path="manage-members",
    )

    st.session_state["add_member_page"] = add_member_page

    current_page = st.navigation(
        {"Campus Gym": [dashboard_page, add_member_page, manage_members_page]},
        position="sidebar",
    )
    current_page.run()


if __name__ == "__main__":
    main()
