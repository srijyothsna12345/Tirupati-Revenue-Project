"""Paired 30-day pricing simulation with explicit synthetic cost assumptions."""

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np

from backend.app.services.pricing import TIERS
from backend.scripts.dry_run import forecast

SCENARIOS = {
    "conservative": (0.85, 0.75, 0.03, 850),
    "reference": (1.00, 1.20, 0.00, 700),
    "strong_demand": (1.15, 1.50, -0.02, 600),
}
FIXED_COST = 600_000


def simulate(rows, trials, seed, assumptions, fixed_cost=FIXED_COST):
    """Compare both strategies using the same random conditions and physical caps."""
    demand_factor, elasticity, cancellation_shift, room_cost = assumptions
    rng = np.random.default_rng(seed)
    capacity = np.array([r["capacity"] for r in rows])
    demand = rng.normal(0, 0.09, (trials, len(rows))) * capacity
    demand = np.maximum(0, demand + demand_factor * np.array([r["forecast_rooms"] for r in rows]))
    elasticities = np.clip(rng.normal(elasticity, 0.20, (trials, 1)), 0.1, 3)
    cancellation = np.clip(rng.normal(0, 0.02, (trials, len(rows)))
                           + [TIERS[r["tier"]].cancellation_pct / 100 for r in rows]
                           + cancellation_shift, 0, 0.35)
    costs = np.maximum(0, rng.normal(room_cost, 100, (trials, 1)))
    base = np.array([r["base_rate"] for r in rows])

    def project(rates):
        reserved = np.minimum(capacity, demand * (rates / base) ** -elasticities)
        occupied = reserved * (1 - cancellation)
        revenue = (occupied * rates).sum(axis=1)
        contribution = revenue - (occupied * costs).sum(axis=1)
        return revenue, occupied.sum(axis=1), contribution

    static = project(base)
    dynamic = project(np.array([r["recommended_rate"] for r in rows]))
    profit_delta = dynamic[2] - static[2]
    return {
        **{"demand_factor": demand_factor, "elasticity_mean": elasticity,
           "cancellation_shift": cancellation_shift, "variable_cost_mean_inr": room_cost,
           "fixed_cost_inr": fixed_cost},
        "static": summarize(static, capacity.sum(), fixed_cost),
        "dynamic": summarize(dynamic, capacity.sum(), fixed_cost),
        "mean_revenue_delta_inr": round(float((dynamic[0] - static[0]).mean())),
        "mean_profit_delta_inr": round(float(profit_delta.mean())),
        "profit_delta_p05_p95_inr": [round(float(x)) for x in np.quantile(profit_delta, [.05, .95])],
        "probability_dynamic_profit_higher": round(float(np.mean(profit_delta > 0)), 4),
    }


def summarize(result, capacity, fixed_cost):
    revenue, occupied, contribution = result
    return {
        "mean_net_revenue_inr": round(float(revenue.mean())),
        "mean_occupancy_pct": round(float(100 * occupied.mean() / capacity), 2),
        "mean_revpar_inr": round(float(revenue.mean() / capacity), 2),
        "mean_contribution_inr": round(float(contribution.mean())),
        "mean_estimated_profit_inr": round(float(contribution.mean() - fixed_cost)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 30))
    parser.add_argument("--trials", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument("--model", type=Path, default=Path("fixtures/model"))
    parser.add_argument("--output", type=Path, default=Path("fixtures/monte-carlo-results.json"))
    args = parser.parse_args()
    if not 1 <= args.trials <= 100_000 or args.seed < 0:
        parser.error("Use 1–100,000 trials and a nonnegative seed.")
    source = forecast(args.as_of, args.model)
    result = {"as_of": source["as_of"], "model_version": source["model_version"],
              "trials": args.trials, "seed": args.seed, "room_nights": sum(r["capacity"] for r in source["rows"]),
              "scenarios": {name: simulate(source["rows"], args.trials, args.seed, assumptions)
                            for name, assumptions in SCENARIOS.items()}}
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
