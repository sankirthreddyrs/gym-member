"""Pydantic v2 schemas for gym member records and analytics."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

PlanType = Literal["Monthly", "Quarterly", "Half-Yearly", "Annual"]
MembershipStatus = Literal["Active", "Expired", "Frozen"]


def _validate_member_name(value: object) -> object:
    """Strip surrounding whitespace and reject blank member names."""
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError("member_name must not be empty or whitespace-only")
        return stripped
    return value


class MemberCreate(BaseModel):
    """Schema for creating a new gym member."""

    member_name: str = Field(..., min_length=2, max_length=100)
    plan_type: PlanType
    join_date: date
    membership_status: MembershipStatus

    @field_validator("member_name", mode="before")
    @classmethod
    def strip_and_validate_name(cls, value: object) -> object:
        """Trim whitespace before length checks and reject whitespace-only strings."""
        return _validate_member_name(value)


class MemberUpdate(BaseModel):
    """Schema for partially or fully updating an existing gym member."""

    member_name: str | None = Field(default=None, min_length=2, max_length=100)
    plan_type: PlanType | None = None
    join_date: date | None = None
    membership_status: MembershipStatus | None = None

    @field_validator("member_name", mode="before")
    @classmethod
    def strip_and_validate_name(cls, value: object) -> object:
        """Trim whitespace when provided and reject whitespace-only strings."""
        if value is None:
            return None
        return _validate_member_name(value)


class MemberResponse(BaseModel):
    """Schema representing a gym member returned from the API."""

    member_id: int
    member_name: str
    plan_type: PlanType
    join_date: date
    membership_status: MembershipStatus


class AnalyticsSummary(BaseModel):
    """Schema representing aggregate membership analytics."""

    total_members: int
    most_popular_plan: str | None
    status_summary: dict[str, int]
    plan_breakdown: dict[str, int]
