"""A failed first quake text must be retried while the event is still watched."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import alerts  # noqa: E402
import event_tracker as real_tracker  # noqa: E402


def _event(**overrides):
    now = datetime.now(timezone.utc)
    ev = {
        "usgs_id": "us7000test",
        "magnitude": 7.4,
        "place": "Test trench",
        "quake_utc": (now - timedelta(minutes=12)).isoformat(),
        "lat": 44.0,
        "lon": 147.0,
        "tracker": {"forecast": []},
    }
    ev.update(overrides)
    return ev


class QuakeAlertRetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        os.environ["DISCORD_WEBHOOK_URL"] = "https://example.invalid/webhook"
        self.fake_tracker = types.ModuleType("event_tracker")
        self.fake_tracker.run = lambda queue, now=None: []
        self.fake_tracker.TRACK_HOURS = real_tracker.TRACK_HOURS
        self.fake_tracker.headline_places = real_tracker.headline_places
        self._prev_tracker = sys.modules.get("event_tracker")
        sys.modules["event_tracker"] = self.fake_tracker

    def tearDown(self):
        if self._prev_tracker is not None:
            sys.modules["event_tracker"] = self._prev_tracker
        else:
            sys.modules.pop("event_tracker", None)
        os.chdir(self.old_cwd)
        self.tmp.cleanup()
        os.environ.pop("DISCORD_WEBHOOK_URL", None)

    def _sent(self):
        path = Path("alert_state.json")
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8")).get("sent", {})

    def test_failed_send_is_retried_on_later_poll(self):
        queue = {"events": [_event()], "seen_ids": ["us7000test"]}
        with patch.object(alerts, "_send_discord", side_effect=RuntimeError("discord 503")):
            alerts.after_poll(queue, ["us7000test"], [])
        self.assertNotIn("queued:us7000test", self._sent())

        sends = []
        with patch.object(alerts, "_send_discord", side_effect=lambda *a, **k: sends.append("ok") or True):
            alerts.after_poll(queue, [], [])
        self.assertEqual(sends, ["ok"])
        self.assertIn("queued:us7000test", self._sent())

    def test_successful_send_is_not_repeated(self):
        queue = {"events": [_event()], "seen_ids": ["us7000test"]}
        sends = []
        with patch.object(alerts, "_send_discord", side_effect=lambda *a, **k: sends.append("ok") or True):
            alerts.after_poll(queue, ["us7000test"], [])
            alerts.after_poll(queue, [], [])
        self.assertEqual(sends, ["ok"])

    def test_old_event_is_not_retexted_after_state_prune(self):
        old = _event(quake_utc=(datetime.now(timezone.utc) - timedelta(hours=40)).isoformat())
        queue = {"events": [old], "seen_ids": ["us7000test"]}
        sends = []
        with patch.object(alerts, "_send_discord", side_effect=lambda *a, **k: sends.append("ok") or True):
            alerts.after_poll(queue, [], [])
        self.assertEqual(sends, [])
        self.assertEqual(self._sent(), {})

    def test_backfilled_event_is_not_retried(self):
        queue = {"events": [_event(backfilled=True)], "seen_ids": ["us7000test"]}
        sends = []
        with patch.object(alerts, "_send_discord", side_effect=lambda *a, **k: sends.append("ok") or True):
            self.assertFalse(alerts.retry_missing_quake_alerts(queue))
        self.assertEqual(sends, [])

    def test_tracker_failure_does_not_drop_the_quake_text(self):
        queue = {"events": [_event()], "seen_ids": ["us7000test"]}

        def boom(queue, now=None):
            raise RuntimeError("tracker failed")

        self.fake_tracker.run = boom
        sends = []
        with patch.object(alerts, "_send_discord", side_effect=lambda *a, **k: sends.append("ok") or True):
            alerts.after_poll(queue, ["us7000test"], [])
        self.assertEqual(sends, ["ok"])
        self.assertIn("queued:us7000test", self._sent())

    def test_below_alert_magnitude_is_not_texted(self):
        queue = {"events": [_event(magnitude=6.7)], "seen_ids": ["us7000test"]}
        sends = []
        with patch.object(alerts, "_send_discord", side_effect=lambda *a, **k: sends.append("ok") or True):
            alerts.after_poll(queue, ["us7000test"], [])
            alerts.retry_missing_quake_alerts(queue)
        self.assertEqual(sends, [])


if __name__ == "__main__":
    unittest.main()
