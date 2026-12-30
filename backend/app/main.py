"""Local HTTP interface for the trained Tirupati forecast."""
import csv
import io
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response

from backend.app.routes.bookings import router as bookings_router
from backend.app.services.pricing import TIERS
from backend.scripts.dry_run import forecast

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "fixtures" / "model"
IST = ZoneInfo("Asia/Kolkata")
app = FastAPI(title="Tirupati Revenue API", version="0.1.0")
app.include_router(bookings_router)


@lru_cache(maxsize=1)
def forecast_for_day(day):
    return forecast(day, MODEL)


def current_forecast():
    if not all((MODEL / name).is_file() for name in ("metrics.json", "model.json")):
        raise HTTPException(503, "Train the forecast model before starting the API.")
    return forecast_for_day(datetime.now(IST).date())


@app.get("/api/health")
def health():
    result = current_forecast()
    return {"status": "ready", "as_of": result["as_of"], "timezone": result["timezone"],
            "mode": "simulation"}


@app.get("/api/pricing")
def pricing():
    return current_forecast()


@app.get("/api/overview")
def overview(tier: str = "all"):
    if tier != "all" and tier not in TIERS:
        raise HTTPException(422, "Unknown room tier.")
    source = current_forecast()
    rows = [r for r in source["rows"] if tier == "all" or r["tier"] == tier]
    capacity = sum(r["available"] for r in rows)
    static_rooms = sum(r["forecast_rooms"] for r in rows)
    static_revenue = sum(r["base_rate"] * r["forecast_rooms"] for r in rows)

    def dynamic_rooms(row):
        rate_ratio = row["recommended_rate"] / row["base_rate"]
        return min(row["available"], row["forecast_rooms"] * rate_ratio ** -1.2)

    occupied = sum(dynamic_rooms(r) for r in rows)
    revenue = sum(r["recommended_rate"] * dynamic_rooms(r) for r in rows)
    return {"as_of": source["as_of"], "timezone": source["timezone"],
            "tier": tier, "simulation": True, "elasticity": 1.2,
            "static_revenue": static_revenue, "dynamic_revenue": revenue,
            "uplift": revenue - static_revenue,
            "uplift_pct": 100 * (revenue - static_revenue) / static_revenue if static_revenue else None,
            "revpar": revenue / capacity, "adr": revenue / occupied if occupied else None,
            "occupancy": occupied / capacity, "static_occupancy": static_rooms / capacity,
            "rows": rows}


@app.get("/api/export.csv")
def export():
    rows = current_forecast()["rows"]
    fields = ("date", "tier", "available", "forecast_rooms", "base_rate", "recommended_rate")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return Response(buffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="forecast.csv"'})


@app.get("/api/sample-csv")
def sample():
    return FileResponse(ROOT / "fixtures" / "history.csv", media_type="text/csv",
                        filename="tirupati-history.csv")
