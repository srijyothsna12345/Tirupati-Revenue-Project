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

from backend.app.services.pricing import PricingSnapshot, TIERS, inventory, recommend
from backend.ml.snapshots import LEADS, signals, snapshots


@lru_cache(maxsize=1)
def model_explainer(directory):
    metadata = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
    model = Booster()
    model.load_model(directory / "model.json")
    return metadata, shap.TreeExplainer(model)


@lru_cache(maxsize=1)
def expected_booked(training_date, seed):
    observations = defaultdict(list)
    for row in snapshots(training_date, seed):
        observations[row["tier"], row["lead"]].append(row["booked"])
    return {
        tier_index: [float(np.mean(observations[tier_index, lead])) for lead in LEADS]
        for tier_index in range(len(TIERS))
    }


def forecast(as_of, directory, live_snapshot=None):
    metadata, explainer = model_explainer(directory)
    live = {(row["date"], row["tier"]): row for row in live_snapshot or ()}
    entries = [
        (as_of + timedelta(days=lead), lead, tier_index, name)
        for lead in range(30) for tier_index, name in enumerate(TIERS)
    ]
    columns = metadata["features"]
    data = pd.DataFrame([
        signals(stay, lead, tier_index, live.get((stay.isoformat(), name), {}).get("booked_rooms", 0))
        for stay, lead, tier_index, name in entries
    ])[columns]
    effects = explainer(data)
    counterfactual = explainer(data.assign(festival=0, holiday=0)).values
    without_events = effects.base_values + counterfactual.sum(axis=1)
    predictions = effects.base_values + effects.values.sum(axis=1)
    rows = []
    lower_tier_occ = 0.0
    curves = expected_booked(date.fromisoformat(metadata["as_of"]), metadata["seed"]) if live else {}
    for index, (stay, lead, tier_index, name) in enumerate(entries):
        snapshot = live.get((stay.isoformat(), name), {})
        tier = replace(TIERS[name], rooms=snapshot["capacity"]) if snapshot else TIERS[name]
        booked = snapshot.get("booked_rooms", 0)
        available, effective_occ = inventory(tier, booked)
        if tier_index == 0:
            lower_tier_occ = 0.0
        expected_occ = 0.0
        normal_pickup = 0.0
        if snapshot:
            curve = curves[tier_index]
            expected = float(np.interp(lead, LEADS, curve))
            yesterday = float(np.interp(lead + 1, LEADS, curve))
            expected_occ = expected * (100 - tier.cancellation_pct) / (100 * TIERS[name].rooms)
            normal_pickup = max(0.0, expected - yesterday) / 24
        raw = float(predictions[index])
        rooms = float(np.clip(raw, booked, tier.rooms))
        price, ledger = recommend(tier, PricingSnapshot(
            booked=booked, forecast_occ=rooms/tier.rooms, expected_occ=expected_occ,
            lead_days=lead, net_pickup=snapshot.get("net_pickup", 0), normal_pickup=normal_pickup,
            lower_tier_occ=lower_tier_occ,
            event_forecast_lift=max(0, raw - float(without_events[index]))/tier.rooms))
        lower_tier_occ = effective_occ
        rows.append({"date": stay.isoformat(), "tier": name, "available": available,
                     "capacity": tier.rooms, "booked_rooms": booked,
                     "contracted_room_revenue": snapshot.get("contracted_room_revenue", 0),
                     "live_rate": snapshot.get("live_rate", tier.base),
                     "locked": snapshot.get("locked", False), "version": snapshot.get("version"),
                     "forecast_rooms": rooms, "raw_prediction": raw,
                     "shap_base": float(effects.base_values[index]),
                     "shap_rooms": dict(zip(columns, effects.values[index].astype(float).tolist())),
                     "base_rate": tier.base, "recommended_rate": price, "adjustments_inr": ledger})
    return {"as_of": as_of.isoformat(), "timezone": "Asia/Kolkata",
            "inventory_source": "supabase" if live_snapshot is not None else "offline", "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--model", type=Path, default=Path("fixtures/model"))
    args = parser.parse_args()
    print(json.dumps(forecast(args.as_of or datetime.now(ZoneInfo("Asia/Kolkata")).date(), args.model)))
