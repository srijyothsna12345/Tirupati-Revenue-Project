"""Co-Pilot event and competitor inputs for the local demo."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from backend.app.services.pricing import TIERS
from backend.app.services.supabase import supabase_rpc

router = APIRouter(prefix="/api", tags=["Market inputs"])
Competitor = Literal["Marasa Sarovar Premiere", "Fortune Select Grand Ridge", "Taj Tirupati"]


class EventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    start: date
    end: date
    boost: int = Field(ge=1, le=100, strict=True)


class CompetitorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tier: str = Field(min_length=1, max_length=40)
    stay_date: date
    competitor: Competitor
    rate: int = Field(ge=1, le=100000, strict=True)
    observed_at: AwareDatetime | None


@router.get("/events")
def list_events():
    return supabase_rpc("market_events", {})


@router.post("/events", status_code=201)
def add_event(request: EventRequest):
    if request.end < request.start:
        raise HTTPException(422, "The event must end on or after its start date.")
    return supabase_rpc("update_market_event", {
        f"p_{key}": value for key, value in request.model_dump(mode="json").items()
    })


@router.delete("/events/{event_id}")
def remove_event(event_id: UUID):
    return supabase_rpc("update_market_event", {"p_id": str(event_id)})


@router.get("/competitors")
def get_competitors(tier: str, stay_date: date):
    if tier not in TIERS:
        raise HTTPException(422, "Unknown room tier.")
    return supabase_rpc("market_competitor_rates", {"p_tier": tier, "p_stay_date": stay_date.isoformat()})


@router.put("/competitors")
def save_competitor(request: CompetitorRequest):
    if request.tier not in TIERS:
        raise HTTPException(422, "Unknown room tier.")
    return supabase_rpc("update_market_competitor", {
        f"p_{key}": value for key, value in request.model_dump(mode="json").items()
    })
