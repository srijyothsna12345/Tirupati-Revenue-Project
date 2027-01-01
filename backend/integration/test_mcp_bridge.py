import unittest
from datetime import date
from unittest.mock import patch
from uuid import UUID

from backend.mcp_server import book_room, get_room_quotes


class MCPBridgeTests(unittest.TestCase):
    @patch("backend.mcp_server.request_api")
    def test_booking_forwards_the_confirmed_quote_and_reuses_the_guest_request_key(self, api):
        dates = ("Deluxe", date(2027, 1, 1), date(2027, 1, 3), 3)
        request_key = UUID("12345678-1234-4234-8234-123456789012")
        with self.assertRaises(ValueError):
            book_room(*dates, [1, 2], 10000, request_key)
        api.assert_not_called()
        get_room_quotes(*dates)
        quote = {"tier": "Deluxe", "check_in": "2027-01-01", "check_out": "2027-01-03", "guests": 3}
        api.assert_called_once_with("/quotes", quote)
        book_room(*dates, [1, 2], 10000, request_key, confirmed_by_guest=True)
        api.assert_called_with("/bookings", {
            **quote, "versions": [1, 2], "total": 10000, "request_key": str(request_key),
        })
