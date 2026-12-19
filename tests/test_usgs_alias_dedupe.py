"""USGS preferred-ID changes must not enqueue or alert the same quake twice."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import usgs_listener as listener


def _feature(eid, mag, ids, hours_ago=1.0, lat=44.026, lon=147.608, depth=79.7,
             place="East of Hokkaido, Japan"):
    when = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return {
        "id": eid,
        "properties": {
            "mag": mag,
            "place": place,
            "type": "earthquake",
            "time": int(when.timestamp() * 1000),
            "ids": ids,
        },
        "geometry": {"coordinates": [lon, lat, depth]},
    }


def _candidate(feat):
    props = feat["properties"]
    lon, lat, depth = feat["geometry"]["coordinates"]
    return {
        "usgs_id": feat["id"],
        "usgs_aliases": listener.feature_alias_ids(feat),
        "magnitude": props["mag"],
        "place": props["place"],
        "lat": lat,
        "lon": lon,
        "depth_km": depth,
        "quake_utc": datetime.fromtimestamp(props["time"] / 1000, tz=timezone.utc).isoformat(),
        "zones": ["Japan/Kuril"],
        "primary_anchor": "guam",
        "detection_window": {},
        "status": "queued",
    }


class AliasDedupeTests(unittest.TestCase):
    def test_feature_alias_ids_reads_usgs_ids_list(self):
        feat = _feature("us7000u727", 7.1, ",attq8rv9,us7000u727,")
        self.assertEqual(
            listener.feature_alias_ids(feat),
            ["us7000u727", "attq8rv9"],
        )

    def test_preferred_id_change_does_not_queue_the_same_quake_twice(self):
        queue = {"events": [], "seen_ids": []}
        first = _feature("attq8rv9", 7.2, ",attq8rv9,", hours_ago=0.3,
                         place="78 km E of Shikotan, Russia")
        later = _feature("us7000u727", 7.1, ",attq8rv9,us7000u727,", hours_ago=0.4)

        with patch.object(listener, "fetch_feed", return_value=[first]), \
             patch.object(listener, "assess_event", side_effect=_candidate), \
             patch.object(listener, "_activate_fast_poll"):
            new, _ = listener.check_feed(queue)
        self.assertEqual(new, 1)
        self.assertEqual([e["usgs_id"] for e in queue["events"]], ["attq8rv9"])

        with patch.object(listener, "fetch_feed", return_value=[later]), \
             patch.object(listener, "assess_event", side_effect=_candidate) as assess, \
             patch.object(listener, "_activate_fast_poll"):
            new, _ = listener.check_feed(queue)
        self.assertEqual(new, 0)
        assess.assert_not_called()
        self.assertEqual(len(queue["events"]), 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "attq8rv9")
        self.assertIn("us7000u727", queue["seen_ids"])
        self.assertIn("attq8rv9", queue["events"][0]["usgs_aliases"])
        self.assertIn("us7000u727", queue["events"][0]["usgs_aliases"])

    def test_existing_queued_id_without_aliases_still_matches(self):
        """Live queue rows written before this fix have usgs_id only."""
        queue = {
            "events": [{"usgs_id": "attq8rv9", "magnitude": 7.2}],
            "seen_ids": ["attq8rv9"],
        }
        later = _feature("us7000u727", 7.1, ",attq8rv9,us7000u727,")
        with patch.object(listener, "fetch_feed", return_value=[later]), \
             patch.object(listener, "assess_event", side_effect=_candidate) as assess, \
             patch.object(listener, "_activate_fast_poll"):
            new, _ = listener.check_feed(queue)
        self.assertEqual(new, 0)
        assess.assert_not_called()
        self.assertEqual(len(queue["events"]), 1)

    def test_alias_upgrade_still_queues_when_the_first_id_was_not_tracked(self):
        """A below-threshold contributor ID must not hide a later M7 preferred ID."""
        queue = {"events": [], "seen_ids": ["attq8rv9"]}
        upgraded = _feature("us7000u727", 7.1, ",attq8rv9,us7000u727,", hours_ago=4.0)
        with patch.object(listener, "fetch_feed", return_value=[upgraded]), \
             patch.object(listener, "assess_event", side_effect=_candidate), \
             patch.object(listener, "_activate_fast_poll"):
            new, _ = listener.check_feed(queue)
        self.assertEqual(new, 1)
        self.assertEqual(queue["events"][0]["usgs_id"], "us7000u727")


if __name__ == "__main__":
    unittest.main()
