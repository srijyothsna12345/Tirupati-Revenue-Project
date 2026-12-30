import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.main import app


class BookingOperationsTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1:5173")

    @patch("backend.app.routes.bookings.supabase_rpc")
    def test_roster_filters_and_paginates(self, rpc):
        rpc.return_value = {"rows": [], "total": 0}
        result = self.client.get("/api/bookings?check_in=2026-12-30&limit=25&offset=50")
        self.assertEqual(result.status_code, 200)
        rpc.assert_called_once_with("booking_roster", {
            "p_check_in": "2026-12-30", "p_limit": 25, "p_offset": 50,
        })
        self.assertEqual(self.client.get("/api/bookings?check_in=invalid").status_code, 422)
        self.assertEqual(self.client.get("/api/bookings?limit=101").status_code, 422)
        self.assertEqual(rpc.call_count, 1)

    @patch("backend.app.routes.bookings.supabase_rpc")
    def test_check_in_validates_id_and_same_origin(self, rpc):
        booking_id = "12345678-1234-1234-1234-123456789012"
        path = f"/api/bookings/{booking_id}/check-in"
        rpc.return_value = {"id": booking_id, "status": "checked_in"}
        self.assertEqual(self.client.post(path, headers={"Origin": "https://example.com"}).status_code, 403)
        self.assertEqual(self.client.post("/api/bookings/invalid/check-in").status_code, 422)
        self.assertEqual(self.client.post(path, json={}).json()["status"], "checked_in")
        rpc.assert_called_once_with("check_in_booking", {"p_booking_id": booking_id})

    @patch("backend.app.routes.bookings.supabase_rpc")
    def test_audit_endpoint_is_a_paginated_read(self, rpc):
        rpc.return_value = [{"trigger_event": "check_in"}]
        self.assertEqual(self.client.get("/api/audit-logs?limit=26&offset=25").json(),
                         [{"trigger_event": "check_in"}])
        rpc.assert_called_once_with("recent_pricing_audit", {"p_limit": 26, "p_offset": 25})
        self.assertEqual(self.client.post("/api/audit-logs", json={}).status_code, 405)
        self.assertEqual(rpc.call_count, 1)
