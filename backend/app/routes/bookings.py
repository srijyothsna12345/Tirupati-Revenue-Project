"""Private demo endpoints backed by transactional Supabase RPCs."""

import json
import os
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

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


def _booking_rpc(function: str, payload: dict):
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url.startswith("https://") or not key:
        raise HTTPException(503, "Configure the Supabase URL and server key.")
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    request = Request(f"{url}/rest/v1/rpc/{function}",
                      data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code in (404, 409, 422):
            try:
                problem = json.load(error)
            except ValueError:
                problem = {}
            if problem.get("code") == f"PT{error.code}":
                raise HTTPException(error.code, problem["message"]) from error
        raise HTTPException(502, "Supabase could not process the booking operation.") from error
    except (URLError, TimeoutError, ValueError) as error:
        raise HTTPException(502, "Supabase booking connection failed.") from error


@router.post("/quotes")
def create_quote(request: QuoteRequest):
    return _booking_rpc("quote_or_book", {
        f"p_{name}": value for name, value in request.model_dump(mode="json").items()
    })


@router.post("/bookings")
def create_booking(request: BookingRequest):
    return _booking_rpc("quote_or_book", {
        f"p_{name}": value for name, value in request.model_dump(mode="json").items()
    })


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: UUID):
    return _booking_rpc("cancel_booking", {"p_booking_id": str(booking_id)})
