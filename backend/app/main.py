"""Local HTTP interface for the trained Tirupati forecast."""
import asyncio
import csv
import io
import logging
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from backend.app.routes.bookings import router as bookings_router
from backend.app.routes.market import router as market_router
from backend.app.routes.models import active_model, router as model_router
from backend.app.services.pricing import TIERS, automatic_rate
from backend.app.services.supabase import supabase_configured, supabase_rpc
from backend.ml.history import MAX_BYTES
from backend.scripts.dry_run import forecast

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "fixtures" / "model"
IST = ZoneInfo("Asia/Kolkata")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app):
    stopped = asyncio.Event()

    async def poll():
        while not stopped.is_set():
            try:
                await run_in_threadpool(publish_auto_prices)
            except Exception:
                logger.exception("Auto-Pilot pricing cycle failed")
            try:
                await asyncio.wait_for(stopped.wait(), timeout=5)
            except asyncio.TimeoutError:
                pass

    worker = asyncio.create_task(poll()) if supabase_configured() else None
    try:
        yield
    finally:
        stopped.set()
        if worker is not None:
            await worker


app = FastAPI(title="Tirupati Revenue API", version="0.1.0", lifespan=lifespan)
app.include_router(bookings_router)
app.include_router(market_router)
app.include_router(model_router)


@app.middleware("http")
async def protect_demo_api(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.method in {"POST", "PATCH", "PUT", "DELETE"}:
        origin = request.headers.get("origin")
        authority = f"{request.url.scheme}://{request.headers.get('host')}"
        if (origin is not None and origin != authority
                or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}):
            return JSONResponse({"detail": "Cross-origin write rejected."}, status_code=403)
        has_body = request.headers.get("content-length", "0") != "0" or "transfer-encoding" in request.headers
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if request.method == "POST" and request.url.path == "/api/upload-csv":
            size = request.headers.get("content-length", "")
            if media_type != "multipart/form-data":
                return JSONResponse({"detail": "Upload a multipart CSV file."}, status_code=415)
            if not size.isascii() or not size.isdecimal() or "transfer-encoding" in request.headers:
                return JSONResponse({"detail": "The upload requires a content length."}, status_code=411)
            if len(size) > 10 or int(size) > MAX_BYTES + 64 * 1024:
                return JSONResponse({"detail": "Upload a CSV of at most 2 MiB."}, status_code=413)
        elif has_body and media_type != "application/json":
            return JSONResponse({"detail": "Use application/json."}, status_code=415)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


class PricingRowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tier: str = Field(min_length=1, max_length=40)
    stay_date: date
    version: int | None = Field(ge=1, le=2**53 - 1, strict=True)


class ApplyPricingRequest(PricingRowRequest):
    recommended_rate: int = Field(gt=0, le=2**31 - 1, strict=True)


class LockPricingRequest(PricingRowRequest):
    locked: bool = Field(strict=True)


class SyncPricingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[ApplyPricingRequest] = Field(min_length=1, max_length=120)


class PricingModeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["co_pilot", "auto_pilot"]
    epoch: UUID


class ResetDemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generation: UUID
    epoch: UUID


@lru_cache(maxsize=1)
def forecast_for_day(day, directory):
    return forecast(day, directory)


def current_forecast():
    directory = active_model(MODEL)
    if not all((directory / name).is_file() for name in ("metrics.json", "model.json")):
        raise HTTPException(503, "Train the forecast model before starting the API.")
    day = datetime.now(IST).date()
    if not supabase_configured():
        return forecast_for_day(day, directory)
    snapshot = supabase_rpc("pricing_snapshot", {"p_business_date": day.isoformat()})
    expected = {((day + timedelta(days=offset)).isoformat(), tier)
                for offset in range(30) for tier in TIERS}
    if (not isinstance(snapshot, list) or len(snapshot) != len(expected)
            or {(row["date"], row["tier"]) for row in snapshot} != expected):
        raise HTTPException(502, "Supabase returned an incomplete pricing snapshot.")
    return forecast(day, directory, snapshot)


def publish_auto_prices():
    state = supabase_rpc("poll_auto_pricing", {})
    if state["mode"] != "auto_pilot" or not state["rows"]:
        return
    snapshot = {(row["tier"], row["date"]): row for row in current_forecast()["rows"]}
    candidates = []
    for job in state["rows"]:
        row = snapshot.get((job["tier"], job["date"]))
        if row is not None and row["version"] == job["version"]:
            candidates.append({
                "tier": job["tier"], "stay_date": job["date"], "version": job["version"],
                "event_id": job["event_id"], "recommended_rate": row["recommended_rate"],
                "drivers": row["adjustments_inr"],
            })
    if candidates:
        supabase_rpc("publish_price_batch", {"p_rows": candidates, "p_epoch": state["epoch"]})


@app.get("/api/admin/pricing-mode", tags=["Pricing"])
def pricing_mode():
    if not supabase_configured():
        return {"mode": "co_pilot", "epoch": None}
    state = supabase_rpc("auto_pricing_state", {})
    return {"mode": state["mode"], "epoch": state["epoch"]}


@app.patch("/api/admin/pricing-mode", tags=["Pricing"])
def change_pricing_mode(request: PricingModeRequest):
    return supabase_rpc("set_pricing_mode", {"p_mode": request.mode, "p_epoch": str(request.epoch)})


@app.post("/api/admin/reset-demo", tags=["Demo"])
def reset_demo(request: ResetDemoRequest):
    return supabase_rpc("reset_demo", {
        "p_generation": str(request.generation), "p_epoch": str(request.epoch),
    })


@app.get("/api/health")
def health():
    result = current_forecast()
    return {"status": "ready", "as_of": result["as_of"], "timezone": result["timezone"],
            "mode": "simulation", "inventory_source": result["inventory_source"],
            "model_version": result["model_version"]}


@app.get("/api/pricing")
def pricing():
    source = current_forecast()
    rows = []
    for row in source["rows"]:
        tier = TIERS[row["tier"]]
        target = automatic_rate(tier, row["live_rate"], row["recommended_rate"])
        rows.append({**row, "sync_pending": not row.get("locked", False) and target != row["live_rate"]})
    return {**source, "rows": rows, "room_tiers": {name: asdict(tier) for name, tier in TIERS.items()}}


@app.get("/api/availability", tags=["Bookings"])
def availability():
    source = current_forecast()
    return {
        "as_of": source["as_of"],
        "inventory_source": source["inventory_source"],
        "room_tiers": {
            name: {"included": tier.included, "maximum": tier.maximum, "fee": tier.fee}
            for name, tier in TIERS.items()
        },
        "rows": [
            {key: row[key] for key in ("tier", "date", "available", "live_rate")}
            for row in source["rows"]
        ],
    }


@app.get("/api/calendar-prices", tags=["Bookings"])
def calendar_prices(
    tier: str = "Standard",
    start: date | None = None,
    days: Annotated[int, Query(ge=1, le=30)] = 30,
):
    if tier not in TIERS:
        raise HTTPException(422, "Unknown room tier.")
    source = current_forecast()
    today = date.fromisoformat(source["as_of"])
    first = start or today
    if not today <= first < today + timedelta(days=30):
        raise HTTPException(422, "Choose a date in the 30-day IST booking window.")
    end = min(first + timedelta(days=days), today + timedelta(days=30))
    prices = []
    for row in source["rows"]:
        if row["tier"] != tier or not first.isoformat() <= row["date"] < end.isoformat():
            continue
        available = row["available"]
        rate = row["live_rate"]
        band = ("sold_out" if not available else "low" if rate < row["base_rate"]
                else "peak" if rate > row["base_rate"] else "mid")
        prices.append({"date": row["date"], "tier": tier, "live_rate": rate,
                       "base_rate": row["base_rate"], "available": available, "band": band,
                       "tags": (["local_event"] if row.get("event_boost_pct", 0) else [])
                       + (["low_stock"] if 0 < available <= 4 else [])})
    prices.sort(key=lambda row: row["date"])
    best_value = None
    for index in range(len(prices) - 2):
        window = prices[index:index + 3]
        check_in = date.fromisoformat(window[0]["date"])
        if any(not row["available"] or row["date"] != (check_in + timedelta(days=offset)).isoformat()
               for offset, row in enumerate(window)):
            continue
        total = sum(row["live_rate"] for row in window)
        if best_value is None or total < best_value["room_total"]:
            best_value = {"check_in": check_in, "check_out": check_in + timedelta(days=3), "room_total": total}
    return {"tier": tier, "days": prices, "best_value_window": best_value,
            "inventory_source": source["inventory_source"]}


@app.post("/api/pricing/apply", tags=["Pricing"])
def apply_price(request: ApplyPricingRequest):
    if request.tier not in TIERS:
        raise HTTPException(422, "Unknown room tier.")
    source = current_forecast()
    if source["inventory_source"] != "supabase":
        raise HTTPException(503, "Configure Supabase to publish rates.")
    stay_date = request.stay_date.isoformat()
    row = next((item for item in source["rows"]
                if item["tier"] == request.tier and item["date"] == stay_date), None)
    if row is None:
        raise HTTPException(422, "Select a date within the current IST pricing window.")
    if row["locked"]:
        raise HTTPException(409, "The selected date is locked.")
    if (request.version, request.recommended_rate) != (row["version"], row["recommended_rate"]):
        raise HTTPException(409, "The recommendation changed. Refresh pricing and try again.")
    return supabase_rpc("update_published_price", {
        "p_tier": request.tier, "p_stay_date": stay_date, "p_version": request.version,
        "p_rate": row["recommended_rate"], "p_drivers": row["adjustments_inr"],
    })


@app.patch("/api/pricing/lock", tags=["Pricing"])
def lock_price(request: LockPricingRequest):
    return supabase_rpc("update_published_price", {
        "p_tier": request.tier, "p_stay_date": request.stay_date.isoformat(),
        "p_version": request.version, "p_locked": request.locked,
    })


@app.post("/api/pricing/sync-all", tags=["Pricing"])
def sync_prices(request: SyncPricingRequest):
    keys = [(row.tier, row.stay_date.isoformat()) for row in request.rows]
    if len(set(keys)) != len(keys) or any(tier not in TIERS for tier, _ in keys):
        raise HTTPException(422, "Select distinct dates and known room tiers.")
    source = current_forecast()
    if source["inventory_source"] != "supabase":
        raise HTTPException(503, "Configure Supabase to publish rates.")

    snapshot = {(row["tier"], row["date"]): row for row in source["rows"]}
    confirmed = []
    skipped = []
    for requested, key in zip(request.rows, keys):
        row = snapshot.get(key)
        if row is None:
            reason = "outside_window"
        elif row["locked"]:
            reason = "locked"
        elif (row["version"], row["recommended_rate"]) != (requested.version, requested.recommended_rate):
            reason = "stale"
        else:
            confirmed.append({**requested.model_dump(mode="json"), "drivers": row["adjustments_inr"]})
            continue
        skipped.append({"tier": key[0], "date": key[1], "status": reason,
                        "live_rate": None, "capped": False, "audit_id": None})

    result = supabase_rpc("sync_published_prices", {"p_rows": confirmed}) if confirmed else {
        "correlation_id": None, "rows": [],
    }
    outcomes = sorted([*result["rows"], *skipped], key=lambda row: (row["date"], row["tier"]))
    published = sum(row["status"] == "published" for row in outcomes)
    return {"correlation_id": result["correlation_id"], "published": published,
            "skipped": len(outcomes) - published,
            "capped": sum(row["capped"] for row in outcomes), "rows": outcomes}


CompetitorDelta = Annotated[int, Query(ge=-20, le=20)]
EventBoost = Annotated[int, Query(ge=0, le=40)]


def projection_rows(tier: str, competitor_delta: int, event_boost: int):
    if tier != "all" and tier not in TIERS:
        raise HTTPException(422, "Unknown room tier.")
    source = current_forecast()
    rows = [r for r in source["rows"] if tier == "all" or r["tier"] == tier]
    projections = []
    for row in rows:
        demand = max(0, row["forecast_rooms"] - row["booked_rooms"])
        tier_config = TIERS[row["tier"]]
        scenario_rate = min(tier_config.ceiling, max(tier_config.floor,
                            round(row["recommended_rate"] * (1 + competitor_delta / 200))))
        projection = {"competitor_delta_pct": competitor_delta, "event_boost_pct": event_boost,
                      "scenario_rate": scenario_rate}
        for label, rate, remaining_demand in (
            ("static", row["base_rate"], demand),
            ("dynamic", row["recommended_rate"], demand),
            ("scenario", scenario_rate, demand * (1 + event_boost / 100)),
        ):
            pickup = min(row["available"], remaining_demand * (rate / row["base_rate"]) ** -1.2)
            projection[f"{label}_room_nights"] = row["booked_rooms"] + pickup
            projection[f"{label}_revenue"] = row["contracted_room_revenue"] + rate * pickup
        projection["scenario_uplift"] = projection["scenario_revenue"] - projection["static_revenue"]
        projections.append(projection)
    return source, rows, projections


@app.get("/api/overview")
def overview(
    tier: str = "all",
    competitor_delta: CompetitorDelta = 0,
    event_boost: EventBoost = 0,
):
    source, rows, projections = projection_rows(tier, competitor_delta, event_boost)
    capacity = sum(row["capacity"] for row in rows)
    static_rooms = sum(row["static_room_nights"] for row in projections)
    static_revenue = sum(row["static_revenue"] for row in projections)
    occupied = sum(row["dynamic_room_nights"] for row in projections)
    revenue = sum(row["dynamic_revenue"] for row in projections)
    scenario_revenue = sum(row["scenario_revenue"] for row in projections)
    return {"as_of": source["as_of"], "timezone": source["timezone"],
            "tier": tier, "simulation": True, "elasticity": 1.2,
            "inventory_source": source["inventory_source"],
            "static_revenue": static_revenue, "dynamic_revenue": revenue,
            "uplift": revenue - static_revenue,
            "uplift_pct": 100 * (revenue - static_revenue) / static_revenue if static_revenue else None,
            "revpar": revenue / capacity if capacity else None, "adr": revenue / occupied if occupied else None,
            "occupancy": occupied / capacity if capacity else None,
            "static_occupancy": static_rooms / capacity if capacity else None,
            "scenario": {"uplift": scenario_revenue - static_revenue,
                         "uplift_pct": 100 * (scenario_revenue - static_revenue) / static_revenue if static_revenue else None,
                         "revpar": scenario_revenue / capacity if capacity else None},
            "rows": rows}


@app.get("/api/export.csv")
def export(
    tier: str = "all",
    competitor_delta: CompetitorDelta = 0,
    event_boost: EventBoost = 0,
):
    _, rows, projections = projection_rows(tier, competitor_delta, event_boost)
    fields = ("date", "tier", "available", "forecast_rooms", "base_rate", "recommended_rate",
              "capacity", "booked_rooms", "live_rate", "contracted_room_revenue",
              "competitor_delta_pct", "event_boost_pct", "scenario_rate", "static_room_nights",
              "dynamic_room_nights", "scenario_room_nights", "static_revenue", "dynamic_revenue",
              "scenario_revenue", "scenario_uplift")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows({**row, **projection} for row, projection in zip(rows, projections))
    return Response(buffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="forecast.csv"'})


@app.get("/api/sample-csv")
def sample():
    return FileResponse(ROOT / "fixtures" / "history.csv", media_type="text/csv",
                        filename="tirupati-history.csv")
