"""Regression: Sulawesi / Flores / Banda must match PACIFIC_ZONES."""

import unittest
from unittest.mock import patch

import usgs_listener


class SulawesiFloresBandaZoneTests(unittest.TestCase):
    def test_2026_ende_mw78_matches(self):
        # USGS us6000tkt2 Mw7.8 2026-08-14, 66 km NNW of Ende.
        # Live pipeline marked it seen and never queued it: west of
        # New Guinea/Molucca lon 125 and south of Philippines lat 0.
        zones = usgs_listener.in_pacific_zone(-8.3358, 121.3446)
        self.assertTrue(zones)
        self.assertEqual(zones[0]["name"], "Sulawesi/Flores/Banda")

    def test_1992_flores_mw78_matches(self):
        # USGS usp0005j5a Mw7.8 1992-12-12, Maumere. Deadly local tsunami.
        zones = usgs_listener.in_pacific_zone(-8.48, 121.896)
        self.assertTrue(any(z["name"] == "Sulawesi/Flores/Banda" for z in zones))

    def test_2021_flores_sea_mw73_matches(self):
        # USGS us6000gc2a Mw7.3 2021-12-14, Flores Sea, tsunami flag 1.
        zones = usgs_listener.in_pacific_zone(-7.6033, 122.2274)
        self.assertTrue(any(z["name"] == "Sulawesi/Flores/Banda" for z in zones))

    def test_2018_palu_mw75_matches(self):
        # USGS us1000h3p4 Mw7.5 2018-09-28, 72 km N of Palu.
        # 0.26 deg south of Philippines/Taiwan/Ryukyu lat min 0.
        zones = usgs_listener.in_pacific_zone(-0.2559, 119.8462)
        self.assertTrue(any(z["name"] == "Sulawesi/Flores/Banda" for z in zones))

    def test_2018_lombok_mw69_matches(self):
        # USGS us1000g3ub Mw6.9 2018-08-05, Labuan Lombok.
        zones = usgs_listener.in_pacific_zone(-8.2581, 116.4375)
        self.assertTrue(any(z["name"] == "Sulawesi/Flores/Banda" for z in zones))

    def test_2004_timor_mw75_matches(self):
        # USGS usp000d85g Mw7.5 2004-11-11, NW of Maubara. Lon 124.868 is
        # west of New Guinea/Molucca lon min 125.
        zones = usgs_listener.in_pacific_zone(-8.152, 124.868)
        self.assertTrue(any(z["name"] == "Sulawesi/Flores/Banda" for z in zones))

    def test_java_trench_stays_unmatched(self):
        # 2006 Pangandaran is a separate Indian-Ocean hole west of this box
        # and west of the 110E bathymetry grid.
        self.assertEqual(usgs_listener.in_pacific_zone(-9.284, 107.419), [])

    def test_masohi_stays_on_new_guinea(self):
        zones = usgs_listener.in_pacific_zone(-5.059, 130.4188)
        self.assertTrue(zones)
        self.assertEqual(zones[0]["name"], "New Guinea/Molucca")

    def test_mindanao_stays_on_philippines(self):
        zones = usgs_listener.in_pacific_zone(5.6, 125.1)
        self.assertTrue(zones)
        self.assertEqual(zones[0]["name"], "Philippines/Taiwan/Ryukyu")

    @patch.object(usgs_listener, "fetch_focal_mechanism", return_value={
        "rake_deg": 90.0,
        "fault_type": "thrust",
        "rake_score": 1.0,
        "product_type": "moment-tensor",
        "source": "us",
        "available": True,
    })
    def test_assess_event_queues_2026_ende_thrust(self, _mock_fm):
        feature = {
            "id": "us6000tkt2",
            "properties": {
                "mag": 7.8,
                "place": "66 km NNW of Ende, Indonesia",
                "type": "earthquake",
                "time": 1786744701561,
            },
            "geometry": {"coordinates": [121.3446, -8.3358, 10]},
        }
        candidate = usgs_listener.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Sulawesi/Flores/Banda", candidate["zones"])
        self.assertEqual(candidate["magnitude"], 7.8)
        self.assertFalse(candidate["low_tsunami_potential"])

    @patch.object(usgs_listener, "fetch_focal_mechanism", return_value={
        "rake_deg": 0.0,
        "fault_type": "strike-slip",
        "rake_score": 0.0,
        "product_type": "moment-tensor",
        "source": "us",
        "available": True,
    })
    def test_assess_event_still_tracks_palu_mw75_strike_slip(self, _mock_fm):
        feature = {
            "id": "us1000h3p4",
            "properties": {
                "mag": 7.5,
                "place": "72 km N of Palu, Indonesia",
                "type": "earthquake",
                "time": 1538128965250,
            },
            "geometry": {"coordinates": [119.8462, -0.2559, 20]},
        }
        candidate = usgs_listener.assess_event(feature)
        self.assertIsNotNone(candidate)
        self.assertIn("Sulawesi/Flores/Banda", candidate["zones"])
        self.assertTrue(candidate["low_tsunami_potential"])

    @patch.object(usgs_listener, "fetch_focal_mechanism", return_value={"available": False})
    def test_deep_flores_event_still_skipped(self, _mock_fm):
        feature = {
            "id": "usp00049qg",
            "properties": {
                "mag": 7.1,
                "place": "135 km NNE of Labuan Bajo, Indonesia",
                "type": "earthquake",
                "time": 643579763240,
            },
            "geometry": {"coordinates": [120.363, -7.363, 588.9]},
        }
        self.assertIsNone(usgs_listener.assess_event(feature))


if __name__ == "__main__":
    unittest.main()
