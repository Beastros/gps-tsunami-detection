"""Regression: Southern California offshore earthquakes must be tracked.

Mexico ends at lat 32 and Cascadia starts at lat 40, so the 1927 Lompoc
source matches no Pacific zone. Out-of-zone events are marked seen and
dropped: no queue, no M7+ text, no tracker. Port San Luis is a forecast
place on that coast. The box stays offshore so inland California M6.5+
quakes are not treated as tsunami sources.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import event_tracker
import tsunami_travel as T
import usgs_listener as U


LOMPOC_SOURCES = (
    ("1927 Lompoc USGS", 34.68, -120.705),
    ("1927 Lompoc NCEI", 34.813, -120.774),
    ("1925 Santa Barbara", 34.3, -119.8),
    ("Port San Luis forecast place", 35.169, -120.754),
)


class SouthernCaliforniaZoneTests(unittest.TestCase):
    def test_lompoc_sources_match_zone(self):
        for name, lat, lon in LOMPOC_SOURCES:
            with self.subTest(name):
                zones = [z["name"] for z in U.in_pacific_zone(lat, lon)]
                self.assertIn("Southern California", zones)

    def test_cascadia_unchanged(self):
        zones = [z["name"] for z in U.in_pacific_zone(40.4, -124.4)]
        self.assertEqual(zones, ["Cascadia/BC"])

    def test_mexico_unchanged(self):
        zones = [z["name"] for z in U.in_pacific_zone(24.5, -112.0)]
        self.assertEqual(zones, ["Mexico"])

    def test_inland_california_stays_outside(self):
        for name, lat, lon in (
            ("Parkfield", 35.75, -120.25),
            ("Coalinga", 36.232, -120.312),
            ("Loma Prieta", 37.036, -121.880),
            ("Kern County", 34.958, -118.998),
            ("Northridge", 34.213, -118.537),
            ("Los Angeles", 34.05, -118.25),
            ("San Diego", 32.715, -117.174),
        ):
            with self.subTest(name):
                self.assertEqual(U.in_pacific_zone(lat, lon), [])

    def test_depth_grid_covers_lompoc_sources(self):
        grid = T._grid()
        for name, lat, lon in LOMPOC_SOURCES:
            with self.subTest(name):
                self.assertIsNotNone(T._nearest_ocean(grid, lat, lon, 400.0))

    def test_lompoc_forecasts_all_places(self):
        for name, lat, lon in LOMPOC_SOURCES:
            with self.subTest(name):
                _tt, rows = T.forecast(lat, lon, "1927-11-04T13:50:43+00:00")
                known = [r for r in rows if r.get("arrival_h") is not None]
                self.assertEqual(len(known), 29)
                psl = next(r for r in rows if r["name"] == "Port San Luis")
                self.assertGreaterEqual(psl["arrival_h"], 0.0)
                self.assertLess(psl["arrival_h"], 2.0)

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_assess_event_queues_1927_lompoc(self, _mock_fm):
        feature = {
            "id": "iscgem909604",
            "properties": {
                "mag": 6.9,
                "place": "The 1927 Lompoc, California Earthquake",
                "type": "earthquake",
                "time": -1330423736590,
            },
            "geometry": {"coordinates": [-120.705, 34.68, 10]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Southern California", candidate["zones"])
        self.assertEqual(candidate["magnitude"], 6.9)

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_assess_event_queues_live_m73(self, _mock_fm):
        feature = {
            "id": "test-lompoc-m73",
            "properties": {
                "mag": 7.3,
                "place": "offshore Lompoc, California",
                "type": "earthquake",
                "time": int(datetime.now(timezone.utc).timestamp() * 1000),
            },
            "geometry": {"coordinates": [-120.774, 34.813, 10]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Southern California", candidate["zones"])

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_deep_lompoc_event_still_skipped(self, _mock_fm):
        feature = {
            "id": "deep-lompoc",
            "properties": {
                "mag": 7.3,
                "place": "offshore Lompoc, California",
                "type": "earthquake",
                "time": int(datetime.now(timezone.utc).timestamp() * 1000),
            },
            "geometry": {"coordinates": [-120.705, 34.68, 150]},
        }
        self.assertIsNone(U.assess_event(feature))

    @patch.object(U, "_activate_fast_poll")
    @patch.object(U, "fetch_feed")
    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_check_feed_queues_live_lompoc_quake(self, _mock_fm, mock_feed, _mock_fp):
        now = datetime.now(timezone.utc)
        mock_feed.return_value = [{
            "id": "test-lompoc-live",
            "properties": {
                "mag": 7.3,
                "place": "offshore Lompoc, California",
                "type": "earthquake",
                "time": int(now.timestamp() * 1000),
            },
            "geometry": {"coordinates": [-120.705, 34.68, 10]},
        }]
        queue = {"events": [], "seen_ids": []}
        new_count, _near = U.check_feed(queue)
        self.assertEqual(new_count, 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "test-lompoc-live")
        self.assertIn("Southern California", queue["events"][0]["zones"])

    def test_tracker_builds_lompoc_forecast(self):
        ev = {
            "usgs_id": "test-lompoc-1927",
            "lat": 34.68,
            "lon": -120.705,
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            "magnitude": 7.3,
            "place": "offshore Lompoc, California",
        }
        due = event_tracker.update(
            ev,
            dart_fetch=lambda *a, **k: [],
            gauge_fetch=lambda *a, **k: [],
        )
        self.assertEqual(due, [])
        tracker = ev.get("tracker") or {}
        forecast = tracker.get("forecast") or []
        known = [r for r in forecast if r.get("arrival_h") is not None]
        self.assertEqual(len(known), 29)
        self.assertEqual(tracker.get("stage"), "quake")
        iso = event_tracker.REPORTS / "test-lompoc-1927.iso.json"
        if iso.exists():
            iso.unlink()


if __name__ == "__main__":
    unittest.main()
