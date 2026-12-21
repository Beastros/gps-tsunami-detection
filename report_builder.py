"""
Event reports
=============
Builds reports/<usgs_id>.json for every processed event (and reports/index.json),
read by report.html. Each report answers: did the system see a tsunami, and how
much warning would that have given before the wave reached each coast?

Times in a report are hours after the earthquake.
  quake_alert_h     when the pipeline queued the quake and sent the quake alert
                    (if a phone alert was recorded) - the earliest possible warning
  signal_h          when the ionospheric signal was in the data (v7 front, else v5)
  result_h          when the pipeline produced its first result for the event
  gauges            observed wave arrival at each NOAA tide gauge, plus an
                    estimated arrival from ocean-depth travel time. When the
                    live tracker has run, "observed" means that gauge reached
                    status arrived. The research scorer is used only if the
                    tracker has no gauge list.
  preparedness      for each gauge: arrival minus each of the times above
                    (positive = warning before the wave arrived)

    python report_builder.py            # rebuild every report
    python report_builder.py <usgs_id>  # one event
"""

from __future__ import annotations

import json
import logging
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

log = logging.getLogger(__name__)

REPORT_DIR = Path("reports")
NOAA_API = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
GAUGES = {
    "hilo":   {"name": "Hilo, HI", "id": "1617760", "lat": 19.730, "lon": -155.055},
    "midway": {"name": "Midway Atoll", "id": "1619910", "lat": 28.212, "lon": -177.360},
    "wake":   {"name": "Wake Island", "id": "1890000", "lat": 19.290, "lon": 166.618},
    "pago":   {"name": "Pago Pago, AS", "id": "1770000", "lat": -14.280, "lon": -170.690},
}
TSUNAMI_SPEED_MS = 200.0


def _hav_km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(min(1.0, h)))


def _utc(s):
    if not s:
        return None
    dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hours(t, q):
    return None if t is None else round((t - q).total_seconds() / 3600, 3)


def _gauge_series(gid: str, q: datetime) -> dict | None:
    """Water level minus tide prediction, 6-min, from -2 h to +24 h."""
    b = (q - timedelta(hours=2)).strftime("%Y%m%d %H:%M")
    e = (q + timedelta(hours=24)).strftime("%Y%m%d %H:%M")
    base = {"application": "gps_tsunami_detector", "begin_date": b, "end_date": e, "station": gid,
            "time_zone": "gmt", "units": "metric", "format": "json", "datum": "MSL"}
    try:
        wl = requests.get(NOAA_API, params={**base, "product": "water_level"}, timeout=30).json().get("data") or []
        pr = requests.get(NOAA_API, params={**base, "product": "predictions", "interval": "6"},
                          timeout=30).json().get("predictions") or []
    except Exception as ex:
        log.debug("gauge %s fetch failed: %s", gid, ex)
        return None
    pmap = {p["t"]: float(p["v"]) for p in pr if p.get("v") not in (None, "")}
    t_h, res = [], []
    for row in wl:
        try:
            v = float(row["v"])
        except (TypeError, ValueError, KeyError):
            continue
        if row["t"] not in pmap:
            continue
        ts = datetime.strptime(row["t"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        t_h.append(round((ts - q).total_seconds() / 3600, 3))
        res.append(round(v - pmap[row["t"]], 3))
    return {"t_h": t_h, "residual_m": res} if t_h else None


TRACKER_PLACE = {"hilo": "Hilo", "midway": "Midway", "wake": "Wake Island", "pago": "Pago Pago"}


def tracker_gauge_places(tracker: dict | None) -> list[dict]:
    """Live coastal gauge rows, or an empty list if the tracker has not run."""
    return list(((tracker or {}).get("gauges") or {}).get("places") or [])


def apply_tracker_gauge_truth(gauges: dict, tracker: dict | None) -> bool | None:
    """Overwrite report gauge observations with the live tracker.

    The research scorer flags a gauge from raw water level, so ordinary tide
    can look like a 5 cm wave hours after the forecast arrival. The tracker
    detides the series, watches the arrival window, and requires two
    consecutive samples over threshold. A coastal arrival also has to survive
    the buoy-confirmation rule: an unconfirmed bump is not an observed tsunami.

    Returns True/False when tracker gauges exist, else None so the caller can
    keep the scorer result.
    """
    places = tracker_gauge_places(tracker)
    if not places:
        return None
    by_name = {p.get("name"): p for p in places}
    for key, g in gauges.items():
        place = by_name.get(TRACKER_PLACE[key]) or {}
        arrived = place.get("status") == "arrived"
        g["observed"] = arrived
        g["obs_arrival_h"] = place.get("arrival_h") if arrived else None
        g["obs_amplitude_m"] = place.get("max_m") if arrived else None
    return any(p.get("status") == "arrived" for p in places)


def _tracker(ev: dict, prev: dict, compute: bool) -> dict | None:
    """Forecast / DART / gauge tracker for the report: live copy if the event is
    being tracked, else the previous report's, else computed once after the fact."""
    import event_tracker
    if ev.get("tracker", {}).get("forecast") and ev["tracker"].get("version") == event_tracker.TRACKER_VERSION:
        tr = ev["tracker"]
    elif (prev.get("tracker") or {}).get("forecast") and prev["tracker"].get("version") == event_tracker.TRACKER_VERSION:
        return prev["tracker"]
    elif compute:
        import copy
        e2 = copy.deepcopy(ev)
        e2.pop("tracker", None)
        q = _utc(ev["quake_utc"])
        try:
            event_tracker.update(e2, now=min(datetime.now(timezone.utc), q + timedelta(hours=event_tracker.TRACK_HOURS)))
        except Exception as ex:
            log.warning("tracker backfill %s failed: %s", ev["usgs_id"], ex)
            return None
        event_tracker.serialisable(e2)
        tr = e2["tracker"]
    else:
        return None
    d, g = tr.get("dart") or {}, tr.get("gauges") or {}
    keep_b = ("id", "name", "lat", "lon", "status", "predicted_arrival_utc", "predicted_arrival_h", "amplitude_m",
              "peak_m", "threshold_m", "onset_utc", "known_by_utc", "known_by_h", "data_latency", "eta_min", "distance_km",
              "reason")
    keep_p = ("name", "state", "group", "status", "predicted_arrival_utc", "predicted_arrival_h", "arrival_utc",
              "arrival_h", "max_m", "peak_m", "error_min", "threshold_m", "reason")
    return {
        "stage": tr.get("stage"), "updated_utc": tr.get("updated_utc"), "version": tr.get("version"),
        "forecast_error_min": tr.get("forecast_error_min"),
        "forecast": [{k: r.get(k) for k in ("name", "state", "group", "lat", "lon", "arrival_h", "arrival_utc")}
                     for r in tr.get("forecast", [])],
        "dart": {"confirmed": d.get("confirmed"), "first_confirmation": d.get("first_confirmation"),
                 "max_amplitude_m": d.get("max_amplitude_m"), "as_of_utc": d.get("as_of_utc"),
                 "buoys": [{k: b.get(k) for k in keep_b} for b in d.get("buoys", [])]},
        "gauges": {"arrived": g.get("arrived"), "max_m": g.get("max_m"), "as_of_utc": g.get("as_of_utc"),
                   "places": [{k: p.get(k) for k in keep_p} for p in g.get("places", [])]},
    }


def _wave_size(ev: dict, tracker: dict | None) -> dict | None:
    live = (ev.get("tracker") or {}).get("wave_size")
    if live or not tracker:
        return live
    try:
        import wave_size
        return wave_size.forecast(ev["lat"], ev["lon"], tracker.get("forecast"), (tracker.get("dart") or {}).get("buoys"))
    except Exception as ex:
        log.debug("wave size %s: %s", ev.get("usgs_id"), ex)
        return None


def _alert_times(uid: str) -> dict:
    try:
        st = json.loads(Path("alert_state.json").read_text(encoding="utf-8")).get("sent", {})
    except Exception:
        return {}
    out = {}
    for k, v in st.items():
        if k == f"queued:{uid}":
            out["quake_alert"] = v
        elif k == f"confirmed:{uid}":
            out["confirmed_alert"] = v
        elif k == f"no_tsunami:{uid}":
            out["no_tsunami_alert"] = v
        elif k.startswith(f"arrived:{uid}:"):
            out.setdefault("arrival_alerts", []).append({"group": k.split(":")[-1], "when": v})
        elif k.startswith(f"result:{uid}:"):
            out.setdefault("result_alerts", []).append({"key": k.split(":", 2)[2], "when": v})
    return out


def build(ev: dict, fetch_gauges: bool = True) -> dict:
    uid = ev["usgs_id"]
    q = _utc(ev["quake_utc"])
    p = ev.get("prediction") or {}
    s = ev.get("score") or {}
    v7 = p.get("v7") or {}
    v6 = p.get("v6") or {}
    det = p.get("detection") or {}

    signal_h, signal_src = None, None
    if v7.get("detected") and v7.get("first_front_h") is not None:
        signal_h, signal_src = v7["first_front_h"], "v7 front"
    elif v6.get("detected") and v6.get("onset_post_h") is not None:
        signal_h, signal_src = v6["onset_post_h"], "v6 moveout"
    result_utc = _utc(ev.get("first_result_utc") or p.get("run_utc") or ev.get("detector_run_utc"))
    queued_utc = _utc(ev.get("queued_utc") or ev.get("detected_utc"))

    prev = {}
    rp = REPORT_DIR / f"{uid}.json"
    if rp.exists():
        try:
            prev = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            prev = {}

    # alert_state.json forgets sends after 14 days: keep the times the report already recorded
    alerts = {**(prev.get("alerts") or {}), **_alert_times(uid)}
    quake_alert_utc = _utc(alerts.get("quake_alert"))

    tracker = _tracker(ev, prev, fetch_gauges)
    fc = {r["name"]: r for r in (tracker or {}).get("forecast", [])}
    gauges = {}
    gnet = s.get("gauge_network") or {}
    for key, g in GAUGES.items():
        d = _hav_km(ev["lat"], ev["lon"], g["lat"], g["lon"])
        obs = gnet.get(key) or {}
        series = (prev.get("gauges", {}).get(key) or {}).get("series")
        if series is None and fetch_gauges and (datetime.now(timezone.utc) - q) > timedelta(hours=3):
            series = _gauge_series(g["id"], q)
        gauges[key] = {
            **g, "dist_km": round(d),
            "est_arrival_h": (fc.get(TRACKER_PLACE[key], {}).get("arrival_h")
                              or round(d * 1000 / TSUNAMI_SPEED_MS / 3600, 2)),
            "est_basis": "ocean-depth travel time" if fc.get(TRACKER_PLACE[key], {}).get("arrival_h") else "distance / 200 m/s",
            "observed": bool(obs.get("signal")),
            "obs_arrival_h": obs.get("arrival_h"),
            "obs_amplitude_m": obs.get("amplitude_m"),
            "series": series,
        }
    live_observed = apply_tracker_gauge_truth(gauges, tracker)

    def lead(arr_h, t_h):
        return None if arr_h is None or t_h is None else round((arr_h - t_h) * 60)

    times = {
        "quake_alert_h": _hours(quake_alert_utc, q),
        "queued_h": _hours(queued_utc, q),
        "signal_h": signal_h, "signal_source": signal_src,
        "result_h": _hours(result_utc, q),
    }
    if times["result_h"] is not None and times["result_h"] > 48 and not ev.get("first_result_utc"):
        times["result_h"] = None
        times["result_note"] = "reprocessed later; original run time not recorded"
    if times["queued_h"] is not None and times["queued_h"] > 48:
        times["queued_h"] = None
    prep = {}
    for key, g in gauges.items():
        arr = g["obs_arrival_h"] if g["observed"] else g["est_arrival_h"]
        prep[key] = {
            "arrival_h": arr, "arrival_basis": "observed" if g["observed"] else "estimated",
            "quake_alert_lead_min": lead(arr, times["quake_alert_h"] or times["queued_h"]),
            "signal_lead_min": lead(arr, times["signal_h"]),
            "result_lead_min": lead(arr, times["result_h"]),
        }

    try:
        tec = json.loads((REPORT_DIR / f"{uid}.tec.json").read_text(encoding="utf-8"))
    except Exception:
        tec = prev.get("tec") or {}

    dres = (p.get("dart_result") or {}).get("results") or {}
    dart = [{"id": k, "name": r.get("name"), "distance_km": r.get("distance_km"),
             "detected": bool(r.get("detected")), "amplitude_m": (r.get("detection") or {}).get("amplitude_m"),
             "expected_arrival_utc": r.get("expected_arrival_utc"), "reason": r.get("reason")}
            for k, r in dres.items()]

    verdict = ("signal" if v7.get("detected") else "no_signal") if v7 else ("legacy" if p else "pending")
    report = {
        "usgs_id": uid, "built_utc": datetime.now(timezone.utc).isoformat(),
        "event": {k: ev.get(k) for k in ("place", "magnitude", "depth_km", "lat", "lon", "quake_utc",
                                          "status", "zones", "tsunamigenic_index")},
        "focal": (ev.get("focal_mechanism") or {}).get("fault_type"),
        "focal_rake_deg": (ev.get("focal_mechanism") or {}).get("rake_deg"),
        "provisional": bool(p.get("provisional")),
        "verdict": verdict,
        "tsunami_observed": (
            live_observed if live_observed is not None
            else (bool(s.get("gauge_tsunami") or s.get("any_gauge_tsunami")) if s else None)
        ),
        "detectors": {
            "v7": {k: v7.get(k) for k in ("detected", "p_value", "S", "speed_ms", "tau_min", "links_on_front",
                                         "n_links", "stations_on_front", "reason", "first_front_h")},
            "v6": {k: v6.get(k) for k in ("detected", "p_value", "best_count", "speed_ms", "reason")},
            "v5": {"detected": p.get("detected"), "pair": det.get("pair"), "post_h": det.get("post_h"),
                   "speed_ms": det.get("speed_ms"), "note": "fires on ~90% of quakes and quiet days (2016-2026 study)"},
        },
        "front_points": v7.get("front_points") or [],
        "stations": sorted(p.get("stations_processed") or []),
        "times": times, "alerts": alerts,
        "gauges": gauges, "preparedness": prep,
        "dart": dart,
        "tracker": tracker,
        "tec": tec,
        "official": ev.get("official") or prev.get("official"),
        "backfilled": bool(ev.get("backfilled")),
        "wave_size": _wave_size(ev, tracker) or prev.get("wave_size"),
        "ionosphere_live": ev.get("ionosphere_live") or prev.get("ionosphere_live"),
        "combined_confidence": p.get("combined_confidence"),
        "outcome": s.get("outcome"),
    }
    REPORT_DIR.mkdir(exist_ok=True)
    rp.write_text(json.dumps(report, separators=(",", ":")), encoding="utf-8")
    return report


def _index_tracker(tr: dict | None) -> dict:
    if not tr:
        return {}
    now = datetime.now(timezone.utc)
    fut = [r for r in tr.get("forecast", []) if r.get("arrival_utc") and _utc(r["arrival_utc"]) > now]
    nxt = min(fut, key=lambda r: r["arrival_utc"]) if fut else None
    first = min((r for r in tr.get("forecast", []) if r.get("arrival_h") is not None and r.get("group") != "pacific_islands"),
                key=lambda r: r["arrival_h"], default=None)
    d, g = tr.get("dart") or {}, tr.get("gauges") or {}
    fcn = d.get("first_confirmation") or {}
    return {"stage": tr.get("stage"), "buoys_confirmed": d.get("confirmed"),
            "buoy_max_m": d.get("max_amplitude_m"), "confirmed_h": fcn.get("known_by_h"),
            "gauge_max_m": g.get("max_m"), "gauges_arrived": g.get("arrived"),
            "first_us_place": first and first["name"], "first_us_arrival_h": first and first["arrival_h"],
            "next_place": nxt and nxt["name"], "next_arrival_utc": nxt and nxt["arrival_utc"]}


def build_all(only: str | None = None, fetch_gauges: bool = True) -> int:
    q = json.loads(Path("event_queue.json").read_text(encoding="utf-8"))
    rows, n = [], 0
    for ev in q.get("events", []):
        if only and ev["usgs_id"] != only:
            continue
        try:
            r = build(ev, fetch_gauges=fetch_gauges)
            n += 1
        except Exception as ex:
            log.warning("report %s failed: %s", ev["usgs_id"], ex)
            continue
        best = min((v for v in r["preparedness"].values() if v["arrival_basis"] == "observed"),
                   key=lambda v: v["arrival_h"], default=None)
        first = best or min(r["preparedness"].values(), key=lambda v: v["arrival_h"] or 99, default=None)
        fk = next((k for k, v in r["preparedness"].items() if v is first), None)
        rows.append({"usgs_id": ev["usgs_id"], "place": ev.get("place"), "magnitude": ev.get("magnitude"),
                     "quake_utc": ev["quake_utc"], "verdict": r["verdict"], "provisional": r["provisional"],
                     "lat": ev.get("lat"), "lon": ev.get("lon"), "depth_km": ev.get("depth_km"),
                     "fault_type": (ev.get("focal_mechanism") or {}).get("fault_type"),
                     "official_level": (r.get("official") or {}).get("highest_level"),
                     "official_first_h": (r.get("official") or {}).get("first_issued_h"),
                     "backfilled": bool(ev.get("backfilled")),
                     "tsunami_observed": r["tsunami_observed"],
                     "first_gauge": fk and r["gauges"][fk]["name"],
                     "first_arrival_h": first and first["arrival_h"],
                     "first_arrival_basis": first and first["arrival_basis"],
                     "quake_alert_lead_min": first and first["quake_alert_lead_min"],
                     "signal_lead_min": first and first["signal_lead_min"],
                     "result_lead_min": first and first["result_lead_min"],
                     **_index_tracker(r.get("tracker"))})
    if only:
        # merge the one rebuilt row into the existing index (fast path: front page updates at once)
        try:
            old = json.loads((REPORT_DIR / "index.json").read_text(encoding="utf-8")).get("events", [])
        except Exception:
            old = []
        rows = rows + [r for r in old if r["usgs_id"] not in {x["usgs_id"] for x in rows}]
    if rows:
        rows.sort(key=lambda x: x["quake_utc"], reverse=True)
        (REPORT_DIR / "index.json").write_text(json.dumps({"built_utc": datetime.now(timezone.utc).isoformat(),
                                                          "events": rows}, indent=1), encoding="utf-8")
    return n


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(build_all(sys.argv[1] if len(sys.argv) > 1 else None), "report(s) built")
