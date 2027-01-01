import csv
import io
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

    @patch("backend.app.main.current_forecast")
    def test_export_matches_filtered_scenario_and_preserves_contracted_revenue(self, forecast):
        standard = dict(tier="Standard", date="2026-12-30", available=2, capacity=20,
                        base_rate=2800, recommended_rate=2800, live_rate=2700, forecast_rooms=19,
                        booked_rooms=18, contracted_room_revenue=48000)
        second_night = dict(standard, date="2026-12-31", available=20, booked_rooms=0,
                            contracted_room_revenue=0, forecast_rooms=10, recommended_rate=5600)
        deluxe = dict(standard, tier="Deluxe", base_rate=4200, recommended_rate=4200)
        forecast.return_value = dict(as_of=standard["date"], timezone="Asia/Kolkata",
                                     inventory_source="supabase", rows=[standard, deluxe, second_night])
        options = {"tier": "Standard", "competitor_delta": 20, "event_boost": 40}
        overview = self.client.get("/api/overview", params=options).json()
        response = self.client.get("/api/export.csv", params=options)
        self.assertEqual(response.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(response.text)))
        self.assertEqual([(row["tier"], row["date"]) for row in rows],
                         [("Standard", "2026-12-30"), ("Standard", "2026-12-31")])
        self.assertEqual({(row["competitor_delta_pct"], row["event_boost_pct"]) for row in rows}, {("20", "40")})
        self.assertEqual([int(row["scenario_rate"]) for row in rows], [3080, 5600])
        self.assertAlmostEqual(float(rows[0]["scenario_revenue"]), 48000 + 3080 * 1.4 * 1.1 ** -1.2)
        self.assertEqual(int(rows[0]["live_rate"]), 2700)
        self.assertAlmostEqual(sum(float(row["static_revenue"]) for row in rows), overview["static_revenue"])
        self.assertAlmostEqual(sum(float(row["dynamic_revenue"]) for row in rows), overview["dynamic_revenue"])
        self.assertAlmostEqual(sum(float(row["scenario_uplift"]) for row in rows), overview["scenario"]["uplift"])
        self.assertAlmostEqual(sum(float(row["scenario_revenue"]) for row in rows) / 40,
                               overview["scenario"]["revpar"])
        self.assertEqual(len(list(csv.DictReader(io.StringIO(self.client.get("/api/export.csv").text)))), 3)
        for invalid in ({"tier": "unknown"}, {"competitor_delta": -21}, {"event_boost": 41}):
            self.assertEqual(self.client.get("/api/export.csv", params=invalid).status_code, 422)

    @patch("backend.app.main.current_forecast")
    def test_calendar_uses_published_rates_and_excludes_sold_out_or_nonconsecutive_windows(self, forecast):
        dates = [("01", 20, 1950), ("02", 0, 1950), ("03", 20, 1950), ("05", 20, 2800),
                 ("06", 3, 3100), ("07", 20, 2800)]
        forecast.return_value = {"as_of": "2027-01-01", "inventory_source": "supabase", "rows": [
            dict(tier="Standard", date=f"2027-01-{day}", available=left, live_rate=rate,
                 base_rate=2800, recommended_rate=3200) for day, left, rate in dates
        ]}
        response = self.client.get("/api/calendar-prices?tier=Standard&days=7")
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["days"][0]["live_rate"], 1950)
        self.assertEqual(result["days"][1]["band"], "sold_out")
        self.assertEqual(result["days"][4]["tags"], ["low_stock"])
        self.assertEqual(result["best_value_window"], {
            "check_in": "2027-01-05", "check_out": "2027-01-08", "room_total": 8700,
        })
        self.assertEqual(self.client.get("/api/calendar-prices?start=2026-12-31").status_code, 422)
