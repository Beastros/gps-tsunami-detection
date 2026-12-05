"""
Event tracker: forecast -> ocean buoys -> tide gauges, every pipeline cycle
==========================================================================
For each recent queued earthquake (default: the last 30 h) this keeps
`event["tracker"]` up to date:

  forecast   arrival time at every forecast place (tsunami_travel.py, real
             ocean depth; validated median error ~18 min)
  dart       live DART buoy status (dart_live.py)
  gauges     live tide-gauge arrivals (gauge_live.py)
  stage      quake -> confirmed | no_tsunami -> arriving

and returns the phone alerts that became due (alerts.py sends them, once).
Isochrones for the dashboard map are written to reports/<id>.iso.json.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

TRACK_HOURS = 30
TRACKER_VERSION = 4          # bump when stage/alert rules change; old reports are rebuilt
NO_TSUNAMI_MIN_BUOYS = 3
REPORTS = Path("reports")


def _age_h(ev, now):
    q = datetime.fromisoformat(ev["quake_utc"].replace("Z", "+00:00"))
    return (now - q).total_seconds() / 3600


def headline_places(rows, now=None, quake_utc=None):
    """Earliest arrival per region group (Hawaii, Alaska, West Coast, islands)."""
    best = {}
    for r in rows:
        if r.get("arrival_h") is None:
            continue
        g = r.get("group")
        if g not in best or r["arrival_h"] < best[g]["arrival_h"]:
            best[g] = r
    order = ["hawaii", "west_coast", "alaska"]       # the US coasts the texts name
    return sorted([best[g] for g in order if g in best], key=lambda r: r["arrival_h"])


def update(ev, now=None, dart_fetch=None, gauge_fetch=None):
    """Refresh ev['tracker']; return list of (alert_key, alert_kind, payload)."""
    import tsunami_travel as T
    import dart_live
    import gauge_live

    now = now or datetime.now(timezone.utc)
    tr = ev.setdefault("tracker", {})
    due = []
    if "forecast" not in tr:
        tt, rows = T.forecast(ev["lat"], ev["lon"], ev["quake_utc"])
        tr["forecast"] = rows
        tr["forecast_error_min"] = T.TYPICAL_ERROR_MIN
        try:
            REPORTS.mkdir(exist_ok=True)
            (REPORTS / f"{ev['usgs_id']}.iso.json").write_text(json.dumps(tt.isochrones_geojson()))
        except Exception as e:
            log.warning(f"isochrones not written: {e}")
        tr["_tt"] = tt          # not serialised (popped before saving)
    tt = tr.get("_tt")
    # Snapshot before either refresh. Copies, not the live dicts: the refresh
    # replaces those lists, and b.clear() below would wipe a shared object.
    prev_d = {b["id"]: dict(b) for b in (tr.get("dart") or {}).get("buoys", [])}
    prev_g = {p["name"]: dict(p) for p in (tr.get("gauges") or {}).get("places", [])}
    try:
        kw = {"fetch": dart_fetch} if dart_fetch else {}
        tr["dart"] = dart_live.assess(ev["quake_utc"], ev["lat"], ev["lon"], now=now, tt=tt, **kw)
    except Exception as e:
        log.warning(f"DART stage failed for {ev['usgs_id']}: {e}")
    try:
        kw = {"fetch_fn": gauge_fetch} if gauge_fetch else {}
        tr["gauges"] = gauge_live.assess(ev["quake_utc"], tr["forecast"], now=now, **kw)
    except Exception as e:
        log.warning(f"Gauge stage failed for {ev['usgs_id']}: {e}")
    # sticky: once a buoy confirmed or a gauge saw the wave, a later data gap must not undo it
    for b in (tr.get("dart") or {}).get("buoys", []):
        old = prev_d.get(b["id"])
        if old and old["status"] == "confirmed" and b["status"] != "confirmed":
            b.clear(); b.update(old)
    for p in (tr.get("gauges") or {}).get("places", []):
        old = prev_g.get(p["name"])
        if old and old["status"] == "arrived" and (p["status"] != "arrived" or (p.get("max_m") or 0) < old["max_m"]):
            keep = p.get("max_m") if p["status"] == "arrived" else None
            p.clear(); p.update(old)
            if keep and keep > old["max_m"]:
                p["max_m"] = keep
    d = tr.get("dart") or {}
    # A coastal bump only counts as the tsunami arriving once ocean buoys have
    # confirmed one. Before that it is shown as an unconfirmed bump: harbours,
    # fjords and straits slosh by 10+ cm on their own (2026 live events: Seward
    # and Port Angeles, 2-3 h after the forecast, no buoy confirmation).
    if not any(b["status"] == "confirmed" for b in d.get("buoys", [])):
        for p in (tr.get("gauges") or {}).get("places", []):
            if p["status"] == "arrived":
                p["status"] = "bump"
    if d.get("buoys"):
        conf = [b for b in d["buoys"] if b["status"] == "confirmed"]
        d["confirmed"] = len(conf)
        amps = [b["amplitude_m"] for b in conf if b.get("amplitude_m") is not None]
        d["max_amplitude_m"] = max(amps) if amps else None
        # A restored buoy is not in this cycle's fresh assessment, so rebuild the
        # summary the CONFIRMED text and the report name the buoy from.
        if conf:
            first = min(conf, key=lambda r: r["known_by_h"] if r.get("known_by_h") is not None else 1e9)
            d["first_confirmation"] = {
                "buoy": first["id"], "name": first.get("name"),
                "known_by_utc": first.get("known_by_utc"),
                "known_by_h": first.get("known_by_h"),
                "amplitude_m": first.get("amplitude_m"),
            }
        else:
            d["first_confirmation"] = None
    g = tr.get("gauges") or {}
    if g.get("places"):
        arr = [p for p in g["places"] if p["status"] == "arrived"]
        g["arrived"] = len(arr)
        g["max_m"] = max((p["max_m"] for p in arr), default=None)
    # research: wave-size estimate from buoy amplitude (shadow test, never texted)
    try:
        import wave_size
        ws = wave_size.forecast(ev["lat"], ev["lon"], tr.get("forecast"), (tr.get("dart") or {}).get("buoys"))
        if ws:
            tr["wave_size"] = ws
    except Exception as e:
        log.warning(f"wave-size estimate failed for {ev['usgs_id']}: {e}")
    tr["updated_utc"] = now.isoformat()
    tr["version"] = TRACKER_VERSION

    # ── stage and alerts ────────────────────────────────────────────
    d = tr.get("dart") or {}
    g = tr.get("gauges") or {}
    eid = ev["usgs_id"]
    if d.get("confirmed"):
        tr["stage"] = "confirmed"
        due.append((f"confirmed:{eid}", "confirmed", ev))
    else:
        # 'possible' (slow standard-mode data) does not block the stand-down: in the
        # 2006-2025 backtest every one of those on quiet days was false.
        done = [b for b in d.get("buoys", []) if b["status"] == "no_signal"]
        if len(done) >= NO_TSUNAMI_MIN_BUOYS:
            tr["stage"] = "no_tsunami"
            due.append((f"no_tsunami:{eid}", "no_tsunami", ev))
        else:
            tr.setdefault("stage", "quake")
    arrived = [p for p in g.get("places", []) if p["status"] == "arrived"]
    if arrived:
        tr["stage"] = "arriving"
        for grp in ("hawaii", "west_coast", "alaska", "pacific_islands"):
            first = [p for p in arrived if p.get("group") == grp]
            if first:
                p = min(first, key=lambda x: x["arrival_h"])
                due.append((f"arrived:{eid}:{grp}", "arrived", (ev, p)))
    return due


def serialisable(ev):
    tr = ev.get("tracker")
    if tr:
        tr.pop("_tt", None)
    return ev


def run(queue, now=None):
    """Update every event young enough to track; return alerts due."""
    now = now or datetime.now(timezone.utc)
    due = []
    for ev in queue.get("events", []):
        if not ev.get("quake_utc") or ev.get("lat") is None:
            continue
        if _age_h(ev, now) > TRACK_HOURS:
            continue
        try:
            due += update(ev, now)
        except Exception as e:
            log.warning(f"tracker failed for {ev.get('usgs_id')}: {e}")
        serialisable(ev)
    return due
