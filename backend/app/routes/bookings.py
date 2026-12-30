"""Private demo endpoints backed by transactional Supabase RPCs."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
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
