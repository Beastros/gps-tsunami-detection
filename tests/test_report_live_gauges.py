"""Report gauge truth must follow the live tracker, not the research scorer."""
from __future__ import annotations

import unittest

import report_builder


def _gauges():
    return {
        "hilo": {"observed": False, "obs_arrival_h": None, "obs_amplitude_m": None},
        "midway": {"observed": True, "obs_arrival_h": 15.59, "obs_amplitude_m": 0.053},
        "wake": {"observed": False, "obs_arrival_h": None, "obs_amplitude_m": None},
        "pago": {"observed": False, "obs_arrival_h": None, "obs_amplitude_m": None},
    }


class ReportLiveGaugeTruthTests(unittest.TestCase):
    def test_shikotan_scorer_tide_is_not_an_observed_wave(self):
        """M7.1 Shikotan: scorer called Midway observed at 15.59 h / 5.3 cm.
        Live tracker Midway stayed none_seen (peak 4.4 cm, threshold 11.9 cm)
        inside the 4.6 h arrival window. The report must not say a tsunami
        was recorded.
        """
        gauges = _gauges()
        tracker = {
            "stage": "no_tsunami",
            "gauges": {
                "places": [
                    {"name": "Hilo", "status": "none_seen", "peak_m": 0.036, "threshold_m": 0.1},
                    {"name": "Midway", "status": "none_seen", "peak_m": 0.044, "threshold_m": 0.119},
                    {"name": "Wake Island", "status": "none_seen", "peak_m": 0.054, "threshold_m": 0.1},
                    {"name": "Pago Pago", "status": "none_seen", "peak_m": 0.035, "threshold_m": 0.1},
                    {"name": "Crescent City", "status": "none_seen", "peak_m": 0.264, "threshold_m": 0.215},
                ]
            },
        }
        observed = report_builder.apply_tracker_gauge_truth(gauges, tracker)
        self.assertIs(observed, False)
        self.assertFalse(gauges["midway"]["observed"])
        self.assertIsNone(gauges["midway"]["obs_arrival_h"])
        self.assertIsNone(gauges["midway"]["obs_amplitude_m"])

    def test_confirmed_coastal_arrival_is_kept(self):
        gauges = _gauges()
        gauges["midway"] = {"observed": False, "obs_arrival_h": None, "obs_amplitude_m": None}
        tracker = {
            "stage": "arriving",
            "gauges": {
                "places": [
                    {"name": "Hilo", "status": "none_seen"},
                    {"name": "Midway", "status": "arrived", "arrival_h": 4.7, "max_m": 0.42},
                    {"name": "Wake Island", "status": "none_seen"},
                    {"name": "Pago Pago", "status": "none_seen"},
                ]
            },
        }
        observed = report_builder.apply_tracker_gauge_truth(gauges, tracker)
        self.assertIs(observed, True)
        self.assertTrue(gauges["midway"]["observed"])
        self.assertEqual(gauges["midway"]["obs_arrival_h"], 4.7)
        self.assertEqual(gauges["midway"]["obs_amplitude_m"], 0.42)

    def test_unconfirmed_bump_is_not_an_observed_tsunami(self):
        gauges = _gauges()
        tracker = {
            "stage": "no_tsunami",
            "gauges": {
                "places": [
                    {"name": "Hilo", "status": "none_seen"},
                    {"name": "Midway", "status": "bump", "peak_m": 0.18, "max_m": 0.18},
                    {"name": "Wake Island", "status": "none_seen"},
                    {"name": "Pago Pago", "status": "none_seen"},
                ]
            },
        }
        observed = report_builder.apply_tracker_gauge_truth(gauges, tracker)
        self.assertIs(observed, False)
        self.assertFalse(gauges["midway"]["observed"])

    def test_other_coast_arrival_counts_even_if_research_gauges_are_quiet(self):
        gauges = _gauges()
        gauges["midway"]["observed"] = False
        tracker = {
            "stage": "arriving",
            "gauges": {
                "places": [
                    {"name": "Hilo", "status": "none_seen"},
                    {"name": "Midway", "status": "none_seen"},
                    {"name": "Wake Island", "status": "none_seen"},
                    {"name": "Pago Pago", "status": "none_seen"},
                    {"name": "Crescent City", "status": "arrived", "arrival_h": 9.2, "max_m": 0.55},
                ]
            },
        }
        observed = report_builder.apply_tracker_gauge_truth(gauges, tracker)
        self.assertIs(observed, True)
        self.assertFalse(gauges["midway"]["observed"])

    def test_missing_tracker_leaves_scorer_values_alone(self):
        gauges = _gauges()
        self.assertIsNone(report_builder.apply_tracker_gauge_truth(gauges, None))
        self.assertTrue(gauges["midway"]["observed"])
        self.assertEqual(gauges["midway"]["obs_arrival_h"], 15.59)
        self.assertIsNone(report_builder.apply_tracker_gauge_truth(gauges, {"gauges": {"places": []}}))
        self.assertTrue(gauges["midway"]["observed"])


if __name__ == "__main__":
    unittest.main()
