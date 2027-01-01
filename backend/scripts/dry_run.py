"""Emit a 30-day IST forecast with demand and price explanations."""
import argparse
import json
from collections import defaultdict
from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import shap
from xgboost import Booster

from backend.app.services.pricing import PricingSnapshot, TIERS, enforce_price_ladder, inventory, recommend
from backend.ml.snapshots import LEADS, signals, snapshots

PACE_LEADS = (*LEADS, 30, 36)


@lru_cache(maxsize=1)
def model_explainer(directory):
    metadata = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
    model = Booster()
    model.load_model(directory / "model.json")
    return metadata, shap.TreeExplainer(model)


@lru_cache(maxsize=1)
def expected_booked(training_date, seed, validation_start):
    observations = defaultdict(list)
    for row in snapshots(training_date, seed, PACE_LEADS):
        if row["date"] < validation_start:
            observations[row["tier"], row["weekday"], row["lead"]].append(row["booked"])
    return {
        (tier_index, weekday): [
            float(np.mean(observations[tier_index, weekday, lead])) for lead in PACE_LEADS
        ]
        for tier_index in range(len(TIERS))
        for weekday in range(7)
    }


def forecast(as_of, directory, live_snapshot=None):
    metadata, explainer = model_explainer(directory)
    live = {(row["date"], row["tier"]): row for row in live_snapshot or ()}
    entries = [
        (as_of + timedelta(days=lead), lead, tier_index, name)
        for lead in range(30) for tier_index, name in enumerate(TIERS)
    ]
    columns = metadata["features"]
    daily_history = metadata.get("model_kind") == "daily_history"
    data = pd.DataFrame([
        {**signals(stay, lead, tier_index, live.get((stay.isoformat(), name), {}).get("booked_rooms", 0)),
         "price_ratio": 1.0}
        for stay, lead, tier_index, name in entries
    ])[columns]
    effects = explainer(data)
    counterfactual = explainer(data.assign(festival=0, holiday=0)).values
    without_events = effects.base_values + counterfactual.sum(axis=1)
    predictions = effects.base_values + effects.values.sum(axis=1)
    rows = []
    lower_tier_occ = 0.0
    curves = expected_booked(
        date.fromisoformat(metadata["as_of"]), metadata["seed"], metadata["validation_start"]
    ) if live and not daily_history else {}
    for index, (stay, lead, tier_index, name) in enumerate(entries):
        snapshot = live.get((stay.isoformat(), name), {})
        tier = replace(TIERS[name], rooms=snapshot["capacity"]) if snapshot else TIERS[name]
        booked = snapshot.get("booked_rooms", 0)
        available, effective_occ = inventory(tier, booked)
        if tier_index == 0:
            lower_tier_occ = 0.0
        pace = {}
        if snapshot and not daily_history:
            curve = curves[tier_index, stay.weekday()]
            expected, yesterday, last_week = (
                float(value) * tier.rooms / TIERS[name].rooms
                for value in np.interp([lead, lead + 1, lead + 7], PACE_LEADS, curve)
            )
            pace = dict(expected_booked_rooms=expected,
                        net_pickup_24h=snapshot.get("net_pickup_24h", 0),
                        net_pickup_7d=snapshot.get("net_pickup_7d", 0),
                        normal_pickup_24h=max(0.0, expected - yesterday),
                        normal_pickup_7d=max(0.0, expected - last_week))
        raw = float(predictions[index])
        baseline_rooms = float(np.clip(raw, booked, tier.rooms))
        event_boost = snapshot.get("event_boost_pct", 0)
        rooms = min(tier.rooms, booked + (baseline_rooms - booked) * (1 + event_boost / 100))
        local_lift = (rooms - baseline_rooms) / tier.rooms
        price, ledger = recommend(tier, PricingSnapshot(
            booked=booked, forecast_occ=rooms/tier.rooms,
            expected_occ=(pace.get("expected_booked_rooms", 0) / tier.rooms
                          * (1 - tier.cancellation_pct / 100)),
            lead_days=lead, net_pickup=snapshot.get("net_pickup", 0),
            normal_pickup=pace.get("normal_pickup_24h", 0) / 24,
            **pace,
            lower_tier_occ=lower_tier_occ,
            competitor_rate=snapshot.get("competitor_rate"),
            local_event_lift=local_lift,
            event_forecast_lift=max(0, raw - float(without_events[index])) / tier.rooms + local_lift))
        lower_tier_occ = effective_occ
        rows.append({"date": stay.isoformat(), "tier": name, "available": available,
                     "capacity": tier.rooms, "booked_rooms": booked,
                     "contracted_room_revenue": snapshot.get("contracted_room_revenue", 0),
                     "live_rate": snapshot.get("live_rate", tier.base),
                     "locked": snapshot.get("locked", False), "version": snapshot.get("version"),
                     "forecast_rooms": rooms, "raw_prediction": raw,
                     "event_boost_pct": event_boost, "competitor_rate": snapshot.get("competitor_rate"),
                     "booking_pace": pace or None,
                     "shap_base": float(effects.base_values[index]),
                     "shap_rooms": dict(zip(columns, effects.values[index].astype(float).tolist())),
                     "base_rate": tier.base, "recommended_rate": price, "adjustments_inr": ledger})
    for start in range(0, len(rows), len(TIERS)):
        same_date = rows[start:start + len(TIERS)]
        ladder = enforce_price_ladder({row["tier"]: row["recommended_rate"] for row in same_date})
        for row in same_date:
            rate = ladder[row["tier"]]
            if rate != row["recommended_rate"]:
                row["adjustments_inr"]["tier_ladder"] = rate - row["recommended_rate"]
                row["recommended_rate"] = rate
    return {"as_of": as_of.isoformat(), "timezone": "Asia/Kolkata",
            "model_version": metadata.get("version", "synthetic-seed"),
            "inventory_source": "supabase" if live_snapshot is not None else "offline", "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--model", type=Path, default=Path("fixtures/model"))
    args = parser.parse_args()
    print(json.dumps(forecast(args.as_of or datetime.now(ZoneInfo("Asia/Kolkata")).date(), args.model)))
