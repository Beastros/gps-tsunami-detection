"""Sumatra/Andaman epicentres must get a travel-time forecast.

The listener queues shallow quakes in lon 90-110. The old depth grid started
at 110E, so TravelTimes.from_quake raised and the buoy/gauge tracker never ran.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import event_tracker
import tsunami_travel as T
import usgs_listener as U


# USGS epicentres that sit inside Sumatra/Andaman and west of the old 110E grid.
SUMATRA_SOURCES = (
    ("2004-12-26 M9.1", 3.295, 95.982),
    ("2005-03-28 Nias", 2.085, 97.108),
    ("2023-04-24 Teluk Dalam", -0.8082, 98.5112),
    ("2007-09-12 Bengkulu", -4.438, 101.367),
)


class SumatraTravelTests(unittest.TestCase):
    def test_depth_grid_covers_sumatra_zone(self):
        grid = T._grid()
        self.assertLessEqual(float(grid["lon"][0]), 90.0)
        self.assertGreaterEqual(float(grid["lon"][-1]), 110.0)

    def test_sumatra_sources_are_inside_listener_zone(self):
        for name, lat, lon in SUMATRA_SOURCES:
            with self.subTest(name):
                zones = [z["name"] for z in U.in_pacific_zone(lat, lon)]
                self.assertIn("Sumatra/Andaman", zones)

    def test_sumatra_sources_have_ocean_and_forecast_arrivals(self):
        grid = T._grid()
        for name, lat, lon in SUMATRA_SOURCES:
            with self.subTest(name):
                self.assertIsNotNone(T._nearest_ocean(grid, lat, lon, 400.0))
                _tt, rows = T.forecast(lat, lon, "2026-12-25T00:00:00+00:00")
                known = [r for r in rows if r.get("arrival_h") is not None]
                self.assertGreaterEqual(len(known), 20)
                guam = next(r for r in rows if r["name"] == "Guam")
                self.assertIsNotNone(guam["arrival_h"])
                self.assertGreater(guam["arrival_h"], 6.0)
                self.assertLess(guam["arrival_h"], 16.0)

    def test_pacific_forecast_still_works_east_of_110(self):
        _tt, rows = T.forecast(44.03, 147.61, "2026-12-18T12:54:45+00:00")
        known = {r["name"]: r["arrival_h"] for r in rows if r.get("arrival_h") is not None}
        self.assertIn("Adak", known)
        self.assertAlmostEqual(known["Adak"], 3.8, places=1)

    def test_tracker_builds_sumatra_forecast_instead_of_failing(self):
        ev = {
            "usgs_id": "test-sumatra-2004",
            "lat": 3.295,
            "lon": 95.982,
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            "magnitude": 9.1,
            "place": "off the west coast of northern Sumatra",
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
        self.assertGreaterEqual(len(known), 20)
        self.assertEqual(tracker.get("stage"), "quake")
        self.assertTrue((tracker.get("dart") or {}).get("buoys"))


if __name__ == "__main__":
    unittest.main()
