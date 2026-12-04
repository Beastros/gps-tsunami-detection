"""
Coastal wave heights measured during and after a historical tsunami (NOAA NCEI)
===============================================================================
For the replays only. These are NOT data the live system had: tide-gauge maxima
were compiled afterwards and run-up heights come from field surveys in the days
after the event. The replay page shows them as "measured afterwards".

Each point: [lat, lon, height_m, kind, arrival_h, name]
  kind  "g" tide gauge (maximum water height above tide, in a harbour)
        "r" run-up (how high the water reached on land: surveys and eyewitnesses)
  arrival_h  hours after the quake if NCEI has a travel time, else null
             (the page then uses the modelled front)

    python scripts/coast_obs.py tohoku-2011     # print a summary
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

API = "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis"
ROOT = Path(__file__).resolve().parents[1]
CELL_DEG = 0.2          # run-up points: keep the highest per cell
MAX_POINTS = 450
SKIP_NEAR_PLACE_KM = 15  # our own 29 coasts already show their NOAA gauge


def _get(path, **params):
    out, page = [], 1
    while True:
        url = f"{API}/{path}?" + urllib.parse.urlencode({**params, "itemsPerPage": 200, "page": page})
        js = None
        for attempt in range(3):
            try:
                js = json.loads(urllib.request.urlopen(url, timeout=120).read())
                break
            except urllib.error.HTTPError as e:
                if e.code == 400 and page == 1:
                    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
                    continue
                time.sleep(4 * (attempt + 1))
            except Exception:
                time.sleep(4 * (attempt + 1))
        items = js if isinstance(js, list) else (js or {}).get("items") or []
        out += items
        total = js.get("totalPages") if isinstance(js, dict) else None
        if len(items) < 200 or (total and page >= total) or page > 60:
            return out
        page += 1


def _km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


def ncei_event(ev: dict) -> dict | None:
    q = datetime.fromisoformat(ev["quake_utc"])
    best = None
    for e in _get("events", minYear=q.year, maxYear=q.year):
        if e.get("month") != q.month or abs((e.get("day") or 0) - q.day) > 1 or e.get("latitude") is None:
            continue
        d = _km(ev["lat"], ev["lon"], e["latitude"], e["longitude"])
        if d < 400 and (best is None or d < best[0]):
            best = (d, e)
    return best[1] if best else None


def coast_obs(ev: dict) -> list:
    e = ncei_event(ev)
    if not e:
        print(f"  no NCEI event for {ev['key']}")
        return []
    places = json.loads((ROOT / "data" / "forecast_places.json").read_text())["places"]
    gauges, runup = [], {}
    for r in _get("runups", tsunamiEventId=e["id"]):
        t, la, lo = r.get("typeMeasurementId"), r.get("latitude"), r.get("longitude")
        if la is None or lo is None or t == 3:          # 3 = deep-ocean gauge (we show DART ourselves)
            continue
        h = (r.get("maxWaterHeight") or r.get("runupHt")) if t == 2 else (r.get("runupHt") or r.get("maxWaterHeight"))
        if h is None or h <= 0:
            continue
        if any(_km(la, lo, p["lat"], p["lon"]) < SKIP_NEAR_PLACE_KM for p in places):
            continue
        tm = r.get("travHours"), r.get("travMins")
        arr = None if tm == (None, None) else round((tm[0] or 0) + (tm[1] or 0) / 60, 3)
        name = (r.get("locationName") or "").title()[:40]
        pt = [round(la, 3), round(lo, 3), round(float(h), 2), "g" if t == 2 else "r", arr, name]
        if t == 2:
            gauges.append(pt)
        else:
            k = (round(la / CELL_DEG), round(lo / CELL_DEG))
            if k not in runup or pt[2] > runup[k][2]:
                runup[k] = pt
    pts = sorted(gauges, key=lambda p: -p[2]) + sorted(runup.values(), key=lambda p: -p[2])
    pts = sorted(pts[:MAX_POINTS], key=lambda p: -p[2])
    print(f"  {ev['key']}: NCEI event {e['id']}, {len(gauges)} tide gauges, {len(runup)} run-up cells -> {len(pts)} points")
    return pts


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_replays as B
    for ev in B.EVENTS:
        if len(sys.argv) > 1 and ev["key"] not in sys.argv[1:]:
            continue
        pts = coast_obs(ev)
        for p in pts[:8]:
            print("   ", p)
