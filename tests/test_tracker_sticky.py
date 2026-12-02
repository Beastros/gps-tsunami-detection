"""DART confirmations and gauge arrivals must survive a later data gap.

A transient empty NDBC or CO-OPS response used to replace a confirmed buoy
with no_data. With three other buoys already past their windows, the tracker
then stood the event down (no_tsunami) and dropped the coastal arrival.
"""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import event_tracker

NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)


def _event():
    return {
        "usgs_id": "usSTICKY",
        "quake_utc": "2026-12-02T00:00:00+00:00",
        "lat": 38.0,
        "lon": 142.0,
        "magnitude": 8.2,
        "place": "off Honshu",
        "tracker": {"forecast": []},
    }


def _buoy(bid, status, **extra):
    row = {"id": bid, "name": bid, "status": status, "lat": 30.0, "lon": 150.0}
    row.update(extra)
    return row


def _dart(buoys):
    conf = [b for b in buoys if b["status"] == "confirmed"]
    return {
        "buoys": buoys,
        "confirmed": len(conf),
        "first_confirmation": None,
        "max_amplitude_m": max((b["amplitude_m"] for b in conf), default=None),
    }


class TrackerStickyTests(unittest.TestCase):
    def test_confirmation_survives_fetch_gap_and_blocks_standdown(self):
        ev = _event()
        confirmed = _buoy(
            "21418", "confirmed", amplitude_m=0.42, known_by_h=1.2,
            known_by_utc="2026-12-02T01:12:00+00:00",
        )
        quiet = [_buoy(f"4640{i}", "no_signal") for i in range(3)]
        calls = {"n": 0}

        def assess(*_a, **_k):
            calls["n"] += 1
            if calls["n"] == 1:
                return _dart([dict(confirmed), *[dict(b) for b in quiet]])
            return _dart([
                _buoy("21418", "no_data", reason="empty fetch"),
                *[_buoy(f"4640{i}", "no_signal") for i in range(3)],
            ])

        with patch("dart_live.assess", side_effect=assess), \
             patch("gauge_live.assess", return_value={"places": []}):
            due1 = event_tracker.update(ev, now=NOW)
            due2 = event_tracker.update(ev, now=NOW)

        buoys = {b["id"]: b for b in ev["tracker"]["dart"]["buoys"]}
        self.assertEqual([k for _key, k, _p in due1], ["confirmed"])
        self.assertEqual(buoys["21418"]["status"], "confirmed")
        self.assertEqual(buoys["21418"]["amplitude_m"], 0.42)
        self.assertEqual(ev["tracker"]["dart"]["confirmed"], 1)
        self.assertEqual(ev["tracker"]["dart"]["first_confirmation"]["buoy"], "21418")
        self.assertEqual(ev["tracker"]["dart"]["max_amplitude_m"], 0.42)
        self.assertEqual(ev["tracker"]["stage"], "confirmed")
        self.assertNotIn("no_tsunami", [k for _key, k, _p in due2])

    def test_gauge_arrival_survives_gap_and_keeps_the_larger_wave(self):
        ev = _event()
        dart = _dart([_buoy("21418", "confirmed", amplitude_m=0.2, known_by_h=1.0,
                            known_by_utc="2026-12-02T01:00:00+00:00")])
        hit = {"name": "Hilo", "group": "hawaii", "status": "arrived", "max_m": 0.55,
               "arrival_h": 5.0, "arrival_utc": "2026-12-02T05:00:00+00:00",
               "predicted_arrival_utc": "2026-12-02T04:50:00+00:00"}
        bigger = dict(hit, max_m=1.20)
        steps = [hit, {"name": "Hilo", "group": "hawaii", "status": "no_data"}, bigger]
        n = {"g": 0}

        def gauges(*_a, **_k):
            row = steps[n["g"]]
            n["g"] += 1
            return {"places": [dict(row)]}

        with patch("dart_live.assess", return_value=dart), \
             patch("gauge_live.assess", side_effect=gauges):
            event_tracker.update(ev, now=NOW)
            event_tracker.update(ev, now=NOW)
            hilo = ev["tracker"]["gauges"]["places"][0]
            self.assertEqual(hilo["status"], "arrived")
            self.assertEqual(hilo["max_m"], 0.55)
            event_tracker.update(ev, now=NOW)
            hilo = ev["tracker"]["gauges"]["places"][0]
            self.assertEqual(hilo["status"], "arrived")
            self.assertEqual(hilo["max_m"], 1.20)

    def test_unconfirmed_buoy_still_advances_to_no_signal(self):
        ev = _event()
        n = {"d": 0}

        def assess(*_a, **_k):
            n["d"] += 1
            status = "watching" if n["d"] == 1 else "no_signal"
            return _dart([
                _buoy("21418", status),
                _buoy("46404", "waiting"),
                _buoy("52406", "watching"),
            ])

        with patch("dart_live.assess", side_effect=assess), \
             patch("gauge_live.assess", return_value={"places": []}):
            event_tracker.update(ev, now=NOW)
            event_tracker.update(ev, now=NOW)

        buoys = {b["id"]: b for b in ev["tracker"]["dart"]["buoys"]}
        self.assertEqual(buoys["21418"]["status"], "no_signal")
        self.assertEqual(ev["tracker"]["stage"], "quake")


if __name__ == "__main__":
    unittest.main()
