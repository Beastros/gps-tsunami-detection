"""USGS often publishes M6.8-6.9 first and M7+ minutes later.

The listener used to freeze the first magnitude in seen_ids, so the M7 quake
text never went out. Real cases:
  2022-07-27 Abra us6000i5rd: PT M6.8 at 00:54Z, US M7.1 at 00:57Z
  2024-08-08 Hyuganada us6000nith: PT/AT M6.9 at 07:54Z, US M7.1 at 07:57Z
"""
from __future__ import annotations

import copy
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import sys
import types

import alerts
import usgs_listener as U

# after_poll imports event_tracker, which needs scikit-fmm. Stub it for unit tests.
if "event_tracker" not in sys.modules:
    _et = types.ModuleType("event_tracker")
    _et.run = lambda queue: []
    sys.modules["event_tracker"] = _et


def _feat(eid, mag, *, minutes_ago=12, lat=17.5207, lon=120.8181, depth=33.7,
          place="11 km NE of Bantay, Philippines"):
    now = datetime.now(timezone.utc)
    return {
        "id": eid,
        "properties": {
            "mag": mag,
            "place": place,
            "type": "earthquake",
            "time": int((now - timedelta(minutes=minutes_ago)).timestamp() * 1000),
        },
        "geometry": {"coordinates": [lon, lat, depth]},
    }


def _thrust(_eid):
    return {"available": True, "fault_type": "thrust", "rake_deg": 90.0,
            "rake_score": 1.0, "product_type": "moment-tensor"}


def _strike_slip(_eid):
    return {"available": True, "fault_type": "strike-slip", "rake_deg": 5.0,
            "rake_score": 0.01, "product_type": "moment-tensor"}


class MagnitudeUpgradeTests(unittest.TestCase):
    def _check(self, queue, feat, focal=_thrust):
        with patch.object(U, "fetch_feed", return_value=[feat]), \
             patch.object(U, "fetch_focal_mechanism", side_effect=focal), \
             patch.object(U, "_activate_fast_poll"):
            return U.check_feed(queue)

    def test_queued_m68_upgraded_to_m71_updates_and_alerts(self):
        queue = {"events": [], "seen_ids": []}
        new, _, alert_ids = self._check(queue, _feat("us6000i5rd", 6.8))
        self.assertEqual(new, 1)
        self.assertEqual(queue["events"][0]["magnitude"], 6.8)
        self.assertEqual(alert_ids, [])

        new, _, alert_ids = self._check(queue, _feat("us6000i5rd", 7.1))
        self.assertEqual(new, 0)
        self.assertEqual(len(queue["events"]), 1)
        self.assertEqual(queue["events"][0]["magnitude"], 7.1)
        self.assertEqual(alert_ids, ["us6000i5rd"])

        new, _, alert_ids = self._check(queue, _feat("us6000i5rd", 7.1))
        self.assertEqual(alert_ids, [])
        self.assertEqual(len(queue["events"]), 1)

    def test_skipped_m68_strike_slip_upgraded_to_m71_is_queued(self):
        queue = {"events": [], "seen_ids": []}
        new, near, alert_ids = self._check(queue, _feat("us6000i5rd", 6.8), focal=_strike_slip)
        self.assertEqual(new, 0)
        self.assertEqual(queue["events"], [])
        self.assertIn("us6000i5rd", queue["seen_ids"])
        self.assertTrue(near)

        new, _, alert_ids = self._check(queue, _feat("us6000i5rd", 7.1), focal=_strike_slip)
        self.assertEqual(new, 1)
        self.assertEqual(queue["events"][0]["magnitude"], 7.1)
        self.assertEqual(alert_ids, ["us6000i5rd"])

    def test_first_sight_m71_still_alerts_once(self):
        queue = {"events": [], "seen_ids": []}
        new, _, alert_ids = self._check(queue, _feat("us6000nith", 7.1,
                                                     lat=31.7599, lon=131.5021, depth=24,
                                                     place="Hyuganada Sea, Japan"))
        self.assertEqual(new, 1)
        self.assertEqual(alert_ids, ["us6000nith"])
        new, _, alert_ids = self._check(queue, _feat("us6000nith", 7.1,
                                                     lat=31.7599, lon=131.5021, depth=24,
                                                     place="Hyuganada Sea, Japan"))
        self.assertEqual(new, 0)
        self.assertEqual(alert_ids, [])

    def test_young_m64_is_not_frozen_before_upgrade(self):
        queue = {"events": [], "seen_ids": []}
        new, _, alert_ids = self._check(queue, _feat("young64", 6.4, minutes_ago=20))
        self.assertEqual(new, 0)
        self.assertNotIn("young64", queue["seen_ids"])
        new, _, alert_ids = self._check(queue, _feat("young64", 7.2, minutes_ago=20))
        self.assertEqual(new, 1)
        self.assertEqual(alert_ids, ["young64"])


class QuakeAlertDispatchTests(unittest.TestCase):
    def test_after_poll_texts_live_m7_even_when_not_in_new_ids(self):
        ev = {
            "usgs_id": "us6000i5rd",
            "magnitude": 7.1,
            "place": "Abra",
            "quake_utc": datetime.now(timezone.utc).isoformat(),
            "lat": 17.52, "lon": 120.82,
        }
        queue = {"events": [ev], "seen_ids": ["us6000i5rd"]}
        sent = []

        def fake_once(key, fn, *args):
            sent.append(key)
            return {"discord": True}

        with patch.object(alerts, "once", side_effect=fake_once), \
             patch.object(alerts, "dispatch"), \
             patch("event_tracker.run", return_value=[]):
            alerts.after_poll(queue, [], [])
        self.assertEqual(sent, ["queued:us6000i5rd"])

    def test_after_poll_does_not_retext_events_older_than_30h(self):
        ev = {
            "usgs_id": "us7000u727",
            "magnitude": 7.1,
            "place": "Shikotan",
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=40)).isoformat(),
        }
        queue = {"events": [ev], "seen_ids": ["us7000u727"]}
        sent = []

        def fake_once(key, fn, *args):
            sent.append(key)
            return {"discord": True}

        with patch.object(alerts, "once", side_effect=fake_once), \
             patch.object(alerts, "dispatch"), \
             patch("event_tracker.run", return_value=[]):
            alerts.after_poll(queue, [], [])
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
