import unittest

from backend.app.services.pricing import TIERS, automatic_rate, inventory, quote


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
