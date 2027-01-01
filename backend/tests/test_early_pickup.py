import unittest
from dataclasses import replace

from backend.app.services.pricing import PricingSnapshot, TIERS, automatic_rate, recommend


class EarlyPickupTests(unittest.TestCase):
    def test_early_rush_and_cancellation(self):
        tier = TIERS["Standard"]
        snapshot = PricingSnapshot(
            booked=5, forecast_occ=.65, expected_occ=.092, lead_days=29,
            expected_booked_rooms=2, net_pickup_24h=3, normal_pickup_24h=1,
        )
        price, ledger = recommend(tier, snapshot)
        self.assertEqual(ledger["early_pickup"], 196)
        self.assertEqual(price, 2996)
        self.assertEqual(automatic_rate(tier, tier.base, price), price)

        weekly = replace(snapshot, net_pickup_24h=0, net_pickup_7d=5, normal_pickup_7d=2)
        self.assertEqual(recommend(tier, weekly)[1]["early_pickup"], 196)
        for cooled in (
            replace(snapshot, booked=3, net_pickup_24h=1),
            replace(snapshot, net_pickup_24h=1, normal_pickup_24h=0),
            replace(snapshot, normal_pickup_24h=2),
            replace(snapshot, lead_days=19),
            replace(weekly, net_pickup_7d=4),
        ):
            with self.subTest(cooled=cooled):
                self.assertEqual(recommend(tier, cooled)[1]["early_pickup"], 0)

        hourly = recommend(tier, replace(snapshot, net_pickup=3, normal_pickup=1))[1]
        self.assertGreater(hourly["velocity"], 450)
        self.assertEqual(hourly["early_pickup"], 0)
