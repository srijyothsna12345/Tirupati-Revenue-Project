"""Private demo endpoints backed by transactional Supabase RPCs."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.app.services.supabase import supabase_rpc

router = APIRouter(prefix="/api", tags=["Bookings"])


class QuoteRequest(BaseModel):
    tier: str
    check_in: date
    check_out: date
    guests: int = Field(ge=1, strict=True)


class BookingRequest(QuoteRequest):
    request_key: UUID
    versions: list[int] = Field(min_length=1, max_length=30)
    total: int = Field(gt=0)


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
