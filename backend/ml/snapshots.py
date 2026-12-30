"""Simulated demand signals and booking snapshots. Dates are demo assumptions."""
from datetime import timedelta
from random import Random

from backend.app.services.pricing import TIERS

FESTIVALS = {
    (1, 13): "Sankranti", (1, 16): "Vaikunta Ekadashi",
    (2, 7): "Ratha Saptami", (3, 24): "Ugadi", (9, 23): "Brahmotsavam",
    (10, 12): "Dussehra", (11, 4): "Diwali",
}
HOLIDAYS = {(1, 26), (8, 15), (10, 2)}
LEADS = (0, 1, 3, 7, 14, 21, 29)


def signals(stay, lead, tier_index, booked):
    month_day = (stay.month, stay.day)
    weekend = int(stay.weekday() >= 4)
    return {
        "tier": tier_index, "weekday": stay.weekday(), "month": stay.month,
        "weekend": weekend, "lead": lead, "booked": booked,
        "festival": int(month_day in FESTIVALS),
        "holiday": int(month_day in HOLIDAYS),
        "summer_weekend": int(4 <= stay.month <= 6 and weekend),
        "darshan_release_window": int(21 <= lead <= 29 and stay.day <= 5),
        "muhurtham_flag": int(stay.day % 9 == 0 and stay.month in (2, 5, 11)),
        "school_exam_trough": int(stay.month in (2, 3) and not weekend),
        "weather_disruption_index": .35 if stay.month in (7, 8, 9) else 0,
        "transport_arrival_proxy": 1.25 if weekend else .9,
    }


def snapshots(as_of, seed=42, leads=LEADS):
    rng = Random(seed)
    for offset in range(730, 0, -1):
        stay = as_of - timedelta(days=offset)
        for index, tier in enumerate(TIERS.values()):
            x = signals(stay, 0, index, 0)
            demand = (.53 + .18*x["weekend"] + .29*x["festival"] + .16*x["holiday"]
                      + .12*x["summer_weekend"] + .09*x["muhurtham_flag"]
                      - .08*x["school_exam_trough"] - .24*x["weather_disruption_index"]
                      - .025*index + rng.gauss(0, .09))
            sold = round(tier.rooms * max(0, min(1, demand)))
            pickup_bias = rng.uniform(-.07, .07)
            for lead in leads:
                pace = .78 * (1 - lead/36) + pickup_bias
                booked = min(sold, max(0, round(sold * pace)))
                yield {"date": stay.isoformat(), **signals(stay, lead, index, booked),
                       "rooms_sold": sold}
