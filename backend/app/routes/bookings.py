"""Private demo endpoints backed by transactional Supabase RPCs."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.services.pricing import TIERS
from backend.app.services.supabase import supabase_rpc

router = APIRouter(prefix="/api", tags=["Bookings"])


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tier: str = Field(min_length=1, max_length=40)
    check_in: date
    check_out: date
    guests: int = Field(ge=1, le=max(tier.maximum for tier in TIERS.values()), strict=True)

    @field_validator("tier")
    @classmethod
    def known_tier(cls, tier: str) -> str:
        if tier not in TIERS:
            raise ValueError("Unknown room tier.")
        return tier


class BookingRequest(QuoteRequest):
    request_key: UUID
    versions: list[Annotated[int, Field(ge=1, le=2**53 - 1, strict=True)]] = Field(min_length=1, max_length=30)
    total: int = Field(gt=0, le=2**31 - 1, strict=True)


class FlashRushRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tier: str = Field(min_length=1, max_length=40)
    stay_date: date
    version: int | None = Field(ge=1, le=2**53 - 1, strict=True)
    request_key: UUID


@router.get("/bookings")
def list_bookings(
    check_in: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
):
    return supabase_rpc("booking_roster", {
        "p_check_in": check_in.isoformat() if check_in else None,
        "p_limit": limit, "p_offset": offset,
    })


@router.get("/audit-logs", tags=["Pricing"])
def list_audit(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
):
    return supabase_rpc("recent_pricing_audit", {"p_limit": limit, "p_offset": offset})


@router.post("/audit-logs/{audit_id}/undo", tags=["Pricing"])
def undo_price(audit_id: UUID):
    return supabase_rpc("undo_published_rate", {"p_audit_id": str(audit_id)})


@router.post("/quotes")
def create_quote(request: QuoteRequest):
    return supabase_rpc("quote_or_book", {
        f"p_{name}": value for name, value in request.model_dump(mode="json").items()
    })


@router.post("/bookings")
def create_booking(request: BookingRequest):
    return supabase_rpc("quote_or_book", {
        f"p_{name}": value for name, value in request.model_dump(mode="json").items()
    })


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: UUID):
    return supabase_rpc("cancel_booking", {"p_booking_id": str(booking_id)})


@router.post("/bookings/{booking_id}/check-in")
def check_in_booking(booking_id: UUID):
    return supabase_rpc("check_in_booking", {"p_booking_id": str(booking_id)})


@router.post("/admin/flash-rush", tags=["Pricing"])
def flash_rush(request: FlashRushRequest):
    if request.tier not in TIERS:
        raise HTTPException(422, "Unknown room tier.")
    return supabase_rpc("simulate_flash_rush", {
        f"p_{key}": value for key, value in request.model_dump(mode="json").items()
    })
