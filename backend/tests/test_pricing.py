import math
import unittest

from backend.app.services.pricing import (
    PricingSnapshot,
    TIERS,
    automatic_rate,
    enforce_price_ladder,
    inventory,
    quote,
    recommend,
)


class PricingTests(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(sum(t.rooms for t in TIERS.values()), 50)
        self.assertEqual(inventory(TIERS["Standard"], 20), (0, 0.92))

    def test_flat_fee(self):
        self.assertEqual(quote(TIERS["Deluxe"], 3, [4200, 4600]),
                         dict(room=8800, extra=1600, total=10400))

    def test_guest_limit(self):
        with self.assertRaises(ValueError):
            quote(TIERS["Standard"], 4, [2800])

    def test_publish(self):
        tier = TIERS["Deluxe"]
        self.assertEqual(automatic_rate(tier, 4200, 5050), 4830)
        self.assertEqual(automatic_rate(tier, 4200, 4235), 4200)

    def test_bounds(self):
        for tier in TIERS.values():
            self.assertEqual(automatic_rate(tier, tier.floor, 0), tier.floor)
            self.assertEqual(automatic_rate(tier, tier.ceiling, 99999), tier.ceiling)

    def test_smooth_velocity_rush_monotonic(self):
        tier = TIERS["Deluxe"]
        def snap(net):
            return PricingSnapshot(
                booked=10, expected_occ=0.60, forecast_occ=0.65,
                lead_days=5, net_pickup=net, normal_pickup=1.0,
            )
        _, adj_1 = recommend(tier, snap(1))
        _, adj_2 = recommend(tier, snap(2))
        _, adj_3 = recommend(tier, snap(3))
        _, adj_6 = recommend(tier, snap(6))
        self.assertEqual(adj_1["velocity"], 0)
        self.assertGreater(adj_2["velocity"], adj_1["velocity"])
        self.assertGreater(adj_3["velocity"], adj_2["velocity"])
        self.assertGreaterEqual(adj_6["velocity"], adj_3["velocity"])
        self.assertLessEqual(adj_6["velocity"], round(tier.base * 0.20))

    def test_slump_zero_bookings_not_rewarded_over_weak_demand(self):
        tier = TIERS["Deluxe"]
        p0, a0 = recommend(tier, PricingSnapshot(booked=10, expected_occ=0.60, forecast_occ=0.65, lead_days=5, net_pickup=0, normal_pickup=10.0))
        p1, a1 = recommend(tier, PricingSnapshot(booked=10, expected_occ=0.60, forecast_occ=0.65, lead_days=5, net_pickup=1, normal_pickup=10.0))
        p3, a3 = recommend(tier, PricingSnapshot(booked=10, expected_occ=0.60, forecast_occ=0.65, lead_days=5, net_pickup=3, normal_pickup=10.0))
        self.assertLessEqual(a0["velocity"], a1["velocity"])
        self.assertLessEqual(a1["velocity"], a3["velocity"])
        self.assertLessEqual(p0, p1)
        self.assertLessEqual(p1, p3)

    def test_nan_and_negative_inputs_rejected(self):
        tier = TIERS["Deluxe"]
        with self.assertRaises(ValueError):
            recommend(tier, PricingSnapshot(booked=10, expected_occ=0.60, forecast_occ=0.65, lead_days=5, shock_multiplier=float("nan"), shock_hours_remaining=12.0))
        with self.assertRaises(ValueError):
            recommend(tier, PricingSnapshot(booked=10, expected_occ=0.60, forecast_occ=0.65, lead_days=5, shock_multiplier=0.2, shock_hours_remaining=float("nan")))
        with self.assertRaises(ValueError):
            recommend(tier, PricingSnapshot(booked=10, expected_occ=0.60, forecast_occ=0.65, lead_days=5, normal_pickup=-1.0))

    def test_early_pickup_no_slower_demand_cliff(self):
        tier = TIERS["Standard"]
        fast, _ = recommend(tier, PricingSnapshot(
            booked=5, forecast_occ=0.65, expected_occ=0.092, lead_days=29,
            expected_booked_rooms=2, net_pickup=2, normal_pickup=1.0,
            net_pickup_24h=3, normal_pickup_24h=1,
        ))
        slow, _ = recommend(tier, PricingSnapshot(
            booked=5, forecast_occ=0.65, expected_occ=0.092, lead_days=29,
            expected_booked_rooms=2, net_pickup=2, normal_pickup=1.1,
            net_pickup_24h=3, normal_pickup_24h=1,
        ))
        self.assertGreaterEqual(fast, slow)

    def test_shock_decay_and_ledger_reconciliation(self):
        tier = TIERS["Deluxe"]
        full_p, full = recommend(tier, PricingSnapshot(
            booked=10, expected_occ=0.60, forecast_occ=0.65,
            lead_days=5, shock_multiplier=-0.20, shock_reason="Heavy rain",
            shock_hours_remaining=12.0,
        ))
        half_p, half = recommend(tier, PricingSnapshot(
            booked=10, expected_occ=0.60, forecast_occ=0.65,
            lead_days=5, shock_multiplier=-0.20, shock_reason="Heavy rain",
            shock_hours_remaining=6.0,
        ))
        none_p, none_adj = recommend(tier, PricingSnapshot(
            booked=10, expected_occ=0.60, forecast_occ=0.65,
            lead_days=5, shock_multiplier=0.20, shock_hours_remaining=None,
        ))
        self.assertEqual(full["shock"], round(tier.base * -0.20))
        self.assertEqual(half["shock"], round(tier.base * -0.10))
        self.assertEqual(none_adj["shock"], 0)  # No permanent un-decayed shock
        self.assertEqual(tier.base + sum(full.values()), full_p)
        self.assertEqual(tier.base + sum(half.values()), half_p)
        self.assertEqual(tier.base + sum(none_adj.values()), none_p)

    def test_enforce_price_ladder_handles_skipped_tiers_and_validation(self):
        # Skipping Executive Family must require 800 + 1000 = 1800 above Deluxe
        fixed = enforce_price_ladder({"Standard": 5600, "Deluxe": 4200, "Temple-View Suite": 6800})
        self.assertEqual(fixed["Deluxe"], 6100)
        self.assertGreaterEqual(fixed["Temple-View Suite"] - fixed["Deluxe"], 1800)

        with self.assertRaises(ValueError):
            enforce_price_ladder({"Standard": 2800.5})  # type: ignore[dict-item]
        with self.assertRaises(ValueError):
            enforce_price_ladder({"Presidential": 10000})
