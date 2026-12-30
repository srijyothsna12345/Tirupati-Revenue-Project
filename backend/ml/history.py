"""Validate daily PMS history and train a forecast candidate without booking snapshots."""

import csv
import io
import json
import math
from datetime import date
from hashlib import sha256

import numpy as np
import pandas as pd
import shap
from xgboost import XGBRegressor

from backend.app.services.pricing import TIERS
from backend.ml.snapshots import signals
from backend.ml.train import errors

HEADER = ("date", "room_type", "occupancy", "price")
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 15_000
MIN_DAYS = 90
FEATURES = ("tier", "weekday", "month", "weekend", "festival", "holiday", "summer_weekend",
            "muhurtham_flag", "school_exam_trough", "weather_disruption_index",
            "transport_arrival_proxy", "price_ratio")


class InvalidHistory(ValueError):
    def __init__(self, detail):
        self.detail = detail
        super().__init__(detail["message"])


def read_history(content: bytes, business_date: date):
    if len(content) > MAX_BYTES:
        raise InvalidHistory({"message": "Upload a CSV of at most 2 MiB."})
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InvalidHistory({"message": "Use a UTF-8 CSV."}) from error
    if "\x00" in text:
        raise InvalidHistory({"message": "Use a text CSV without binary characters."})

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    encountered = set()
    records = []
    problems = []
    problem_count = 0
    try:
        if tuple(next(reader, ())) != HEADER:
            raise InvalidHistory({"message": "Expected exactly these columns: date, room_type, occupancy, price."})
        for count, row in enumerate(reader, 1):
            if count > MAX_ROWS:
                raise InvalidHistory({"message": f"Use a CSV with at most {MAX_ROWS:,} rows."})
            try:
                if len(row) != 4 or not all(row):
                    raise ValueError("Supply all four fields.")
                raw_date, tier, occupancy, price = row
                try:
                    day = date.fromisoformat(raw_date)
                except ValueError as error:
                    raise ValueError("Use an ISO date in YYYY-MM-DD format.") from error
                if raw_date != day.isoformat() or day >= business_date:
                    raise ValueError("Use a historical ISO date before the current IST business date.")
                if tier not in TIERS:
                    raise ValueError("Use one of the four configured room tiers.")
                try:
                    occupancy, price = float(occupancy), float(price)
                except ValueError as error:
                    raise ValueError("Occupancy and price must be numeric.") from error
                if not math.isfinite(occupancy) or not 0 <= occupancy <= 100:
                    raise ValueError("Occupancy must be between 0 and 100.")
                if not math.isfinite(price) or not 0 < price <= np.finfo(np.float32).max:
                    raise ValueError("Use a finite, positive room price within the supported numeric range.")
                if (day, tier) in encountered:
                    raise ValueError("Duplicate date and room tier.")
                encountered.add((day, tier))
                records.append((day, tier, occupancy, price))
            except ValueError as error:
                problem_count += 1
                if len(problems) < 30:
                    problems.append({"row": reader.line_num, "message": str(error)})
    except csv.Error as error:
        raise InvalidHistory({
            "message": "Invalid CSV formatting.",
            "errors": [{"row": reader.line_num, "message": str(error)}],
        }) from error
    if problems:
        raise InvalidHistory({"message": f"{problem_count} CSV rows need attention.", "errors": problems})

    days = sorted({record[0] for record in records})
    validation_start = days[int(len(days) * .6)] if days else business_date
    test_start = days[int(len(days) * .8)] if days else business_date
    coverage = {}
    for tier in TIERS:
        tier_days = [day for day, name, _, _ in records if name == tier]
        training = sum(day < validation_start for day in tier_days)
        validation = sum(validation_start <= day < test_start for day in tier_days)
        testing = len(tier_days) - training - validation
        coverage[tier] = {
            "days": len(tier_days), "gaps": (max(tier_days) - min(tier_days)).days + 1 - len(tier_days) if tier_days else 0,
            "train": training, "validation": validation, "test": testing,
        }
    if any(row["days"] < MIN_DAYS or min(row["train"], row["validation"], row["test"]) < 7
           for row in coverage.values()):
        raise InvalidHistory({
            "message": "Provide at least 90 historical dates per tier and at least seven in each chronological split.",
            "coverage": coverage,
        })
    return records, coverage, validation_start, test_start


def train_history(content, business_date, output, version):
    records, coverage, validation_start, test_start = read_history(content, business_date)
    indexes = {name: index for index, name in enumerate(TIERS)}
    data = pd.DataFrame([
        {"date": day, **signals(day, 0, indexes[name], 0),
         "price_ratio": price / TIERS[name].base, "rooms_sold": occupancy * TIERS[name].rooms / 100}
        for day, name, occupancy, price in records
    ]).sort_values(["date", "tier"])
    fit = data[data.date < validation_start]
    validation = data[(data.date >= validation_start) & (data.date < test_start)]
    test = data[data.date >= test_start]
    columns = list(FEATURES)
    model = XGBRegressor(n_estimators=250, max_depth=3, learning_rate=.05,
                         early_stopping_rounds=15, random_state=42, n_jobs=2)
    model.fit(fit[columns], fit.rooms_sold, eval_set=[(validation[columns], validation.rooms_sold)], verbose=False)
    prediction = model.predict(test[columns])
    weekly = fit.groupby(["tier", "weekday"]).rooms_sold.mean()
    tier_means = fit.groupby("tier").rooms_sold.mean()
    baseline = np.array([weekly.get((row.tier, row.weekday), tier_means.loc[row.tier]) for row in test.itertuples()])
    booster = model.get_booster()[:model.best_iteration + 1]
    explanation = shap.TreeExplainer(booster)(test[columns].iloc[:32])
    np.testing.assert_allclose(explanation.base_values + explanation.values.sum(axis=1), prediction[:32], atol=1e-4)
    metrics = {
        "model_kind": "daily_history", "version": version, "features": columns,
        "dataset_sha256": sha256(content).hexdigest(), "coverage": coverage,
        "history_start": data.date.iloc[0].isoformat(), "history_end": data.date.iloc[-1].isoformat(),
        "validation_start": validation_start.isoformat(), "test_start": test_start.isoformat(),
        "xgboost": errors(test.rooms_sold.to_numpy(), prediction),
        "weekday_baseline": errors(test.rooms_sold.to_numpy(), baseline),
        "by_tier": {name: errors(test.rooms_sold.to_numpy()[test.tier == index], prediction[test.tier == index])
                    for name, index in indexes.items()},
    }
    output.mkdir(parents=True, exist_ok=False)
    booster.save_model(output / "model.json")
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2, allow_nan=False), encoding="utf-8")
    return metrics
