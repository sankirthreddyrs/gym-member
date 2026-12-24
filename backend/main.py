"""FastAPI REST API for the Gym Member management backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import sqlite3

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend import crud
from backend.database import init_db
from backend.schemas import (
    AnalyticsSummary,
    MemberCreate,
    MemberResponse,
    MemberUpdate,
    MembershipStatus,
    PlanType,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize the SQLite database on application startup."""
    init_db()
    yield


app = FastAPI(
    title="Gym Member Management API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(sqlite3.Error)
async def sqlite_exception_handler(_request: Request, _exc: sqlite3.Error) -> JSONResponse:
    """Return a structured HTTP 500 response for unexpected SQLite errors."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": {
                "error": "DatabaseError",
                "message": "A database error occurred while processing the request.",
            }
        },
    )


@app.get("/health", status_code=status.HTTP_200_OK, tags=["System"])
def health_check() -> dict[str, str]:
    """Return service health status."""
    return {"status": "ok"}


@app.post(
    "/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Members"],
)
def create_member(member: MemberCreate) -> dict:
    """Create a new gym member."""
    return crud.create_member(member)


@app.get(
    "/members",
    response_model=list[MemberResponse],
    status_code=status.HTTP_200_OK,
    tags=["Members"],
)
def list_members(
    member_status: MembershipStatus | None = Query(default=None, alias="status"),
    plan_type: PlanType | None = Query(default=None),
    search: str | None = Query(default=None),
) -> list[dict]:
    """List gym members with optional status, plan type, and name search filters."""
    return crud.get_all_members(
        status=member_status,
        plan_type=plan_type,
        search=search,
    )


@app.get(
    "/members/{member_id}",
    response_model=MemberResponse,
    status_code=status.HTTP_200_OK,
    tags=["Members"],
)
def get_member(member_id: int) -> dict:
    """Retrieve a single gym member by ID."""
    member = crud.get_member_by_id(member_id)
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Member with id {member_id} not found.",
        )
    return member


@app.put(
    "/members/{member_id}",
    response_model=MemberResponse,
    status_code=status.HTTP_200_OK,
    tags=["Members"],
)
def update_member(member_id: int, member: MemberUpdate) -> dict:
    """Partially or fully update an existing gym member by ID."""
    updated = crud.update_member(member_id, member)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Member with id {member_id} not found.",
        )
    return updated


@app.delete(
    "/members/{member_id}",
    status_code=status.HTTP_200_OK,
    tags=["Members"],
)
def delete_member(member_id: int) -> dict[str, str | int]:
    """Delete an existing gym member by ID."""
    deleted = crud.delete_member(member_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Member with id {member_id} not found.",
        )
    return {"message": "Member deleted successfully", "member_id": member_id}


@app.get(
    "/analytics/summary",
    response_model=AnalyticsSummary,
    status_code=status.HTTP_200_OK,
    tags=["Analytics"],
)
def analytics_summary() -> dict:
    """Return aggregate membership analytics."""
    return crud.get_analytics_summary()
