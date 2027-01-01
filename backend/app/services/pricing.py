"""Pure pricing rules for the connected 50-room build. All prices are INR."""

from dataclasses import dataclass
import math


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

TIER_ORDER = ("Standard", "Deluxe", "Executive Family", "Temple-View Suite")
MIN_TIER_GAP_INR = {
    "Deluxe": 500,
    "Executive Family": 800,
    "Temple-View Suite": 1000,
}




def inventory(tier: Tier, booked: int) -> tuple[int, float]:
    if type(booked) is not int or not 0 <= booked <= tier.rooms:
        raise ValueError("Invalid room count")
    return tier.rooms - booked, booked * (100 - tier.cancellation_pct) / (100 * tier.rooms)


def quote(tier: Tier, guests: int, rates: list[int]) -> dict[str, int]:
    """Return an integer rupee stay total using one flat extra-guest fee per night."""
    if not rates or type(guests) is not int or not 1 <= guests <= tier.maximum:
        raise ValueError("Invalid nights or guest count.")
    if any(type(p) is not int or not tier.floor <= p <= tier.ceiling for p in rates):
        raise ValueError("Invalid nightly rate.")
    room = sum(rates)
    extra = max(0, guests - tier.included) * tier.fee * len(rates)
    return {"room": room, "extra": extra, "total": room + extra}


def automatic_rate(tier: Tier, live: int, target: int) -> int:
    """Apply automatic deadband and max single-run move limits."""
    change = target - live
    step = round(live * .15)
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
    shock_multiplier: float = 0.0
    shock_reason: str = ""
    shock_hours_remaining: float | None = None


def _require_finite(value: float, name: str) -> float:
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be a finite number.")
    return val


def recommend(tier: Tier, snapshot: PricingSnapshot) -> tuple[int, dict[str, int]]:
    """Return a bounded recommendation and signed rupee adjustments."""
    if snapshot.normal_pickup < 0:
        raise ValueError("normal_pickup cannot be negative.")
    _require_finite(snapshot.normal_pickup, "normal_pickup")
    shock_raw_input = _require_finite(snapshot.shock_multiplier, "shock_multiplier")
    if snapshot.shock_hours_remaining is not None:
        shock_hours = _require_finite(snapshot.shock_hours_remaining, "shock_hours_remaining")
        if shock_hours < 0:
            raise ValueError("shock_hours_remaining cannot be negative.")
    else:
        shock_hours = None

    _, occupancy = inventory(tier, snapshot.booked)
    gap = occupancy - snapshot.expected_occ

    denom = max(snapshot.normal_pickup, 0.50)
    speed = snapshot.net_pickup / denom
    excess = speed - 1.0
    if excess > 0:
        # Positive rushes scale smoothly by actual volume moved
        confidence = min(1.0, abs(snapshot.net_pickup) / 3.0)
        vel_effect = 0.20 * math.tanh(0.65 * excess) * confidence
    elif excess < 0:
        # Negative slumps measure confidence against expected pace so 0 bookings isn't rewarded over 1-3
        slump_scale = max(abs(snapshot.net_pickup), snapshot.normal_pickup)
        confidence = min(1.0, slump_scale / 3.0)
        vel_effect = -0.15 * math.tanh(0.60 * abs(excess)) * confidence
    else:
        vel_effect = 0.0

    # Soft-threshold near zero avoids discontinuous jumps
    vel_effect = math.copysign(max(0.0, abs(vel_effect) - 0.005), vel_effect) if vel_effect else 0.0

    early_rush = (
        snapshot.lead_days >= 20
        and snapshot.booked - snapshot.expected_booked_rooms >= 2
        and (
            snapshot.net_pickup_24h >= max(3, 2 * snapshot.normal_pickup_24h)
            or snapshot.net_pickup_7d >= max(5, 2 * snapshot.normal_pickup_7d)
        )
    )
    # Smoothly top up to +7% instead of a hard mutual-exclusion cliff
    early_bonus = max(0.0, 0.07 - vel_effect) if early_rush else 0.0

    raw_shock = max(-0.30, min(0.35, shock_raw_input))
    if raw_shock == 0.0 or shock_hours is None:
        shock_decay = 0.0
    else:
        shock_decay = max(0.0, min(1.0, shock_hours / 12.0))
    shock_effect = raw_shock * shock_decay

    unclipped_dynamic = vel_effect + shock_effect
    clipped_dynamic = max(-0.35, min(0.40, unclipped_dynamic))
    dynamic_cap = clipped_dynamic - unclipped_dynamic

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
        "velocity": vel_effect,
        "early_pickup": early_bonus,
        "shock": shock_effect,
        "dynamic_cap": dynamic_cap,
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


def enforce_price_ladder(rates_by_tier: dict[str, int]) -> dict[str, int]:
    """Prevent lower room tiers from exceeding higher tiers, summing skipped gaps and validating inputs."""
    for name, value in rates_by_tier.items():
        if name not in TIERS:
            raise ValueError(f"Unknown room tier: {name}")
        if type(value) is not int:
            raise ValueError(f"Rate for {name} must be an integer.")

    present = [name for name in TIER_ORDER if name in rates_by_tier]
    if not present:
        return {}

    def gap_between(lower_name: str, upper_name: str) -> int:
        lo_idx = TIER_ORDER.index(lower_name)
        hi_idx = TIER_ORDER.index(upper_name)
        return sum(MIN_TIER_GAP_INR.get(TIER_ORDER[i], 0) for i in range(lo_idx + 1, hi_idx + 1))

    adjusted = {name: max(TIERS[name].floor, min(TIERS[name].ceiling, rates_by_tier[name])) for name in present}

    # Forward pass (push higher tiers up)
    for i in range(1, len(present)):
        lo, hi = present[i - 1], present[i]
        req = adjusted[lo] + gap_between(lo, hi)
        adjusted[hi] = min(TIERS[hi].ceiling, max(adjusted[hi], req))

    # Backward pass (pull lower tiers down if upper hit ceiling)
    for i in range(len(present) - 2, -1, -1):
        lo, hi = present[i], present[i + 1]
        max_allowed = adjusted[hi] - gap_between(lo, hi)
        adjusted[lo] = max(TIERS[lo].floor, min(adjusted[lo], max_allowed))

    return adjusted
