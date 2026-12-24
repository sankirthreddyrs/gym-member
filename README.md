# Campus Gym Membership Manager

A full-stack web application for managing campus gym memberships, tracking plan validity, monitoring renewals, and viewing real-time membership analytics.

## 1. Project Overview & Business Scenario

Campus gym staff need a reliable, easy-to-use tool to register members, track subscription plans (`Monthly`, `Quarterly`, `Half-Yearly`, `Annual`), verify membership status (`Active`, `Expired`, `Frozen`), and avoid missed renewals.

**Campus Gym Membership Manager** provides a clean three-view web dashboard backed by a REST API and a local SQLite database (`gym.db`).

## 2. Key Features

- **Add Record**: Register new gym members with name, plan type, join date, and membership status.
- **View Records**: Browse all members with live search by name and filters for status and plan type.
- **Total Members**: Live KPI metric displaying the total number of registered members.
- **Most Popular Plan**: Automatically identifies the most frequently chosen membership plan (returns `None` / `N/A` when empty).
- **Membership Status Summary**: Real-time breakdown across `Active`, `Expired`, and `Frozen` memberships with visual charts.
- **Full CRUD (Update & Delete)**: Partially or fully edit/renew member records and delete records with confirmation safeguards.
- **Input Validation**: Client-side and Pydantic v2 validation (whitespace stripping, length limits, allowed enums, ISO date format) backed by SQLite `CHECK` constraints.
- **Renewal Alerts**: Calculates estimated expiry dates from `join_date` + `plan_type` (`Monthly=30d`, `Quarterly=90d`, `Half-Yearly=180d`, `Annual=365d`) and flags expired/past-due members and active members expiring within 7 days.

## 3. Technology Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.12+ |
| Backend API | FastAPI + Uvicorn |
| Frontend UI | Streamlit + Pandas + Requests |
| Database | SQLite (`sqlite3`, built-in) |
| Validation | Pydantic v2 |
| Environment | `uv` / Python Virtual Environment (`.venv`) |
| Testing | Pytest + FastAPI `TestClient` |
| Version Control | Git |

## 4. System Architecture

The application enforces strict separation between the UI and the database layer. **Streamlit never imports `sqlite3` or touches `gym.db` directly.** All data operations flow over HTTP through the FastAPI REST API:

```text
+-----------------------+      HTTP / JSON       +-----------------------+      sqlite3      +-------------+
|  Streamlit Frontend   |  <------------------>  |   FastAPI REST API    |  <------------->  |   SQLite    |
|  frontend/app.py      |   http://127.0.0.1:    |   backend/main.py     |   parameterized   |   gym.db    |
|  (localhost:8501)     |         8000           |   crud.py / schemas   |      queries      |  (members)  |
+-----------------------+                        +-----------------------+                   +-------------+
```

Both `DB_PATH` (backend, default `gym.db` in project root) and `API_URL` (frontend, default `http://127.0.0.1:8000`) are configurable via environment variables.

## 5. Database Schema

Table: `members`

| Column | Type | Constraints |
| --- | --- | --- |
| `member_id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| `member_name` | `TEXT` | `NOT NULL CHECK(length(trim(member_name)) > 0)` |
| `plan_type` | `TEXT` | `NOT NULL CHECK(plan_type IN ('Monthly', 'Quarterly', 'Half-Yearly', 'Annual'))` |
| `join_date` | `TEXT` | `NOT NULL` (stored in `YYYY-MM-DD` format) |
| `membership_status` | `TEXT` | `NOT NULL CHECK(membership_status IN ('Active', 'Expired', 'Frozen'))` |

## 6. REST API Endpoints

| Method | Endpoint | Description | Status Codes |
| --- | --- | --- | --- |
| `GET` | `/health` | Service health check (`{"status": "ok"}`) | `200` |
| `POST` | `/members` | Create a new member (`MemberCreate` → `MemberResponse`) | `201`, `422`, `500` |
| `GET` | `/members` | List members (optional `status`, `plan_type`, `search` query params) | `200`, `422`, `500` |
| `GET` | `/members/{member_id}` | Retrieve a single member by ID | `200`, `404`, `500` |
| `PUT` | `/members/{member_id}` | Partially or fully update a member by ID | `200`, `404`, `422`, `500` |
| `DELETE` | `/members/{member_id}` | Delete a member by ID | `200`, `404`, `500` |
| `GET` | `/analytics/summary` | Retrieve total members, most popular plan, status summary, and plan breakdown | `200`, `500` |

Interactive API docs are available at `http://127.0.0.1:8000/docs` when the backend is running.

## 7. Setup & Run Instructions (Windows)

### Prerequisites
- Python 3.12+
- `uv` (recommended) or standard `venv`

### 1. Create Virtual Environment & Install Dependencies
```powershell
uv venv .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
```

### 2. Quick Start (Double-Click Launcher)
Double-click `run_app.bat` in the project root. It launches two separate Command Prompt windows:
- **FastAPI Backend**: `http://127.0.0.1:8000`
- **Streamlit Frontend**: `http://localhost:8501`

### 3. Manual Start (Two Terminals)
Terminal 1 — FastAPI backend:
```powershell
.venv\Scripts\uvicorn.exe backend.main:app --reload
```

Terminal 2 — Streamlit frontend:
```powershell
.venv\Scripts\streamlit.exe run frontend/app.py
```

### 4. Run Automated Tests
Tests use an isolated temporary SQLite database via `DB_PATH`, so `gym.db` is never modified:
```powershell
.venv\Scripts\pytest.exe -v
```
