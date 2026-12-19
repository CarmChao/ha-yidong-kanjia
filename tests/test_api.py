"""Protocol checks with artificial values, no cloud session."""

import unittest
from unittest.mock import Mock, patch

from custom_components.ydkanjia import api


class Protocol(unittest.TestCase):
    def test_reject_other_hosts(self):
        for url in (
            "https://komect.com.example.org",
            "https://login@cdn.komect.com/",
            "http://cdn.komect.com/",
            "https://127.0.0.1/",
        ):
            with self.assertRaises(api.Problem):
                api.check_url(url, {"https"})

    def test_ptz_stop_after_failure(self):
        cam = api.Camera(
            {"baseUrl": "https://demo.komect.com", "mac_id": "mock", "jwtoken": "x"}
        )
        cam.request = Mock(side_effect=[TimeoutError(), None])
        with self.assertRaises(TimeoutError):
            cam.move(2)
        self.assertEqual(
            [c.kwargs["action"] for c in cam.request.call_args_list], ["start", "stop"]
        )

    def test_expiration(self):
        with self.assertRaises(api.Expired):
            api.data({"code": 5000004})

    @patch.object(api, "Client")
    def test_pending(self, client):
        client.return_value.call.return_value = {"code": 202006}
        self.assertIsNone(api.confirm("fake", "pending"))

    @patch.object(api.requests, "get")
    def test_asset_change_rejected(self, get):
        api.asset.cache_clear()
        get.return_value.content = b"unexpected content"
        with self.assertRaises(api.Problem):
            api.asset("main")
