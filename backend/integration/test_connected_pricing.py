"""Regression coverage for the trained model with connected inventory."""

import unittest
from datetime import date, timedelta
from unittest.mock import patch

from backend.app.main import MODEL, overview
from backend.app.services.pricing import TIERS
from backend.scripts.dry_run import forecast


class ConnectedPricingTests(unittest.TestCase):
    def test_pickup_and_cancellation_refresh_the_recommendation(self):
        day = date(2026, 12, 30)
        snapshot = [
            {
                "tier": name,
                "date": (day + timedelta(days=offset)).isoformat(),
                "capacity": tier.rooms,
                "booked_rooms": 0,
                "live_rate": tier.base,
            }
            for offset in range(30)
            for name, tier in TIERS.items()
        ]
        # Use a date well ahead of arrival so a late-stay floor does not mask pickup.
        index = 21 * len(TIERS)
        baseline = forecast(day, MODEL, snapshot)
        before = baseline["rows"][index]
        self.assertEqual(baseline["inventory_source"], "supabase")
        self.assertEqual(len(baseline["rows"]), 120)

        snapshot[index].update(booked_rooms=3, net_pickup=3, contracted_room_revenue=8400)
        result = forecast(day, MODEL, snapshot)
        booked = result["rows"][index]
        self.assertEqual(booked["available"], 17)
        self.assertEqual(booked["live_rate"], before["live_rate"])
        self.assertGreater(booked["adjustments_inr"]["velocity"], 0)
        self.assertGreater(booked["recommended_rate"], before["recommended_rate"])
        self.assertEqual(booked["recommended_rate"],
                         booked["base_rate"] + sum(booked["adjustments_inr"].values()))
        self.assertAlmostEqual(booked["raw_prediction"],
                               booked["shap_base"] + sum(booked["shap_rooms"].values()), places=5)

        with patch("backend.app.main.current_forecast", return_value=result):
            summary = overview(tier="Standard")
        static_pickup_revenue = sum(
            row["base_rate"] * (row["forecast_rooms"] - row["booked_rooms"])
            for row in summary["rows"]
        )
        self.assertAlmostEqual(summary["static_revenue"], 8400 + static_pickup_revenue)
        self.assertAlmostEqual(summary["revpar"], summary["dynamic_revenue"] / 600)

        snapshot[index].update(booked_rooms=0, net_pickup=0, contracted_room_revenue=0)
        self.assertEqual(forecast(day, MODEL, snapshot)["rows"][index], before)
