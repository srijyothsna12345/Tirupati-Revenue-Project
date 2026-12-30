"""Emit a 30-day IST forecast with demand and price explanations."""
import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import shap
from xgboost import Booster

from backend.app.services.pricing import PricingSnapshot, TIERS, recommend
from backend.ml.snapshots import signals


def forecast(as_of, directory):
    metadata = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
    model = Booster()
    model.load_model(directory / "model.json")
    entries = [
        (as_of + timedelta(days=lead), name, tier, signals(as_of + timedelta(days=lead), lead, index, 0))
        for lead in range(30) for index, (name, tier) in enumerate(TIERS.items())
    ]
    columns = metadata["features"]
    data = pd.DataFrame([features for _, _, _, features in entries])[columns]
    explainer = shap.TreeExplainer(model)
    effects = explainer(data)
    counterfactual = explainer(data.assign(festival=0, holiday=0)).values
    without_events = effects.base_values + counterfactual.sum(axis=1)
    predictions = effects.base_values + effects.values.sum(axis=1)
    rows = []
    for index, (stay, name, tier, features) in enumerate(entries):
        raw = float(predictions[index])
        rooms = float(np.clip(raw, 0, tier.rooms))
        price, ledger = recommend(tier, PricingSnapshot(
            booked=0, forecast_occ=rooms/tier.rooms, expected_occ=0,
            lead_days=features["lead"],
            event_forecast_lift=max(0, raw - float(without_events[index]))/tier.rooms))
        rows.append({"date": stay.isoformat(), "tier": name, "available": tier.rooms,
                     "forecast_rooms": rooms, "raw_prediction": raw,
                     "shap_base": float(effects.base_values[index]),
                     "shap_rooms": dict(zip(columns, effects.values[index].astype(float).tolist())),
                     "base_rate": tier.base, "recommended_rate": price, "adjustments_inr": ledger})
    return {"as_of": as_of.isoformat(), "timezone": "Asia/Kolkata", "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--model", type=Path, default=Path("fixtures/model"))
    args = parser.parse_args()
    print(json.dumps(forecast(args.as_of or datetime.now(ZoneInfo("Asia/Kolkata")).date(), args.model)))
