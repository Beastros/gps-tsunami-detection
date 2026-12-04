"""Build replay data for the dashboard's replay page (replay.html).

For each landmark event: the travel-time field (for the animated wave front),
every DART buoy in the wave's path with its real pressure record around the
arrival window, every forecast place with its real NOAA tide-gauge record, and
the phone alerts the live system would have sent, with their times, produced by
running event_tracker + alerts as of each moment (no look-ahead).

Writes replays/<key>.json and replays/index.json.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import alerts  # noqa: E402
import dart_live  # noqa: E402
import event_tracker  # noqa: E402
import gauge_live  # noqa: E402
import tsunami_travel as T  # noqa: E402

OUT = ROOT / "replays"
EVENTS = [
    {"key": "kamchatka-2025", "usgs_id": "us6000qw60", "magnitude": 8.8, "place": "off Kamchatka, Russia",
     "lat": 52.512, "lon": 160.324, "quake_utc": "2025-07-29T23:24:52+00:00",
     "blurb": "The largest earthquake worldwide since 2011. Pacific-wide warnings; about 1.5 m waves on Maui and the Big Island."},
    {"key": "tohoku-2011", "usgs_id": "official20110311054624120_30", "magnitude": 9.1, "place": "off Tohoku, Japan",
     "lat": 38.297, "lon": 142.373, "quake_utc": "2011-03-11T05:46:24+00:00",
     "blurb": "The great East Japan earthquake. Devastating near the source; damaging waves in Hawaii and Crescent City, California."},
    {"key": "chile-2010", "usgs_id": "official20100227063411530_30", "magnitude": 8.8, "place": "Maule, Chile",
     "lat": -36.122, "lon": -72.898, "quake_utc": "2010-02-27T06:34:11+00:00",
     "blurb": "A Pacific-crossing tsunami: Hawaii and California waves arrived 13-15 hours after the quake."},
    {"key": "chignik-2021", "usgs_id": "ak0219neiszm", "magnitude": 8.2, "place": "Chignik, Alaska Peninsula",
     "lat": 55.364, "lon": -157.888, "quake_utc": "2021-07-29T06:15:49+00:00",
     "blurb": "A big Alaska quake with a small tsunami: the buoys confirm fast, the coast sees centimetres."},
]
GRID_STEP = 5          # 0.5 degree cells for the animated front
USGS_POST_MIN = 8      # typical time for USGS to publish a big international quake


def front_grid(tt):
    g = T._grid()
    t = np.ma.filled(tt.t_s, np.nan)[::GRID_STEP, ::GRID_STEP] * T.TIME_SCALE / 60.0
    lat = g["lat"][::GRID_STEP]
    lon = g["lon"][::GRID_STEP]
    vals = np.where(np.isfinite(t), np.minimum(np.round(t), 65000), 65535).astype("<u2")
    import base64
    return {"lat": [round(float(x), 3) for x in lat], "lon": [round(float(x), 2) for x in lon],
            "minutes_u16_b64": base64.b64encode(vals.tobytes()).decode(), "nx": len(lon), "ny": len(lat),
            "missing": 65535}


def buoy_series(b, quake):
    a = b["predicted_arrival_h"]
    rows = _cached_dart(b["id"], quake - timedelta(days=7, hours=2), quake + timedelta(hours=a + 2.5))
    rr = dart_live._resid(rows, quake) if rows else None
    if rr is None:
        return []
    t, r, typ = rr
    w0 = a - 2.0
    base = (t >= w0 - 2) & (t < w0)
    b0 = float(np.median(r[base])) if base.sum() >= 3 else 0.0
    keep = (t >= w0) & (t <= a + 2.5)
    return [[round(float(x), 4), round(float(y - b0), 4), int(k)] for x, y, k in zip(t[keep], r[keep], typ[keep])]


def gauge_series(p, quake):
    a = p.get("arrival_h")
    if a is None or not p.get("coops_id") or a > 24:
        return []
    rows = _cached_gauge(p["coops_id"], quake + timedelta(hours=a - 3), quake + timedelta(hours=a + 5))
    if not rows:
        return []
    t = np.array([(x - quake).total_seconds() / 3600 for x, _ in rows])
    v = np.array([y for _, y in rows])
    pre = t < a - 0.5
    v = v - (np.median(v[pre]) if pre.sum() > 3 else 0.0)
    keep = t >= a - 1.5
    return [[round(float(x), 3), round(float(y), 3)] for x, y in zip(t[keep], v[keep])]


_DART_CACHE, _GAUGE_CACHE = {}, {}
_real_dart_fetch, _real_gauge_fetch = dart_live.fetch_series, gauge_live.fetch


def _cached_dart(bid, start, end):
    """Download each buoy once for the whole replay, then hand out only data
    recorded before `end` (the simulated now): no look-ahead."""
    if bid not in _DART_CACHE:
        _DART_CACHE[bid] = _real_dart_fetch(bid, _Q - timedelta(days=7, hours=3), _Q + timedelta(hours=26))
    return [r for r in _DART_CACHE[bid] if start <= r[0] <= end]


def _cached_gauge(sid, start, end):
    if sid not in _GAUGE_CACHE:
        _GAUGE_CACHE[sid] = _real_gauge_fetch(sid, _Q - timedelta(hours=27), _Q + timedelta(hours=30))
    return [r for r in _GAUGE_CACHE[sid] if start <= r[0] <= end]


def alert_log(ev):
    """Run the live tracker + alerts at each moment something could change."""
    sent = []
    alerts.send = lambda title, body, sms=None, priority="default", tags=None: sent.append(
        {"t_h": round((alerts.NOW - q).total_seconds() / 3600, 3), "title": title, "text": sms, "body": body,
         "priority": priority}) or {"replay": True}
    alerts.configured_channels = lambda: ["replay"]
    state = {"sent": {}}
    alerts._load_state = lambda: state
    alerts._save_state = lambda s: None
    q = datetime.fromisoformat(ev["quake_utc"])
    global _Q
    _Q = q
    _DART_CACHE.clear(); _GAUGE_CACHE.clear()
    e = {k: ev[k] for k in ("usgs_id", "magnitude", "place", "lat", "lon", "quake_utc")}
    # moments: quake posted, every 5 min for the first 2 h, then every 15 min to 24 h
    mins = [USGS_POST_MIN] + list(range(10, 121, 5)) + list(range(135, 24 * 60 + 1, 15))
    for i, m in enumerate(mins):
        now = q + timedelta(minutes=m)
        alerts.NOW = now
        due = event_tracker.update(e, now=now, dart_fetch=_cached_dart, gauge_fetch=_cached_gauge)
        if i == 0:
            alerts.once(f"queued:{e['usgs_id']}", alerts.quake_alert, e)
        alerts.dispatch(due)
    event_tracker.serialisable(e)
    return sent, e["tracker"]


def _details(ev):
    """USGS depth, mechanism, PAGER etc. for the epicentre card."""
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import quake_details
        d = quake_details.quake_details(ev["usgs_id"])
        d.pop("usgs_id", None)
        return d
    except Exception as e:
        print(f"  quake details failed: {e}")
        return {}


def _coast_obs(ev):
    """Coastal heights measured afterwards (NCEI); shown separately on the replay page."""
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import coast_obs
        return coast_obs.coast_obs(ev)
    except Exception as e:  # the replay still builds without them
        print(f"  coast_obs failed: {e}")
        return []


def build(ev):
    q = datetime.fromisoformat(ev["quake_utc"])
    tt, rows = T.forecast(ev["lat"], ev["lon"], ev["quake_utc"])
    sent, tr = alert_log(ev)
    buoys = []
    for b in tr["dart"]["buoys"]:
        bb = {k: b.get(k) for k in ("id", "name", "lat", "lon", "status", "predicted_arrival_h", "amplitude_m",
                                    "onset_utc", "known_by_h", "data_latency", "threshold_m")}
        bb["series"] = buoy_series(b, q)
        buoys.append(bb)
        print(f"  buoy {b['id']} {b['status']:10s} {len(bb['series'])} pts")
    gp = {p["name"]: p for p in tr["gauges"]["places"]}
    places = []
    for r in rows:
        p = gp.get(r["name"], {})
        pl = {k: r.get(k) for k in ("name", "state", "group", "lat", "lon", "arrival_h")}
        pl.update({"status": p.get("status"), "obs_arrival_h": p.get("arrival_h"), "max_m": p.get("max_m")})
        pl["series"] = gauge_series(r, q) if r.get("group") in ("hawaii", "west_coast", "alaska") else []
        places.append(pl)
        print(f"  gauge {r['name']:22s} {str(p.get('status')):9s} {len(pl['series'])} pts")
    d = tr["dart"]
    out = {"key": ev["key"], "event": {**{k: ev[k] for k in ("usgs_id", "magnitude", "place", "lat", "lon", "quake_utc", "blurb")},
                                       **_details(ev)},
           "front": front_grid(tt), "isochrones": tt.isochrones_geojson(),
           "buoys": buoys, "places": places, "alerts": sent,
           "summary": {"first_confirmation": d.get("first_confirmation"), "buoys_confirmed": d.get("confirmed"),
                       "max_buoy_m": d.get("max_amplitude_m"), "max_coast_m": tr["gauges"].get("max_m")},
           "coast_obs": _coast_obs(ev),
           "built_utc": datetime.now(timezone.utc).isoformat(),
           "note": "Replayed with the live system's code, using only data that existed at each moment."}
    OUT.mkdir(exist_ok=True)
    (OUT / f"{ev['key']}.json").write_text(json.dumps(out, separators=(",", ":")))
    return out


def main():
    idx = []
    for ev in EVENTS:
        print(f"\n== {ev['key']}", flush=True)
        try:
            o = build(ev)
        except Exception as e:
            print("  FAILED", e)
            continue
        s = o["summary"]
        idx.append({"key": ev["key"], "place": ev["place"], "magnitude": ev["magnitude"],
                    "quake_utc": ev["quake_utc"], "blurb": ev["blurb"], **s, "n_alerts": len(o["alerts"])})
        print(f"  alerts: {[(a['t_h'], a['title']) for a in o['alerts']]}")
    (OUT / "index.json").write_text(json.dumps({"events": idx}, indent=1))


if __name__ == "__main__":
    main()
