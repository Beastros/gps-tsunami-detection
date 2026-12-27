"""Regression: Puysegur west of 165E and Macquarie Ridge must be tracked.

The New Zealand box started at lon 165 and lat -50. Out-of-zone events are
marked seen and dropped, so a repeat of the 2004 M8.1 Macquarie or 2007
Auckland Islands tsunamis never queued and never texted.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import event_tracker
import tsunami_travel as T
import usgs_listener as U


MACQUARIE_SOURCES = (
    ("2004-12-23 M8.1 Macquarie", -49.312, 161.345),
    ("2007-09-30 M7.4 Auckland Islands", -49.271, 164.115),
    ("2004-11-22 M7.1 Puysegur", -46.676, 164.721),
    ("2017-07-11 M6.6 Auckland Islands", -49.4837, 164.0157),
    ("2025-07-28 M7.0 Macquarie", -57.605, 157.0388),
    ("2008-04-12 M7.1 Macquarie", -55.664, 158.453),
)


class MacquarieZoneTests(unittest.TestCase):
    def test_macquarie_and_west_puysegur_match_zone(self):
        for name, lat, lon in MACQUARIE_SOURCES:
            with self.subTest(name):
                zones = [z["name"] for z in U.in_pacific_zone(lat, lon)]
                self.assertIn("New Zealand", zones)

    def test_kaikoura_still_new_zealand(self):
        zones = [z["name"] for z in U.in_pacific_zone(-42.7373, 173.054)]
        self.assertEqual(zones, ["New Zealand"])

    def test_puysegur_2025_still_new_zealand(self):
        zones = [z["name"] for z in U.in_pacific_zone(-46.7305, 165.8632)]
        self.assertEqual(zones, ["New Zealand"])

    def test_dusky_sound_still_new_zealand(self):
        zones = [z["name"] for z in U.in_pacific_zone(-45.762, 166.562)]
        self.assertEqual(zones, ["New Zealand"])

    def test_kermadec_stays_tonga(self):
        zones = [z["name"] for z in U.in_pacific_zone(-29.74, -177.267)]
        self.assertEqual(zones, ["Tonga/Kermadec"])

    def test_east_pacific_rise_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(-56.00, -122.30), [])

    def test_depth_grid_covers_macquarie_sources(self):
        grid = T._grid()
        for name, lat, lon in MACQUARIE_SOURCES:
            with self.subTest(name):
                self.assertIsNotNone(T._nearest_ocean(grid, lat, lon, 400.0))

    def test_macquarie_sources_forecast_all_places(self):
        for name, lat, lon in MACQUARIE_SOURCES:
            with self.subTest(name):
                _tt, rows = T.forecast(lat, lon, "2026-12-27T00:00:00+00:00")
                known = [r for r in rows if r.get("arrival_h") is not None]
                self.assertEqual(len(known), 29)
                hilo = next(r for r in rows if r["name"] == "Hilo")
                self.assertGreater(hilo["arrival_h"], 10.0)
                self.assertLess(hilo["arrival_h"], 16.0)

    @patch.object(U, "fetch_focal_mechanism", return_value={
        "rake_deg": 180.0,
        "fault_type": "strike-slip",
        "rake_score": 0.0,
        "product_type": "moment-tensor",
        "source": "us",
        "available": True,
    })
    def test_assess_event_queues_2004_macquarie_m81(self, _mock_fm):
        feature = {
            "id": "usp000db93",
            "properties": {
                "mag": 8.1,
                "place": "2004 Tasman Sea Earthquake",
                "type": "earthquake",
                "time": 1103813944410,
            },
            "geometry": {"coordinates": [161.345, -49.312, 10]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("New Zealand", candidate["zones"])
        self.assertEqual(candidate["magnitude"], 8.1)

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_assess_event_queues_2007_auckland_islands(self, _mock_fm):
        feature = {
            "id": "usp000fpgq",
            "properties": {
                "mag": 7.4,
                "place": "Auckland Islands, New Zealand region",
                "type": "earthquake",
                "time": 1191129814070,
            },
            "geometry": {"coordinates": [164.115, -49.271, 10]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("New Zealand", candidate["zones"])

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_deep_macquarie_event_still_skipped(self, _mock_fm):
        feature = {
            "id": "deep-macquarie",
            "properties": {
                "mag": 7.0,
                "place": "Macquarie Island region",
                "type": "earthquake",
                "time": 1753740635109,
            },
            "geometry": {"coordinates": [157.0388, -57.605, 150]},
        }
        self.assertIsNone(U.assess_event(feature))

    @patch.object(U, "_activate_fast_poll")
    @patch.object(U, "fetch_feed")
    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_check_feed_queues_live_macquarie_quake(self, _mock_fm, mock_feed, _mock_fp):
        now = datetime.now(timezone.utc)
        mock_feed.return_value = [{
            "id": "test-macquarie-live",
            "properties": {
                "mag": 8.1,
                "place": "Macquarie Island region",
                "type": "earthquake",
                "time": int(now.timestamp() * 1000),
            },
            "geometry": {"coordinates": [161.345, -49.312, 10]},
        }]
        queue = {"events": [], "seen_ids": []}
        new_count, _near = U.check_feed(queue)
        self.assertEqual(new_count, 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "test-macquarie-live")
        self.assertIn("New Zealand", queue["events"][0]["zones"])

    def test_tracker_builds_macquarie_forecast(self):
        ev = {
            "usgs_id": "test-macquarie-2004",
            "lat": -49.312,
            "lon": 161.345,
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            "magnitude": 8.1,
            "place": "2004 Tasman Sea Earthquake",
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
        iso = event_tracker.REPORTS / "test-macquarie-2004.iso.json"
        if iso.exists():
            iso.unlink()


if __name__ == "__main__":
    unittest.main()
