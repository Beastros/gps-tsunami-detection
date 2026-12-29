"""Regression: Samoa, Wallis and American Samoa must be tracked.

Tonga/Kermadec stopped at lat -15 and lon -172. Out-of-zone events are marked
seen and dropped, so a repeat of the 1981 M7.7 Samoa tsunami never queued,
never texted, and never started the buoy/gauge tracker. Pago Pago is a
forecast place and sat outside the same box.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import event_tracker
import tsunami_travel as T
import usgs_listener as U


SAMOA_SOURCES = (
    ("1981-09-01 M7.7 Samoa Islands", -14.960, -173.085),
    ("1917-06-26 M8.0 Samoa-Tonga USGS", -14.996, -173.270),
    ("2014 M6.7 Wallis and Futuna", -14.983, -175.510),
    ("Pago Pago forecast place", -14.28, -170.69),
    ("Apia, Samoa", -13.83, -171.76),
    ("Wallis", -13.28, -176.18),
)


class SamoaTongaZoneTests(unittest.TestCase):
    def test_samoa_sources_match_zone(self):
        for name, lat, lon in SAMOA_SOURCES:
            with self.subTest(name):
                zones = [z["name"] for z in U.in_pacific_zone(lat, lon)]
                self.assertIn("Tonga/Kermadec", zones)

    def test_2009_samoa_still_tonga(self):
        zones = [z["name"] for z in U.in_pacific_zone(-15.489, -172.095)]
        self.assertEqual(zones, ["Tonga/Kermadec"])

    def test_old_minus_15_edge_still_tonga(self):
        zones = [z["name"] for z in U.in_pacific_zone(-15.0, -173.0)]
        self.assertEqual(zones, ["Tonga/Kermadec"])

    def test_kermadec_still_tonga(self):
        zones = [z["name"] for z in U.in_pacific_zone(-29.2, -177.0)]
        self.assertEqual(zones, ["Tonga/Kermadec"])

    def test_vanuatu_stays_vanuatu(self):
        zones = [z["name"] for z in U.in_pacific_zone(-17.7, 168.3)]
        self.assertEqual(zones, ["Vanuatu/Solomon"])

    def test_tokelau_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(-8.5, -171.2), [])

    def test_cook_islands_stay_outside(self):
        self.assertEqual(U.in_pacific_zone(-21.2, -159.8), [])

    def test_east_pacific_rise_stays_outside(self):
        self.assertEqual(U.in_pacific_zone(-56.00, -122.30), [])

    def test_depth_grid_covers_samoa_sources(self):
        grid = T._grid()
        for name, lat, lon in SAMOA_SOURCES:
            with self.subTest(name):
                self.assertIsNotNone(T._nearest_ocean(grid, lat, lon, 400.0))

    def test_samoa_sources_forecast_all_places(self):
        for name, lat, lon in SAMOA_SOURCES:
            with self.subTest(name):
                _tt, rows = T.forecast(lat, lon, "2026-12-29T00:00:00+00:00")
                known = [r for r in rows if r.get("arrival_h") is not None]
                self.assertEqual(len(known), 29)
                pago = next(r for r in rows if r["name"] == "Pago Pago")
                self.assertGreaterEqual(pago["arrival_h"], 0.0)
                self.assertLess(pago["arrival_h"], 3.0)

    @patch.object(U, "fetch_focal_mechanism", return_value={
        "rake_deg": -73.0,
        "fault_type": "normal",
        "rake_score": 0.383,
        "product_type": "focal-mechanism",
        "source": "gcmt",
        "available": True,
    })
    def test_assess_event_queues_1981_samoa_m77(self, _mock_fm):
        feature = {
            "id": "usp0001fkx",
            "properties": {
                "mag": 7.7,
                "place": "133 km NE of Hihifo, Tonga",
                "type": "earthquake",
                "time": 368047771000,
            },
            "geometry": {"coordinates": [-173.085, -14.960, 25]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Tonga/Kermadec", candidate["zones"])
        self.assertEqual(candidate["magnitude"], 7.7)

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_assess_event_queues_pago_pago_m70(self, _mock_fm):
        feature = {
            "id": "test-pago-pago",
            "properties": {
                "mag": 7.0,
                "place": "Pago Pago, American Samoa",
                "type": "earthquake",
                "time": 1767000000000,
            },
            "geometry": {"coordinates": [-170.69, -14.28, 15]},
        }
        candidate = U.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Tonga/Kermadec", candidate["zones"])

    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_deep_samoa_event_still_skipped(self, _mock_fm):
        feature = {
            "id": "deep-samoa",
            "properties": {
                "mag": 7.7,
                "place": "133 km NE of Hihifo, Tonga",
                "type": "earthquake",
                "time": 368047771000,
            },
            "geometry": {"coordinates": [-173.085, -14.960, 150]},
        }
        self.assertIsNone(U.assess_event(feature))

    @patch.object(U, "_activate_fast_poll")
    @patch.object(U, "fetch_feed")
    @patch.object(U, "fetch_focal_mechanism", return_value={"available": False})
    def test_check_feed_queues_live_samoa_quake(self, _mock_fm, mock_feed, _mock_fp):
        now = datetime.now(timezone.utc)
        mock_feed.return_value = [{
            "id": "test-samoa-live",
            "properties": {
                "mag": 7.7,
                "place": "133 km NE of Hihifo, Tonga",
                "type": "earthquake",
                "time": int(now.timestamp() * 1000),
            },
            "geometry": {"coordinates": [-173.085, -14.960, 25]},
        }]
        queue = {"events": [], "seen_ids": []}
        new_count, _near = U.check_feed(queue)
        self.assertEqual(new_count, 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "test-samoa-live")
        self.assertIn("Tonga/Kermadec", queue["events"][0]["zones"])

    def test_tracker_builds_samoa_forecast(self):
        ev = {
            "usgs_id": "test-samoa-1981",
            "lat": -14.960,
            "lon": -173.085,
            "quake_utc": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
            "magnitude": 7.7,
            "place": "133 km NE of Hihifo, Tonga",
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
        iso = event_tracker.REPORTS / "test-samoa-1981.iso.json"
        if iso.exists():
            iso.unlink()


if __name__ == "__main__":
    unittest.main()
