"""CRUD operations and analytics queries for gym members."""

from datetime import date

from backend.database import get_db_connection
from backend.schemas import MemberCreate, MemberUpdate

DEFAULT_STATUS_KEYS: tuple[str, ...] = ("Active", "Expired", "Frozen")
DEFAULT_PLAN_KEYS: tuple[str, ...] = ("Monthly", "Quarterly", "Half-Yearly", "Annual")


def create_member(member: MemberCreate) -> dict:
    """Insert a new member into the database and return the created record."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO members (member_name, plan_type, join_date, membership_status)
            VALUES (?, ?, ?, ?)
            """,
            (
                member.member_name,
                member.plan_type,
                member.join_date.isoformat(),
                member.membership_status,
            ),
        )
        member_id = cursor.lastrowid
        row = conn.execute(
            "SELECT member_id, member_name, plan_type, join_date, membership_status "
            "FROM members WHERE member_id = ?",
            (member_id,),
        ).fetchone()
    return dict(row)


def get_all_members(
    status: str | None = None,
    plan_type: str | None = None,
    search: str | None = None,
) -> list[dict]:
    """Retrieve members, optionally filtered by status, plan type, and name search."""
    conditions: list[str] = []
    params: list[str] = []

    if status:
        conditions.append("membership_status = ?")
        params.append(status)

    if plan_type:
        conditions.append("plan_type = ?")
        params.append(plan_type)

    if search and search.strip():
        conditions.append("LOWER(member_name) LIKE ?")
        params.append(f"%{search.strip().lower()}%")

    query = "SELECT member_id, member_name, plan_type, join_date, membership_status FROM members"
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY member_id ASC"

    with get_db_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def get_member_by_id(member_id: int) -> dict | None:
    """Retrieve a single member by ID, or return None if not found."""
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT member_id, member_name, plan_type, join_date, membership_status "
            "FROM members WHERE member_id = ?",
            (member_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def update_member(member_id: int, member: MemberUpdate) -> dict | None:
    """Partially or fully update a member by ID.

    Returns the updated member record, or None if the member does not exist.
    """
    raw_updates = member.model_dump(exclude_unset=True)
    updates = {k: v for k, v in raw_updates.items() if v is not None}

    if not updates:
        return get_member_by_id(member_id)

    column_map = {
        "member_name": "member_name = ?",
        "plan_type": "plan_type = ?",
        "join_date": "join_date = ?",
        "membership_status": "membership_status = ?",
    }

    set_clauses: list[str] = []
    params: list[object] = []

    for field_name, value in updates.items():
        if field_name not in column_map:
            continue
        set_clauses.append(column_map[field_name])
        params.append(value.isoformat() if isinstance(value, date) else value)

    if not set_clauses:
        return get_member_by_id(member_id)

    params.append(member_id)
    query = f"UPDATE members SET {', '.join(set_clauses)} WHERE member_id = ?"

    with get_db_connection() as conn:
        cursor = conn.execute(query, params)
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT member_id, member_name, plan_type, join_date, membership_status "
            "FROM members WHERE member_id = ?",
            (member_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def delete_member(member_id: int) -> bool:
    """Delete a member by ID. Returns True if a row was deleted, else False."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM members WHERE member_id = ?",
            (member_id,),
        )
    return cursor.rowcount > 0


def get_analytics_summary() -> dict:
    """Compute aggregate membership statistics across all stored members."""
    status_summary: dict[str, int] = {key: 0 for key in DEFAULT_STATUS_KEYS}
    plan_breakdown: dict[str, int] = {key: 0 for key in DEFAULT_PLAN_KEYS}

    with get_db_connection() as conn:
        total_row = conn.execute("SELECT COUNT(*) AS total FROM members").fetchone()
        total_members = int(total_row["total"])

        status_rows = conn.execute(
            "SELECT membership_status, COUNT(*) AS count "
            "FROM members GROUP BY membership_status"
        ).fetchall()
        for row in status_rows:
            status_summary[row["membership_status"]] = int(row["count"])

        plan_rows = conn.execute(
            "SELECT plan_type, COUNT(*) AS count "
            "FROM members GROUP BY plan_type "
            "ORDER BY count DESC, plan_type ASC"
        ).fetchall()
        for row in plan_rows:
            plan_breakdown[row["plan_type"]] = int(row["count"])

    most_popular_plan = plan_rows[0]["plan_type"] if total_members > 0 and plan_rows else None

    return {
        "total_members": total_members,
        "most_popular_plan": most_popular_plan,
        "status_summary": status_summary,
        "plan_breakdown": plan_breakdown,
    }
