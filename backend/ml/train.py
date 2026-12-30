"""Train and evaluate XGBoost on a chronological split of simulated snapshots."""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import shap
from xgboost import XGBRegressor

from backend.ml.snapshots import snapshots


def errors(actual, predicted):
    absolute = np.abs(actual - predicted)
    return {"mae_rooms": float(absolute.mean()),
            "wape": float(absolute.sum() / actual.sum()) if actual.sum() else None}


def train(as_of, output):
    data = pd.DataFrame(snapshots(as_of))
    columns = [name for name in data if name not in ("date", "rooms_sold")]
    validation_start = (as_of - timedelta(days=60)).isoformat()
    test_start = (as_of - timedelta(days=30)).isoformat()
    fit = data[data.date < validation_start]
    validation = data[(data.date >= validation_start) & (data.date < test_start)]
    test = data[data.date >= test_start]
    model = XGBRegressor(n_estimators=350, max_depth=4, learning_rate=.05,
                          early_stopping_rounds=20, random_state=42, n_jobs=2)
    model.fit(fit[columns], fit.rooms_sold,
              eval_set=[(validation[columns], validation.rooms_sold)], verbose=False)
    predicted = model.predict(test[columns])
    group = fit.groupby(["tier", "weekday"]).rooms_sold.mean()
    baseline = np.array([group.loc[row.tier, row.weekday] for row in test.itertuples()])
    # Use precisely the trees selected by early stopping for inference and SHAP.
    booster = model.get_booster()[:model.best_iteration + 1]
    explanation = shap.TreeExplainer(booster)(test[columns].iloc[:32])
    np.testing.assert_allclose(explanation.base_values + explanation.values.sum(axis=1),
                               predicted[:32], atol=1e-4)
    output.mkdir(parents=True, exist_ok=True)
    booster.save_model(output / "model.json")
    metrics = {"features": columns, "as_of": as_of.isoformat(), "seed": 42,
               "validation_start": validation_start, "test_start": test_start,
               "xgboost": errors(test.rooms_sold, predicted),
               "weekday_baseline": errors(test.rooms_sold, baseline),
               "by_tier": {}, "by_lead": {}}
    for column, key in (("tier", "by_tier"), ("lead", "by_lead")):
        for value in sorted(test[column].unique()):
            mask = test[column].to_numpy() == value
            metrics[key][str(value)] = errors(test.rooms_sold.to_numpy()[mask], predicted[mask])
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    train(args.as_of, args.output)
