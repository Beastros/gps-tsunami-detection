"""Training data for a wave-size forecast: DART amplitude vs coastal wave height.

For every NCEI-listed Pacific earthquake tsunami 2006-2025 (M>=7.0) that left
a tide-gauge record at one of our 29 forecast places:
  * run the frozen live DART stage (dart_live.assess) as of quake + 16 h,
    so the buoy amplitudes are exactly what the live system would measure;
  * collect NCEI's maximum water height at each forecast place's tide gauge.
Writes lab_out/wave_size_data.json (uploaded as a workflow artifact).
"""
import json
import math
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import dart_live as D  # noqa: E402
import tsunami_travel as T  # noqa: E402

API = "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis"
PLACES = json.loads((ROOT / "data" / "forecast_places.json").read_text())["places"]
MATCH_KM = 15.0


def _raw(path, **params):
    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            return json.loads(urllib.request.urlopen(url, timeout=120).read())
        except urllib.error.HTTPError as e:
            if e.code == 400:
                print("  400", url, flush=True)
                return None
            print("  retry", url, e, flush=True)
        except Exception as e:
            print("  retry", url, e, flush=True)
        time.sleep(5 * (attempt + 1))
    return None


def _items(js):
    if js is None:
        return []
    return js if isinstance(js, list) else (js.get("items") or js.get("data") or [])


def get(path, **params):
    """All pages (the API serves at most 200 items per page)."""
    out, page = [], 1
    while True:
        js = _raw(path, **params, itemsPerPage=200, page=page)
        if js is None and page == 1:
            js = _raw(path, **params)
        it = _items(js)
        out += it
        total = js.get("totalPages") if isinstance(js, dict) else None
        if not it or len(it) < 200 or (total and page >= total) or page > 30:
            return out
        page += 1


def km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


def pacific(lat, lon):
    if lon is None or lat is None:
        return False
    if -100 < lon < -60 and lat > 8:     # Caribbean / Gulf
        return False
    return lon >= 100 or lon <= -66


events = []
for y in range(2006, 2026):
    for e in get("events", minYear=y, maxYear=y):
        mag = e.get("eqMagnitude") or 0
        if mag < 7.0 or e.get("causeCode") not in (1, None) or (e.get("eventValidity") or 0) < 3:
            continue
        if not pacific(e.get("latitude"), e.get("longitude")):
            continue
        events.append(e)
print(f"{len(events)} candidate NCEI events", flush=True)

import os
SHARD, SHARDS = int(os.environ.get("SHARD", "0")), int(os.environ.get("SHARDS", "1") or 1)
events = events[SHARD::SHARDS]
print(f"shard {SHARD}/{SHARDS}: {len(events)} events", flush=True)
out = []
for e in events:
    ru = get("runups", tsunamiEventId=e["id"])
    places = {}
    for r in ru:
        if r.get("typeMeasurementId") != 2 or r.get("latitude") is None:
            continue
        h = r.get("maxWaterHeight") or r.get("runupHt")
        if h is None:
            continue
        for p in PLACES:
            d = km(p["lat"], p["lon"], r["latitude"], r["longitude"])
            if d <= MATCH_KM and h > places.get(p["name"], {}).get("max_m", -1):
                places[p["name"]] = {"max_m": h, "ncei_loc": r.get("locationName"), "match_km": round(d, 1),
                                     "travel_min": None if r.get("travHours") is None and r.get("travMins") is None
                                     else (r.get("travHours") or 0) * 60 + (r.get("travMins") or 0)}
    if not places:
        continue
    q = datetime(e["year"], e["month"], e["day"], e.get("hour") or 0, e.get("minute") or 0,
                 int(e.get("second") or 0), tzinfo=timezone.utc)
    t0 = time.time()
    try:
        tt, rows = T.forecast(e["latitude"], e["longitude"], q.isoformat())
        res = D.assess(q.isoformat(), e["latitude"], e["longitude"], now=q + timedelta(hours=16), tt=tt)
    except Exception as ex:
        print("  assess failed", e["id"], ex, flush=True)
        continue
    rec = {"ncei_id": e["id"], "label": f"{e.get('locationName')} M{e.get('eqMagnitude')}",
           "quake_utc": q.isoformat(), "lat": e["latitude"], "lon": e["longitude"], "mag": e.get("eqMagnitude"),
           "ncei_max_m": e.get("maxWaterHeight"),
           "forecast": {r["name"]: r["arrival_h"] for r in rows},
           "buoys": [{k: b.get(k) for k in ("id", "lat", "lon", "status", "distance_km", "predicted_arrival_h",
                                             "amplitude_m", "peak_m", "threshold_m", "onset_utc", "known_by_h",
                                             "data_latency")} for b in res["buoys"]],
           "places": places}
    out.append(rec)
    conf = [(b["id"], b["amplitude_m"]) for b in res["buoys"] if b["status"] == "confirmed"]
    print(f"{q:%Y-%m-%d} {rec['label'][:40]:40s} places={len(places)} confirmed={conf} ({time.time()-t0:.0f}s)",
          flush=True)

Path("lab_out").mkdir(exist_ok=True)
Path(f"lab_out/wave_size_data_{SHARD}.json").write_text(json.dumps({"built_utc": datetime.now(timezone.utc).isoformat(),
                                                           "events": out}, indent=1))
print("wrote", len(out), "events")
