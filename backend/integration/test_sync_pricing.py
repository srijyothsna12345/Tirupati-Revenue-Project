import unittest
from unittest.mock import call, patch

from fastapi.testclient import TestClient

from backend.app.main import app, publish_auto_prices


class SyncPricingTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:5173")
        self.first = dict(tier="Standard", stay_date="2026-12-30", version=None, recommended_rate=4500)
        self.second = dict(tier="Standard", stay_date="2026-12-31", version=1, recommended_rate=3100)
        self.third = dict(tier="Deluxe", stay_date="2026-12-30", version=1, recommended_rate=4400)
        self.snapshot = {"inventory_source": "supabase", "rows": [
            dict(tier="Standard", date="2026-12-30", version=None, live_rate=2800,
                 recommended_rate=4500, locked=False, adjustments_inr={"forecast": 1700}),
            dict(tier="Standard", date="2026-12-31", version=1, live_rate=2800,
                 recommended_rate=3100, locked=True, adjustments_inr={}),
            dict(tier="Deluxe", date="2026-12-30", version=2, live_rate=4200,
                 recommended_rate=4450, locked=False, adjustments_inr={}),
        ]}

    @patch("backend.app.main.supabase_rpc")
    @patch("backend.app.main.current_forecast")
    def test_sync_uses_fresh_versions_and_server_drivers(self, forecast, rpc):
        forecast.return_value = self.snapshot
        rpc.return_value = {"correlation_id": "batch-id", "rows": [
            dict(tier="Standard", date="2026-12-30", status="published",
                 live_rate=3220, capped=True, audit_id="audit-id"),
        ]}
        response = self.client.post("/api/pricing/sync-all", json={"rows": [self.first, self.second, self.third]})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual((result["published"], result["skipped"], result["capped"]), (1, 2, 1))
        self.assertEqual({row["status"] for row in result["rows"]}, {"published", "stale", "locked"})
        rpc.assert_called_once_with("sync_published_prices", {"p_rows": [
            {**self.first, "drivers": {"forecast": 1700}},
        ]})

    @patch("backend.app.main.supabase_rpc")
    @patch("backend.app.main.current_forecast")
    def test_stale_or_invalid_batch_performs_no_write(self, forecast, rpc):
        forecast.return_value = self.snapshot
        result = self.client.post("/api/pricing/sync-all", json={"rows": [self.third]})
        self.assertEqual(result.json()["rows"][0]["status"], "stale")
        self.assertEqual(self.client.post(
            "/api/pricing/sync-all", json={"rows": [self.first, self.first]},
        ).status_code, 422)
        self.assertEqual(self.client.post(
            "/api/pricing/sync-all", json={"rows": [{**self.first, "drivers": {"forged": 9999}}]},
        ).status_code, 422)
        rpc.assert_not_called()

    @patch("backend.app.main.current_forecast")
    def test_pending_excludes_locked_dates_and_small_changes(self, forecast):
        self.snapshot["rows"][2]["recommended_rate"] = 4240
        forecast.return_value = self.snapshot
        self.assertEqual([row["sync_pending"] for row in self.client.get("/api/pricing").json()["rows"]],
                         [True, False, False])

    @patch("backend.app.main.supabase_rpc")
    @patch("backend.app.main.current_forecast")
    def test_auto_worker_polls_for_due_work_and_publishes_current_versions(self, forecast, rpc):
        forecast.return_value = self.snapshot
        rpc.side_effect = [
            {"mode": "auto_pilot", "epoch": "epoch", "rows": [
                {"tier": "Standard", "date": "2026-12-31", "version": 1, "event_id": "current"},
                {"tier": "Deluxe", "date": "2026-12-30", "version": 1, "event_id": "stale"},
            ]},
            {"rows": [{"status": "locked"}]},
        ]

        publish_auto_prices()

        self.assertEqual(rpc.call_args_list, [
            call("poll_auto_pricing", {}),
            call("publish_price_batch", {"p_epoch": "epoch", "p_rows": [
                {**self.second, "event_id": "current", "drivers": {}},
            ]}),
        ])
