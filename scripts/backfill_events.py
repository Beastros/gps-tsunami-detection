"""Add M7+ Pacific quakes the live queue missed (e.g. while a filter was wrong).

Finds every M>=7.0 quake since the live system started (USGS FDSN catalogue),
runs the same assessment the live listener uses (usgs_listener.assess_event),
and returns the ones that pass it today but are not in event_queue.json.
Backfilled events are marked `backfilled: true` and keep no alert times, so
the scoreboard never credits them with warnings that were not sent.

    python scripts/backfill_events.py            # list only
    python scripts/backfill_events.py --apply    # add them to event_queue.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import usgs_listener as U  # noqa: E402

FDSN = "https://earthquake.usgs.gov/fdsnws/event/1/query"
LIVE_SINCE = "2026-05-01"
MIN_MAG = 7.0


def missed(queue: dict) -> list[dict]:
    have = {e["usgs_id"] for e in queue.get("events", [])}
    js = requests.get(FDSN, params={"format": "geojson", "starttime": LIVE_SINCE, "minmagnitude": MIN_MAG,
                                    "orderby": "time-asc"}, timeout=60).json()
    out = []
    for f in js.get("features", []):
        if f["id"] in have:
            continue
        ev = U.assess_event(f)
        if not ev:
            print(f"  skip {f['id']} M{f['properties']['mag']} {f['properties']['place']} (not a Pacific tsunami candidate)")
            continue
        ev["detected_utc"] = None          # never queued live: no alert lead time to credit
        ev["backfilled"] = True
        ev["backfilled_utc"] = datetime.now(timezone.utc).isoformat()
        out.append(ev)
        print(f"  MISSED {f['id']} M{ev['magnitude']} {ev['place']} {ev['quake_utc']}")
    return out


def main(apply: bool = False) -> list[dict]:
    qp = ROOT / "event_queue.json"
    queue = json.loads(qp.read_text(encoding="utf-8"))
    new = missed(queue)
    if apply and new:
        queue["events"].extend(new)
        queue["events"].sort(key=lambda e: e["quake_utc"])
        for e in new:
            if e["usgs_id"] not in queue.setdefault("seen_ids", []):
                queue["seen_ids"].append(e["usgs_id"])
        qp.write_text(json.dumps(queue, indent=2), encoding="utf-8")
        print(f"added {len(new)} event(s) to event_queue.json")
    return new


if __name__ == "__main__":
    main(apply="--apply" in sys.argv)
