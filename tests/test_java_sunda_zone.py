"""Regression: Java Trench / Sunda Strait / west Bali must be tracked.

Sumatra/Andaman stops at lat -5. New Guinea/Molucca starts at lon 125.
Out-of-zone events are marked seen and dropped, so a repeat of the 1994
or 2006 Java tsunamis never queued and never texted.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import event_tracker
import tsunami_travel as T
import usgs_listener as U


JAVA_SOURCES = (
    ("1994-06-02 M7.8", -10.477, 112.835),
    ("2006-07-17 Pangandaran", -9.284, 107.419),
    ("2009-09-02 Banjar", -7.782, 107.297),
    ("2019 Labuan", -7.2822, 104.7907),
    ("Bali west of 116E", -8.4, 115.2),
)


class JavaSundaZoneTests(unittest.TestCase):
    def test_java_sources_match_zone(self):
        for name, lat, lon in JAVA_SOURCES:
            with self.subTest(name):
                zones = [z["name"] for z in U.in_pacific_zone(lat, lon)]
                self.assertIn("Java/Sunda", zones)

    def test_sumatra_stays_on_sumatra_zone(self):
        zones = [z["name"] for z in U.in_pacific_zone(3.295, 95.982)]
        self.assertEqual(zones, ["Sumatra/Andaman"])

    def test_ende_stays_outside_this_box(self):
        # Sulawesi/Flores/Banda is a separate hole east of 116E.
        self.assertEqual(U.in_pacific_zone(-8.3358, 121.3446), [])

    def test_lombok_east_of_116_stays_outside_this_box(self):
        self.assertEqual(U.in_pacific_zone(-8.2581, 116.4375), [])

    def test_depth_grid_covers_java_sources_west_of_110(self):
        grid = T._grid()
        self.assertLessEqual(float(grid["lon"][0]), 100.0)
        for name, lat, lon in JAVA_SOURCES:
            with self.subTest(name):
                self.assertIsNotNone(T._nearest_ocean(grid, lat, lon, 400.0))

    def test_java_sources_forecast_all_places(self):
        for name, lat, lon in JAVA_SOURCES:
            with self.subTest(name):
                _tt, rows = T.forecast(lat, lon, "2026-12-26T00:00:00+00:00")
                known = [r for r in rows if r.get("arrival_h") is not None]
                self.assertEqual(len(known), 29)
                guam = next(r for r in rows if r["name"] == "Guam")
                self.assertGreater(guam["arrival_h"], 5.0)
                self.assertLess(guam["arrival_h"], 12.0)

    def test_pacific_forecast_east_of_110_unchanged(self):
        _tt, rows = T.forecast(44.03, 147.61, "2026-12-18T12:54:45+00:00")
        known = {r["name"]: r["arrival_h"] for r in rows if r.get("arrival_h") is not None}
        self.assertAlmostEqual(known["Adak"], 3.8, places=1)

    @patch.object(U, "fetch_focal_mechanism", return_value={
        "rake_deg": 90.0,
        "fault_type": "thrust",
        "rake_score": 1.0,
        "product_type": "moment-tensor",
        "source": "us",
        "available": True,
    })
    def test_assess_event_queues_2006_pangandaran(self, _mock_fm):
        feature = {
            "id": "usp000ensm",
            "properties": {
                "mag": 7.7,
                "place": "226 km SSW of Singaparna, Indonesia",
                "type": "earthquake",
                "time": 1153124366680,
            },
            "geometry": {"coordinates": [107.419, -9.284, 20]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Java/Sunda", candidate["zones"])
        self.assertEqual(candidate["magnitude"], 7.7)

    @patch.object(U, "fetch_focal_mechanism", return_value={
        "rake_deg": 90.0,
        "fault_type": "thrust",
        "rake_score": 1.0,
        "product_type": "moment-tensor",
        "source": "us",
        "available": True,
    })
    def test_assess_event_queues_1994_java(self, _mock_fm):
        feature = {
            "id": "usp0006djk",
            "properties": {
                "mag": 7.8,
                "place": "249 km SSW of Kencong, Indonesia",
                "type": "earthquake",
                "time": 770581054020,
            },
            "geometry": {"coordinates": [112.835, -10.477, 18.4]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Java/Sunda", candidate["zones"])

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_deep_java_event_still_skipped(self, _mock_fm):
        feature = {
            "id": "us6000k49j",
            "properties": {
                "mag": 7.0,
                "place": "Java, Indonesia",
                "type": "earthquake",
                "time": 1681466145220,
            },
            "geometry": {"coordinates": [112.0478, -6.0413, 597]},
        }
        self.assertIsNone(U.assess_event(feature))

    @patch.object(U, "fetch_feed")
    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_check_feed_queues_live_java_quake(self, _mock_fm, mock_feed):
        now = datetime.now(timezone.utc)
        mock_feed.return_value = [{
            "id": "test-java-live",
            "properties": {
                "mag": 7.7,
                "place": "south of Java, Indonesia",
                "type": "earthquake",
                "time": int(now.timestamp() * 1000),
            },
            "geometry": {"coordinates": [107.419, -9.284, 20]},
        }]
        queue = {"events": [], "seen_ids": []}
        new_count, _near = U.check_feed(queue)
        self.assertEqual(new_count, 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "test-java-live")
        self.assertIn("Java/Sunda", queue["events"][0]["zones"])

    def test_tracker_builds_pangandaran_forecast(self):
        ev = {
            "usgs_id": "test-pangandaran-2006",
            "lat": -9.284,
            "lon": 107.419,
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            "magnitude": 7.7,
            "place": "226 km SSW of Singaparna, Indonesia",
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


if __name__ == "__main__":
    unittest.main()
