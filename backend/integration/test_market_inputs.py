import unittest
from datetime import date, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import MODEL, app
from backend.scripts.dry_run import forecast


class MarketInputTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:5173")

    @patch("backend.app.routes.market.supabase_rpc")
    def test_event_name_is_passed_as_data_and_invalid_ranges_are_rejected(self, rpc):
        payload = dict(title="Pilgrims' festival", start="2026-12-30", end="2026-12-31", boost=25)
        rpc.return_value = {"id": "event"}
        self.assertEqual(self.client.post("/api/events", json=payload).status_code, 201)
        rpc.assert_called_once_with("update_market_event", {
            f"p_{key}": value for key, value in payload.items()
        })
        self.assertEqual(self.client.post("/api/events", json={**payload, "end": "2026-12-29"}).status_code, 422)
        self.assertEqual(self.client.post("/api/events", json={**payload, "boost": "25"}).status_code, 422)
        self.assertEqual(self.client.delete("/api/events/not-a-uuid").status_code, 422)
        self.assertEqual(rpc.call_count, 1)

    @patch("backend.app.routes.market.supabase_rpc")
    def test_competitor_edit_requires_a_known_name_and_observation_version(self, rpc):
        payload = dict(tier="Deluxe", stay_date="2026-12-30", competitor="Taj Tirupati",
                       rate=5250, observed_at=None)
        rpc.return_value = {"rate": 5250}
        self.assertEqual(self.client.put("/api/competitors", json=payload).json(), {"rate": 5250})
        rpc.assert_called_once_with("update_market_competitor", {
            f"p_{key}": value for key, value in payload.items()
        })
        self.assertEqual(self.client.put("/api/competitors", json={**payload, "competitor": "Other"}).status_code, 422)
        self.assertEqual(self.client.put("/api/competitors", json={**payload, "tier": "Unknown"}).status_code, 422)
        self.assertEqual(self.client.put("/api/competitors", json={**payload, "observed_at": "2026-12-30T08:00:00"}).status_code, 422)
        self.assertEqual(rpc.call_count, 1)

    def test_market_inputs_change_the_recommendation_ledger_without_changing_live_rate(self):
        day = date(2026, 12, 30)
        stay = (day + timedelta(days=21)).isoformat()
        snapshot = dict(date=stay, tier="Standard", capacity=20, booked_rooms=2, live_rate=2800)

        def standard(extra):
            result = forecast(day, MODEL, [{**snapshot, **extra}])
            return next(row for row in result["rows"] if row["date"] == stay and row["tier"] == "Standard")

        baseline = standard({})
        changed = standard({"event_boost_pct": 25, "competitor_rate": 5000})
        self.assertGreater(changed["forecast_rooms"], baseline["forecast_rooms"])
        self.assertGreater(changed["adjustments_inr"]["local_event"], 0)
        self.assertEqual(changed["adjustments_inr"]["competitor"], 420)
        self.assertEqual(changed["live_rate"], baseline["live_rate"])
        self.assertEqual(changed["raw_prediction"], baseline["raw_prediction"])
        self.assertEqual(changed["recommended_rate"], changed["base_rate"] + sum(changed["adjustments_inr"].values()))
