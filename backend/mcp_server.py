"""Local MCP tools backed by the same FastAPI endpoints as the browser."""

import json
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

API = "http://127.0.0.1:8000/api"


def request_api(path, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(API + path, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"FastAPI rejected the request (HTTP {error.code}).") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError("Start the Tirupati FastAPI server on port 8000.") from error


def quote_input(tier: str, check_in: date, check_out: date, guests: int):
    return {"tier": tier, "check_in": check_in.isoformat(), "check_out": check_out.isoformat(), "guests": guests}


def get_room_quotes(tier: str, check_in: date, check_out: date, guests: int = 2) -> dict:
    """Get the current published quote and row versions for an exclusive-checkout stay."""
    return request_api("/quotes", quote_input(tier, check_in, check_out, guests))


def explain_rate(tier: str, stay_date: date) -> dict:
    """Read the current rate and forecast driver summary from FastAPI."""
    forecast = request_api("/pricing")
    row = next((r for r in forecast["rows"]
                if r["tier"] == tier and r["date"] == stay_date.isoformat()), None)
    if row is None:
        raise ValueError("No pricing is available for that room tier and date.")
    return {key: row[key] for key in ("tier", "date", "live_rate", "recommended_rate", "available", "adjustments_inr")}


def book_room(tier: str, check_in: date, check_out: date, guests: int, versions: list[int],
              total: int, request_key: UUID, confirmed_by_guest: bool = False) -> dict:
    """Book the exact quote after explicit guest confirmation. Reuse the key for retries."""
    if not confirmed_by_guest:
        raise ValueError("Obtain the guest's confirmation of dates and the quoted total first.")
    return request_api("/bookings", {
        **quote_input(tier, check_in, check_out, guests),
        "versions": versions, "total": total, "request_key": str(request_key),
    })


def create_mcp_app():
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("Tirupati Revenue Demo", instructions="Ask the guest to confirm a quote before booking.")
    for tool in (get_room_quotes, explain_rate, book_room):
        server.tool()(tool)
    return server


if __name__ == "__main__":
    create_mcp_app().run(transport="stdio")
