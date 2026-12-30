"""Generate reproducible synthetic Tirupati daily training history."""
import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

from backend.app.services.pricing import TIERS


def generate(as_of: date, seed: int = 42):
    rng = random.Random(seed)
    for offset in range(730, 0, -1):
        day = as_of - timedelta(days=offset)
        weekend = day.weekday() >= 4
        summer = day.month in (4, 5, 6)
        monsoon = day.month in (7, 8, 9)
        holiday = (day.month, day.day) in {(1, 26), (8, 15), (10, 2)}
        for index, (name, tier) in enumerate(TIERS.items()):
            rate = round(tier.base * (1 + .12 * weekend + .22 * holiday))
            demand = (.62 + .20 * weekend + .08 * (summer and weekend)
                      - .09 * monsoon + .22 * holiday - .035 * index)
            sold = round(tier.rooms * max(0, min(1, demand + rng.gauss(0, .07))))
            yield day.isoformat(), name, round(100 * sold / tier.rooms, 4), rate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("date", "room_type", "occupancy", "price"))
        writer.writerows(generate(args.as_of, args.seed))


if __name__ == "__main__":
    main()
