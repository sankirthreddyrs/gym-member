"""Pytest suite for the Gym Member Management FastAPI REST API."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.database import init_db
from backend.main import app


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Provide a TestClient backed by an isolated temporary SQLite database."""
    test_db_path = tmp_path / "test_gym.db"
    monkeypatch.setenv("DB_PATH", str(test_db_path))
    init_db()
    with TestClient(app) as test_client:
        yield test_client


def _sample_member(**overrides: str) -> dict[str, str]:
    payload = {
        "member_name": "Alice Smith",
        "plan_type": "Monthly",
        "join_date": "2026-12-01",
        "membership_status": "Active",
    }
    payload.update(overrides)
    return payload


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_member_persists_accurately(client: TestClient) -> None:
    payload = _sample_member(member_name="  Alice Smith  ", plan_type="Annual")
    response = client.post("/members", json=payload)

    assert response.status_code == 201
    created = response.json()
    assert isinstance(created["member_id"], int)
    assert created["member_name"] == "Alice Smith"
    assert created["plan_type"] == "Annual"
    assert created["join_date"] == "2026-12-01"
    assert created["membership_status"] == "Active"

    fetched = client.get(f"/members/{created['member_id']}")
    assert fetched.status_code == 200
    assert fetched.json() == created


@pytest.mark.parametrize(
    "overrides",
    [
        {"member_name": "   "},
        {"member_name": "A"},
        {"plan_type": "Weekly"},
        {"membership_status": "Pending"},
        {"join_date": "24-12-2026"},
    ],
    ids=[
        "whitespace_only_name",
        "one_char_name",
        "invalid_plan_type",
        "invalid_membership_status",
        "invalid_join_date_format",
    ],
)
def test_create_member_validation_errors(
    client: TestClient,
    overrides: dict[str, str],
) -> None:
    response = client.post("/members", json=_sample_member(**overrides))
    assert response.status_code == 422


def test_list_members_and_filters(client: TestClient) -> None:
    members = [
        _sample_member(member_name="Alice Smith", plan_type="Annual", membership_status="Active"),
        _sample_member(member_name="Bob Jones", plan_type="Annual", membership_status="Frozen"),
        _sample_member(member_name="Charlie Brown", plan_type="Monthly", membership_status="Expired"),
    ]
    for member in members:
        assert client.post("/members", json=member).status_code == 201

    all_resp = client.get("/members")
    assert all_resp.status_code == 200
    assert len(all_resp.json()) == 3

    status_resp = client.get("/members", params={"status": "Active"})
    assert status_resp.status_code == 200
    assert [m["member_name"] for m in status_resp.json()] == ["Alice Smith"]

    plan_resp = client.get("/members", params={"plan_type": "Annual"})
    assert plan_resp.status_code == 200
    assert [m["member_name"] for m in plan_resp.json()] == ["Alice Smith", "Bob Jones"]

    search_resp = client.get("/members", params={"search": "char"})
    assert search_resp.status_code == 200
    assert [m["member_name"] for m in search_resp.json()] == ["Charlie Brown"]

    combined_resp = client.get(
        "/members",
        params={"status": "Frozen", "plan_type": "Annual", "search": "bob"},
    )
    assert combined_resp.status_code == 200
    assert [m["member_name"] for m in combined_resp.json()] == ["Bob Jones"]


def test_get_member_by_id_and_not_found(client: TestClient) -> None:
    created = client.post("/members", json=_sample_member()).json()

    found = client.get(f"/members/{created['member_id']}")
    assert found.status_code == 200
    assert found.json() == created

    missing = client.get("/members/99999")
    assert missing.status_code == 404


def test_update_member_partial_full_and_not_found(client: TestClient) -> None:
    created = client.post("/members", json=_sample_member()).json()
    member_id = created["member_id"]

    partial_resp = client.put(
        f"/members/{member_id}",
        json={"membership_status": "Frozen"},
    )
    assert partial_resp.status_code == 200
    partial_data = partial_resp.json()
    assert partial_data["membership_status"] == "Frozen"
    assert partial_data["member_name"] == "Alice Smith"
    assert partial_data["plan_type"] == "Monthly"

    full_payload = {
        "member_name": "Alice Johnson",
        "plan_type": "Quarterly",
        "join_date": "2026-11-15",
        "membership_status": "Active",
    }
    full_resp = client.put(f"/members/{member_id}", json=full_payload)
    assert full_resp.status_code == 200
    assert full_resp.json() == {"member_id": member_id, **full_payload}

    missing_resp = client.put("/members/99999", json={"membership_status": "Expired"})
    assert missing_resp.status_code == 404


def test_delete_member_and_not_found(client: TestClient) -> None:
    created = client.post("/members", json=_sample_member()).json()
    member_id = created["member_id"]

    delete_resp = client.delete(f"/members/{member_id}")
    assert delete_resp.status_code == 200
    assert delete_resp.json() == {
        "message": "Member deleted successfully",
        "member_id": member_id,
    }

    assert client.get(f"/members/{member_id}").status_code == 404
    assert client.delete(f"/members/{member_id}").status_code == 404
    assert client.delete("/members/99999").status_code == 404


def test_analytics_summary_empty_database(client: TestClient) -> None:
    response = client.get("/analytics/summary")
    assert response.status_code == 200
    assert response.json() == {
        "total_members": 0,
        "most_popular_plan": None,
        "status_summary": {"Active": 0, "Expired": 0, "Frozen": 0},
        "plan_breakdown": {"Monthly": 0, "Quarterly": 0, "Half-Yearly": 0, "Annual": 0},
    }


def test_analytics_summary_with_multiple_members(client: TestClient) -> None:
    members = [
        _sample_member(member_name="Alice", plan_type="Annual", membership_status="Active"),
        _sample_member(member_name="Bob", plan_type="Annual", membership_status="Active"),
        _sample_member(member_name="Carol", plan_type="Annual", membership_status="Frozen"),
        _sample_member(member_name="Dave", plan_type="Monthly", membership_status="Expired"),
        _sample_member(member_name="Eve", plan_type="Quarterly", membership_status="Active"),
    ]
    for member in members:
        assert client.post("/members", json=member).status_code == 201

    response = client.get("/analytics/summary")
    assert response.status_code == 200
    assert response.json() == {
        "total_members": 5,
        "most_popular_plan": "Annual",
        "status_summary": {"Active": 3, "Expired": 1, "Frozen": 1},
        "plan_breakdown": {"Monthly": 1, "Quarterly": 1, "Half-Yearly": 0, "Annual": 3},
    }
