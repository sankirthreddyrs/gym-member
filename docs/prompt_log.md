# Prompt Log

| Prompt # | Date | Summary | AI Errors/Issues | Fix Applied |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 2026-12-24 | Initialized project folder structure, `requirements.txt`, `.gitignore`, and prompt log template. | None | N/A |


prompt - 1 : Project Setup & Dependencies
Initialize a Python project for a "Gym Membership Manager" application on Windows.
Create the following folder structure and starter files:
- backend/__init__.py
- frontend/
- tests/__init__.py
- docs/prompt_log.md (with a markdown table: Prompt #, Date, Summary, AI Errors/Issues, Fix Applied)
- requirements.txt containing: fastapi, uvicorn, pydantic, streamlit, requests, pandas, pytest, httpx
- .gitignore (ignoring .venv/, __pycache__/, *.pyc, .pytest_cache/, gym.db, test_gym.db, .env)

Do not write application logic yet. After creating the files, give me the exact Windows PowerShell commands to create and activate a virtual environment (.venv), install requirements.txt, and initialize git.


prompt - 2 : SQLite Database Layer
Create backend/database.py using Python's built-in sqlite3 module.

Requirements:
1. Database file name must be "gym.db" (configurable via an environment variable DB_PATH so tests can use a separate test database).
2. Create a function init_db() that creates the table "members" if it does not exist with these exact columns and constraints:
   - member_id INTEGER PRIMARY KEY AUTOINCREMENT
   - member_name TEXT NOT NULL CHECK(length(trim(member_name)) > 0)
   - plan_type TEXT NOT NULL CHECK(plan_type IN ('Monthly', 'Quarterly', 'Half-Yearly', 'Annual'))
   - join_date TEXT NOT NULL (stored in YYYY-MM-DD format)
   - membership_status TEXT NOT NULL CHECK(membership_status IN ('Active', 'Expired', 'Frozen'))
3. Provide a clean context manager or dependency function get_db_connection() that enables sqlite3.Row factory so rows can be converted to dictionaries, and properly closes connections.
4. Keep the code modular with type hints and docstrings.



prompt - 3 : Pydantic Validation Schemas & Modular CRUD

Create two files: backend/schemas.py and backend/crud.py.

In backend/schemas.py:
1. Use Pydantic v2 (BaseModel, Field, field_validator) and Python Enum/Literal types.
2. Allowed plan_type values: "Monthly", "Quarterly", "Half-Yearly", "Annual".
3. Allowed membership_status values: "Active", "Expired", "Frozen".
4. Create schemas:
   - MemberCreate: member_name (stripped, min_length=2, max_length=100, reject whitespace-only), plan_type, join_date (validated as YYYY-MM-DD date), membership_status.
   - MemberUpdate: optional fields for partial or full updates (member_name, plan_type, join_date, membership_status) with the same validations.
   - MemberResponse: includes member_id plus all 4 fields.
   - AnalyticsSummary: total_members (int), most_popular_plan (str | None), status_summary (dict with keys Active, Expired, Frozen), plan_breakdown (dict of plan_type -> count).

In backend/crud.py:
1. Use parameterized SQL queries ONLY (to prevent SQL injection).
2. Implement functions:
   - create_member(member: MemberCreate) -> dict
   - get_all_members(status: str | None = None, plan_type: str | None = None, search: str | None = None) -> list[dict]
   - get_member_by_id(member_id: int) -> dict | None
   - update_member(member_id: int, member: MemberUpdate) -> dict | None
   - delete_member(member_id: int) -> bool
   - get_analytics_summary() -> dict (computes Total Members, Most Popular Plan handling empty DB or ties cleanly, and counts for Active, Expired, and Frozen always defaulting missing statuses to 0).





prompt - 4 : FastAPI REST API Backend
Create backend/main.py using FastAPI to expose all database operations through a REST API.

Requirements:
1. Initialize the SQLite database on application startup using FastAPI's lifespan event handler.
2. Add CORS middleware so the frontend can communicate cleanly.
3. Implement the following endpoints with proper HTTP status codes, response_model, and HTTPException error handling:
   - GET /health -> 200 OK {"status": "ok"}
   - POST /members -> 201 Created (creates a member, returns MemberResponse)
   - GET /members -> 200 OK (supports optional query params: status, plan_type, search; returns list[MemberResponse])
   - GET /members/{member_id} -> 200 OK or 404 Not Found
   - PUT /members/{member_id} -> 200 OK or 404 Not Found (updates member details/status)
   - DELETE /members/{member_id} -> 200 OK with confirmation message or 404 Not Found
   - GET /analytics/summary -> 200 OK (returns AnalyticsSummary)
4. Add clear OpenAPI tags ("Members", "Analytics", "System"), route summaries, and structured error handling for sqlite3.Error (returning 500 with a clean message).




prompt - 5 : Streamlit Frontend Dashboard
Create frontend/app.py using Streamlit and the requests library.

CRITICAL ARCHITECTURE RULE:
- Do NOT import sqlite3 or touch gym.db directly in frontend/app.py. ALL operations MUST call the FastAPI REST API at http://127.0.0.1:8000 (configurable via API_URL env var).
- Handle API connection errors gracefully with st.error() if the backend is offline.

UI & Functional Requirements:
1. Configure a wide, clean layout titled "Campus Gym Membership Manager" with sidebar navigation or tabs:
   - Dashboard & Analytics
   - Add Member
   - Manage Members (View, Search, Edit/Renew, Delete)
2. Dashboard & Analytics tab (Features 3, 4, 5):
   - Top KPI cards using st.metric: Total Members, Most Popular Plan, Active Members, Expired Members, Frozen Members.
   - Visual charts showing Membership Status Summary (Active / Expired / Frozen) and Plan Type distribution.
   - A "Renewal Alerts" section that calculates each member's estimated expiry date from join_date + plan_type (Monthly=30d, Quarterly=90d, Half-Yearly=180d, Annual=365d) and highlights Expired or expiring-soon (within 7 days) members so campus gym renewals are not missed.
3. Add Member tab (Feature 1):
   - Form with inputs: Member Name, Plan Type (selectbox), Join Date (date_input), Membership Status (selectbox).
   - Client-side validation + display FastAPI validation error details cleanly. Show st.success() on creation.
4. Manage Members tab (Feature 2 + Complete CRUD):
   - Filter controls (Search by name, Filter by Status, Filter by Plan Type).
   - Clean styled table showing all records with computed Renewal/Expiry Date.
   - Edit/Update section: select a member by ID/name, pre-fill their current values, allow updating name, plan, join date, or status (PUT /members/{id}).
   - Delete section: select a member and delete with a confirmation checkbox/button (DELETE /members/{id}).




prompt - 6 : Automated Unit & Integration Tests

   Create tests/test_api.py using pytest and fastapi.testclient.TestClient.

Requirements:
1. Use a pytest fixture that sets DB_PATH to a temporary isolated SQLite file (e.g., tmp_path / "test_gym.db") and initializes a fresh database before each test so gym.db is never modified.
2. Write thorough test cases covering:
   - Health check endpoint
   - Create member (201 Created) and verify response fields
   - Validation errors (422 Unprocessable Entity) for blank member_name, invalid plan_type, invalid membership_status, and invalid join_date
   - View all members and query filtering by status, plan_type, and search term
   - Get single member (200 OK) and non-existent member (404 Not Found)
   - Update member (200 OK) and update non-existent member (404 Not Found)
   - Delete member (200 OK) and verify subsequent GET returns 404
   - Analytics summary on an empty database (0 total, None popular plan, 0 for all statuses)
   - Analytics summary with multiple members verifying Total Members, Most Popular Plan, and exact Active / Expired / Frozen counts.