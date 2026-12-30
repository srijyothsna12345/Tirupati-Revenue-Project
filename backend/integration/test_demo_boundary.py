import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app


class DemoBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:5173")
        self.quote = dict(tier="Standard", check_in="2026-12-30", check_out="2026-12-31", guests=2)

    @patch("backend.app.routes.bookings.supabase_rpc")
    def test_rejects_cross_origin_hosts_and_non_json_writes(self, rpc):
        for headers in (
            {"Origin": "https://outside.example"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            self.assertEqual(self.client.post("/api/quotes", json=self.quote, headers=headers).status_code, 403)
        self.assertEqual(self.client.post("/api/quotes", data=self.quote).status_code, 415)
        self.assertEqual(self.client.post("/api/quotes", json=self.quote,
                                          headers={"Host": "outside.example"}).status_code, 400)
        self.assertEqual(self.client.post("/api/quotes", json=dict(self.quote, rate=1)).status_code, 422)
        self.assertEqual(self.client.post("/api/quotes", json=dict(self.quote, tier="<b>Standard</b>")).status_code, 422)
        rpc.assert_not_called()

    @patch("backend.app.routes.bookings.supabase_rpc")
    def test_same_origin_json_calls_the_fixed_rpc(self, rpc):
        rpc.return_value = {"total": 2800}
        result = self.client.post("/api/quotes", json=self.quote,
                                  headers={"Origin": "http://127.0.0.1:5173"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["cache-control"], "no-store")
        rpc.assert_called_once_with("quote_or_book", {
            f"p_{name}": value for name, value in self.quote.items()
        })

    @patch("backend.app.main.current_forecast")
    def test_guest_and_admin_share_rate_and_inventory(self, forecast):
        row = dict(tier="Standard", date="2026-12-30", available=19, live_rate=3046,
                   recommended_rate=3200, adjustments_inr={"velocity": 280})
        forecast.return_value = dict(as_of=row["date"], inventory_source="supabase", rows=[row])
        admin = self.client.get("/api/pricing").json()["rows"][0]
        guest = self.client.get("/api/availability").json()["rows"][0]
        self.assertEqual(set(guest), {"tier", "date", "available", "live_rate"})
        self.assertEqual(guest, {key: admin[key] for key in guest})

    @patch("backend.app.main.current_forecast")
    def test_what_if_previews_revenue_without_changing_current_rates(self, forecast):
        row = dict(tier="Standard", date="2026-12-30", available=20, capacity=20,
                   base_rate=2800, recommended_rate=2800, live_rate=2800, forecast_rooms=10,
                   booked_rooms=0, contracted_room_revenue=0)
        forecast.return_value = dict(as_of=row["date"], timezone="Asia/Kolkata",
                                     inventory_source="supabase", rows=[row])
        preview = self.client.get("/api/overview?event_boost=20").json()
        self.assertEqual(preview["dynamic_revenue"], 28000)
        self.assertEqual(preview["scenario"]["uplift"], 5600)
        self.assertEqual(preview["rows"][0]["live_rate"], 2800)
        self.assertEqual(self.client.get("/api/overview?event_boost=41").status_code, 422)
