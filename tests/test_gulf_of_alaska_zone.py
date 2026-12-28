"""Regression: eastern Gulf of Alaska and Yakutat must be tracked.

Alaska/Aleutian stopped at lon -145. Out-of-zone events are marked seen and
dropped, so a repeat of the 1987 M7.9 Yakutat tsunami never queued, never
texted, and never started the buoy/gauge tracker.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import event_tracker
import tsunami_travel as T
import usgs_listener as U


GULF_SOURCES = (
    ("1987-11-30 M7.9 Yakutat", 58.679, -142.786),
    ("1988-03-06 M7.8 Gulf of Alaska", 56.953, -143.032),
    ("1987-11-17 M6.9 Gulf of Alaska", 58.586, -143.270),
    ("1979-02-28 M7.1 SE of McCarthy", 60.642, -141.593),
    ("2025-12-06 M7.0 Hubbard Glacier", 60.3127, -139.5412),
    ("1972-07-30 M7.6 Sitka", 56.674, -135.918),
    ("1958-07-10 M7.8 Lituya Bay", 58.230, -136.712),
)


class GulfOfAlaskaZoneTests(unittest.TestCase):
    def test_gulf_of_alaska_sources_match_zone(self):
        for name, lat, lon in GULF_SOURCES:
            with self.subTest(name):
                zones = [z["name"] for z in U.in_pacific_zone(lat, lon)]
                self.assertIn("Alaska/Aleutian", zones)

    def test_kodiak_still_alaska(self):
        zones = [z["name"] for z in U.in_pacific_zone(57.0, -152.0)]
        self.assertEqual(zones, ["Alaska/Aleutian"])

    def test_prince_william_sound_still_alaska(self):
        zones = [z["name"] for z in U.in_pacific_zone(60.5, -147.0)]
        self.assertEqual(zones, ["Alaska/Aleutian"])

    def test_old_minus_145_edge_still_alaska(self):
        zones = [z["name"] for z in U.in_pacific_zone(57.0, -145.0)]
        self.assertEqual(zones, ["Alaska/Aleutian"])

    def test_cascadia_stays_cascadia(self):
        zones = [z["name"] for z in U.in_pacific_zone(48.0, -125.0)]
        self.assertEqual(zones, ["Cascadia/BC"])

    def test_denali_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(63.514, -147.453), [])

    def test_east_pacific_rise_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(-56.00, -122.30), [])

    def test_depth_grid_covers_gulf_sources(self):
        grid = T._grid()
        for name, lat, lon in GULF_SOURCES:
            with self.subTest(name):
                self.assertIsNotNone(T._nearest_ocean(grid, lat, lon, 400.0))

    def test_gulf_sources_forecast_all_places(self):
        for name, lat, lon in GULF_SOURCES:
            with self.subTest(name):
                _tt, rows = T.forecast(lat, lon, "2026-12-28T00:00:00+00:00")
                known = [r for r in rows if r.get("arrival_h") is not None]
                self.assertEqual(len(known), 29)
                hilo = next(r for r in rows if r["name"] == "Hilo")
                self.assertGreater(hilo["arrival_h"], 4.0)
                self.assertLess(hilo["arrival_h"], 8.0)

    @patch.object(U, "fetch_focal_mechanism", return_value={
        "rake_deg": 90.0,
        "fault_type": "thrust",
        "rake_score": 1.0,
        "product_type": "moment-tensor",
        "source": "us",
        "available": True,
    })
    def test_assess_event_queues_1987_yakutat_m79(self, _mock_fm):
        feature = {
            "id": "usp0003aq8",
            "properties": {
                "mag": 7.9,
                "place": "200 km WSW of Yakutat, Alaska",
                "type": "earthquake",
                "time": 565298599590,
            },
            "geometry": {"coordinates": [-142.786, 58.679, 10]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Alaska/Aleutian", candidate["zones"])
        self.assertEqual(candidate["magnitude"], 7.9)

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_assess_event_queues_2025_hubbard_m70(self, _mock_fm):
        feature = {
            "id": "us6000rsy1",
            "properties": {
                "mag": 7.0,
                "place": "2025 Hubbard Glacier Earthquake",
                "type": "earthquake",
                "time": 1765053709288,
            },
            "geometry": {"coordinates": [-139.5412, 60.3127, 10.317]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Alaska/Aleutian", candidate["zones"])

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_deep_yakutat_event_still_skipped(self, _mock_fm):
        feature = {
            "id": "deep-yakutat",
            "properties": {
                "mag": 7.9,
                "place": "200 km WSW of Yakutat, Alaska",
                "type": "earthquake",
                "time": 565298599590,
            },
            "geometry": {"coordinates": [-142.786, 58.679, 150]},
        }
        self.assertIsNone(U.assess_event(feature))

    @patch.object(U, "_activate_fast_poll")
    @patch.object(U, "fetch_feed")
    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_check_feed_queues_live_yakutat_quake(self, _mock_fm, mock_feed, _mock_fp):
        now = datetime.now(timezone.utc)
        mock_feed.return_value = [{
            "id": "test-yakutat-live",
            "properties": {
                "mag": 7.9,
                "place": "200 km WSW of Yakutat, Alaska",
                "type": "earthquake",
                "time": int(now.timestamp() * 1000),
            },
            "geometry": {"coordinates": [-142.786, 58.679, 10]},
        }]
        queue = {"events": [], "seen_ids": []}
        new_count, _near = U.check_feed(queue)
        self.assertEqual(new_count, 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "test-yakutat-live")
        self.assertIn("Alaska/Aleutian", queue["events"][0]["zones"])

    def test_tracker_builds_yakutat_forecast(self):
        ev = {
            "usgs_id": "test-yakutat-1987",
            "lat": 58.679,
            "lon": -142.786,
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            "magnitude": 7.9,
            "place": "200 km WSW of Yakutat, Alaska",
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
        iso = event_tracker.REPORTS / "test-yakutat-1987.iso.json"
        if iso.exists():
            iso.unlink()


if __name__ == "__main__":
    unittest.main()
