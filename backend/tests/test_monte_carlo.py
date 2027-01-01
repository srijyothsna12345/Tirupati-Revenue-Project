import unittest

from backend.scripts.monte_carlo import simulate


class MonteCarloTests(unittest.TestCase):
    def test_identical_rates_have_exactly_zero_paired_uplift(self):
        row = {"tier": "Standard", "capacity": 20, "forecast_rooms": 10,
               "base_rate": 2800, "recommended_rate": 2800}
        assumptions = (1.0, 1.2, 0.0, 700)
        result = simulate([row], 100, 17, assumptions)
        self.assertEqual(result, simulate([row], 100, 17, assumptions))
        self.assertEqual(result["dynamic"], result["static"])
        self.assertEqual(result["mean_profit_delta_inr"], 0)
        self.assertEqual(result["profit_delta_p05_p95_inr"], [0, 0])

    def test_demand_above_capacity_never_sells_extra_rooms(self):
        row = {"tier": "Deluxe", "capacity": 16, "forecast_rooms": 100,
               "base_rate": 4200, "recommended_rate": 3000}
        result = simulate([row], 100, 17, (1.0, 1.2, 0.0, 700))
        self.assertEqual(result["static"]["mean_occupancy_pct"], result["dynamic"]["mean_occupancy_pct"])
        self.assertLessEqual(result["dynamic"]["mean_occupancy_pct"], 100)
        self.assertLess(result["mean_profit_delta_inr"], 0)
