import unittest
from datetime import date, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import MODEL, app
from backend.scripts.dry_run import forecast


class FlashRushTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:5173")
        self.payload = {
            "tier": "Standard", "stay_date": "2027-01-20", "version": None,
            "request_key": "12345678-1234-1234-1234-123456789012",
        }

    @patch("backend.app.routes.bookings.supabase_rpc")
    def test_flash_rush_accepts_only_versioned_demo_input(self, rpc):
        rpc.return_value = {"added": 1, "available": 16}
        path = "/api/admin/flash-rush"
        self.assertEqual(self.client.post(path, json=self.payload).json(), rpc.return_value)
        rpc.assert_called_once_with("simulate_flash_rush", {
            f"p_{key}": value for key, value in self.payload.items()
        })
        self.assertEqual(self.client.post(path, json={**self.payload, "request_key": "invalid"}).status_code, 422)
        self.assertEqual(self.client.post(path, json={**self.payload, "tier": "Other"}).status_code, 422)
        self.assertEqual(self.client.post(path, json={**self.payload, "added": 100}).status_code, 422)
        self.assertEqual(self.client.post(path, json=self.payload,
                                          headers={"Origin": "https://outside.example"}).status_code, 403)
        self.assertEqual(rpc.call_count, 1)

    def test_rush_increases_velocity_at_low_occupancy(self):
        day = date(2026, 12, 30)
        stay = (day + timedelta(days=21)).isoformat()
        data = dict(tier="Standard", date=stay, capacity=20, live_rate=2800)

        def standard(booked, pickup):
            result = forecast(day, MODEL, [{**data, "booked_rooms": booked, "net_pickup": pickup}])
            return next(row for row in result["rows"] if row["tier"] == "Standard" and row["date"] == stay)

        before = standard(3, 1)
        after = standard(4, 2)
        self.assertGreater(before["adjustments_inr"]["velocity"], 0)
        self.assertGreater(after["adjustments_inr"]["velocity"], before["adjustments_inr"]["velocity"])
        self.assertLessEqual(after["adjustments_inr"]["velocity"], 560)
        self.assertGreater(after["recommended_rate"], before["recommended_rate"])
        self.assertEqual(after["live_rate"], before["live_rate"])
        self.assertEqual(after["available"], 16)
