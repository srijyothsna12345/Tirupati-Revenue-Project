"""Pure pricing rules for the connected 50-room build. All prices are INR."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Tier:
    base: int
    floor: int
    ceiling: int
    rooms: int
    included: int
    maximum: int
    fee: int
    cancellation_pct: int


TIERS = {
    "Standard": Tier(2800, 1950, 5600, 20, 2, 3, 600, 8),
    "Deluxe": Tier(4200, 2950, 8400, 16, 2, 3, 800, 7),
    "Executive Family": Tier(6400, 4500, 12800, 10, 4, 6, 1000, 6),
    "Temple-View Suite": Tier(9500, 6800, 19000, 4, 2, 4, 1500, 5),
}


def quote(tier: Tier, guests: int, rates: list[int]) -> dict[str, int]:
    if not rates or type(guests) is not int or not 1 <= guests <= tier.maximum:
        raise ValueError("Invalid stay or guest count")
    if any(type(p) is not int or not tier.floor <= p <= tier.ceiling for p in rates):
        raise ValueError("Nightly rate outside bounds")
    extra = max(0, guests - tier.included) * tier.fee * len(rates)
    return dict(room=sum(rates), extra=extra, total=sum(rates) + extra)


def inventory(tier: Tier, booked: int) -> tuple[int, float]:
    if type(booked) is not int or not 0 <= booked <= tier.rooms:
        raise ValueError("Invalid room count")
    return tier.rooms - booked, booked * (100 - tier.cancellation_pct) / (100 * tier.rooms)


def automatic_rate(tier: Tier, live: int, suggested: int) -> int:
    """Apply once per distinct pricing event, only to unlocked Auto-Pilot rows."""
    step = live * 15 // 100
    change = suggested - live
    candidate = live if abs(change) < 50 else live + max(-step, min(step, change))
    return max(tier.floor, min(tier.ceiling, candidate))


@dataclass(frozen=True)
class PricingSnapshot:
    booked: int
    forecast_occ: float
    expected_occ: float
    lead_days: int
    net_pickup: int = 0
    normal_pickup: float = 0
    competitor_rate: float | None = None
    lower_tier_occ: float = 0
    event_forecast_lift: float = 0
    local_event_lift: float = 0
    expected_booked_rooms: float = 0
    net_pickup_24h: int = 0
    net_pickup_7d: int = 0
    normal_pickup_24h: float = 0
    normal_pickup_7d: float = 0


def recommend(tier: Tier, snapshot: PricingSnapshot) -> tuple[int, dict[str, int]]:
    """Return a bounded recommendation and signed rupee adjustments."""
    _, occupancy = inventory(tier, snapshot.booked)
    gap = occupancy - snapshot.expected_occ
    speed = snapshot.net_pickup / max(snapshot.normal_pickup, .25)
    hourly_rush = speed >= 2 and snapshot.net_pickup >= 2
    early_rush = (
        snapshot.lead_days >= 20
        and snapshot.booked - snapshot.expected_booked_rooms >= 2
        and (
            snapshot.net_pickup_24h >= max(3, 2 * snapshot.normal_pickup_24h)
            or snapshot.net_pickup_7d >= max(5, 2 * snapshot.normal_pickup_7d)
        )
    )
    competitor = snapshot.competitor_rate
    market = 0 if competitor is None else .5 * (competitor / tier.base - 1)
    spill = 0 if snapshot.lower_tier_occ < .9 else (
        .05 + .07 * min(1, (snapshot.lower_tier_occ - .9) / .1)
    )
    late = 0 if snapshot.lead_days > 7 else (
        .5 * min(0, gap) * (8 - snapshot.lead_days) / 8
    )
    effects = {
        "occupancy": .40 * (occupancy ** 1.8 - .60 ** 1.8),
        "forecast": .30 * (snapshot.forecast_occ - snapshot.local_event_lift - .65),
        "local_event": .30 * snapshot.local_event_lift,
        "spillover": spill,
        "competitor": max(-.15, min(.15, market)),
        "velocity": .10 if hourly_rush else 0,
        "early_pickup": .07 if early_rush and not hourly_rush else 0,
        "damping": -.75 * .30 * max(0, snapshot.event_forecast_lift) if gap < -.20 else 0,
        "late_shortfall": late,
    }
    if snapshot.lead_days >= 20:
        effects["occupancy"] = max(0, effects["occupancy"])
    raw = tier.base * (1 + sum(effects.values()))
    rounded = round(raw)
    bounded = max(tier.floor, min(tier.ceiling, rounded))
    adjustments = {name: round(value * tier.base) for name, value in effects.items()}
    adjustments["rounding"] = rounded - tier.base - sum(adjustments.values())
    adjustments["bounds"] = bounded - rounded
    return bounded, adjustments
