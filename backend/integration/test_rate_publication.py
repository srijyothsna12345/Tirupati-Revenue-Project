import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.app.main import ApplyPricingRequest, LockPricingRequest, apply_price, lock_price


class RatePublicationTests(unittest.TestCase):
    def setUp(self):
        self.fields = {"tier": "Standard", "stay_date": "2026-12-30", "version": None}
        self.request = ApplyPricingRequest(**self.fields, recommended_rate=3046)
        self.row = {
            "tier": "Standard", "date": "2026-12-30", "version": None,
            "recommended_rate": 3046, "locked": False, "adjustments_inr": {"early_pickup": 196},
        }

    @patch("backend.app.main.supabase_rpc")
    @patch("backend.app.main.current_forecast")
    def test_publish_only_the_current_recommendation(self, forecast, rpc):
        forecast.return_value = {"inventory_source": "supabase", "rows": [self.row]}
        apply_price(self.request)
        rpc.assert_called_once_with("update_published_price", {
            "p_tier": "Standard", "p_stay_date": "2026-12-30", "p_version": None,
            "p_rate": 3046, "p_drivers": {"early_pickup": 196},
        })

        rpc.reset_mock()
        for change in ({"recommended_rate": 3050}, {"version": 1}, {"locked": True}):
            with self.subTest(change=change):
                forecast.return_value["rows"] = [{**self.row, **change}]
                with self.assertRaises(HTTPException) as error:
                    apply_price(self.request)
                self.assertEqual(error.exception.status_code, 409)
        rpc.assert_not_called()

    @patch("backend.app.main.supabase_rpc")
    def test_lock_preserves_virtual_row_version(self, rpc):
        lock_price(LockPricingRequest(**self.fields, locked=True))
        rpc.assert_called_once_with("update_published_price", {
            "p_tier": "Standard", "p_stay_date": "2026-12-30", "p_version": None, "p_locked": True,
        })
