"""Regression: Hawaiian Islands earthquakes must be tracked.

No Pacific zone covered the main Hawaiian Islands. Out-of-zone events are
marked seen and dropped, so a repeat of the 1975 M7.7 Kalapana earthquake
never queued, never texted, and never started the buoy/gauge tracker.
Hilo, Honolulu, Kahului and Nawiliwili are forecast places and sat outside
every tracking box.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import event_tracker
import tsunami_travel as T
import usgs_listener as U


HAWAII_SOURCES = (
    ("1975-11-29 M7.7 Kalapana", 19.333, -155.0015),
    ("2018-05-04 M6.9 Leilani Estates", 19.3181667, -154.9996667),
    ("Hilo forecast place", 19.73, -155.06),
    ("Honolulu forecast place", 21.307, -157.867),
    ("Kahului forecast place", 20.895, -156.477),
    ("Nawiliwili forecast place", 21.954, -159.356),
)


class HawaiiZoneTests(unittest.TestCase):
    def test_hawaii_sources_match_zone(self):
        for name, lat, lon in HAWAII_SOURCES:
            with self.subTest(name):
                zones = [z["name"] for z in U.in_pacific_zone(lat, lon)]
                self.assertIn("Hawaii", zones)

    def test_japan_kuril_unchanged(self):
        zones = [z["name"] for z in U.in_pacific_zone(38.3, 142.4)]
        self.assertEqual(zones, ["Japan/Kuril"])

    def test_tonga_unchanged(self):
        zones = [z["name"] for z in U.in_pacific_zone(-21.2, -175.1)]
        self.assertEqual(zones, ["Tonga/Kermadec"])

    def test_midway_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(28.212, -177.36), [])

    def test_johnston_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(16.75, -169.52), [])

    def test_southern_california_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(34.05, -118.25), [])

    def test_depth_grid_covers_hawaii_sources(self):
        grid = T._grid()
        for name, lat, lon in HAWAII_SOURCES:
            with self.subTest(name):
                self.assertIsNotNone(T._nearest_ocean(grid, lat, lon, 400.0))

    def test_hawaii_sources_forecast_all_places(self):
        for name, lat, lon in HAWAII_SOURCES:
            with self.subTest(name):
                _tt, rows = T.forecast(lat, lon, "2026-12-30T00:00:00+00:00")
                known = [r for r in rows if r.get("arrival_h") is not None]
                self.assertEqual(len(known), 29)
                hilo = next(r for r in rows if r["name"] == "Hilo")
                self.assertGreaterEqual(hilo["arrival_h"], 0.0)
                self.assertLess(hilo["arrival_h"], 2.0)

    @patch.object(U, "fetch_focal_mechanism", return_value={
        "rake_deg": -90.0,
        "fault_type": "normal",
        "rake_score": 0.4,
        "product_type": "focal-mechanism",
        "source": "hv",
        "available": True,
    })
    def test_assess_event_queues_1975_kalapana_m77(self, _mock_fm):
        feature = {
            "id": "hv19755025",
            "properties": {
                "mag": 7.7,
                "place": "17 km SSW of Leilani Estates, Hawaii",
                "type": "earthquake",
                "time": 186504460100,
            },
            "geometry": {"coordinates": [-155.0015, 19.333, 8.636]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Hawaii", candidate["zones"])
        self.assertEqual(candidate["magnitude"], 7.7)
        self.assertEqual(candidate["primary_anchor"], "mkea")

    @patch.object(U, "fetch_focal_mechanism", return_value={
        "rake_deg": 114.3,
        "fault_type": "thrust",
        "rake_score": 0.91,
        "product_type": "moment-tensor",
        "source": "us",
        "available": True,
    })
    def test_assess_event_queues_2018_m69(self, _mock_fm):
        feature = {
            "id": "hv70116556",
            "properties": {
                "mag": 6.9,
                "place": "18 km SSW of Leilani Estates, Hawaii",
                "type": "earthquake",
                "time": 1525473174650,
            },
            "geometry": {"coordinates": [-154.9996667, 19.3181667, 5.81]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Hawaii", candidate["zones"])

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_deep_hawaii_event_still_skipped(self, _mock_fm):
        feature = {
            "id": "deep-hawaii",
            "properties": {
                "mag": 7.7,
                "place": "17 km SSW of Leilani Estates, Hawaii",
                "type": "earthquake",
                "time": 186504460100,
            },
            "geometry": {"coordinates": [-155.0015, 19.333, 150]},
        }
        self.assertIsNone(U.assess_event(feature))

    @patch.object(U, "_activate_fast_poll")
    @patch.object(U, "fetch_feed")
    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_check_feed_queues_live_hawaii_quake(self, _mock_fm, mock_feed, _mock_fp):
        now = datetime.now(timezone.utc)
        mock_feed.return_value = [{
            "id": "test-hawaii-live",
            "properties": {
                "mag": 7.7,
                "place": "17 km SSW of Leilani Estates, Hawaii",
                "type": "earthquake",
                "time": int(now.timestamp() * 1000),
            },
            "geometry": {"coordinates": [-155.0015, 19.333, 8.636]},
        }]
        queue = {"events": [], "seen_ids": []}
        new_count, _near = U.check_feed(queue)
        self.assertEqual(new_count, 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "test-hawaii-live")
        self.assertIn("Hawaii", queue["events"][0]["zones"])

    def test_tracker_builds_hawaii_forecast(self):
        ev = {
            "usgs_id": "test-hawaii-1975",
            "lat": 19.333,
            "lon": -155.0015,
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            "magnitude": 7.7,
            "place": "17 km SSW of Leilani Estates, Hawaii",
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
        iso = event_tracker.REPORTS / "test-hawaii-1975.iso.json"
        if iso.exists():
            iso.unlink()


if __name__ == "__main__":
    unittest.main()
