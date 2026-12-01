"""
DART ocean-pressure buoy check
===============================
Checks NOAA DART buoys near an earthquake for a tsunami signal in the water
column height record.

    from dart_checker import check_dart_network
    result = check_dart_network("2026-06-19T06:52:34Z", 52.9, 160.9)

Method, per buoy (nearest MAX_BUOYS within MAX_DISTANCE_KM of the epicenter):
  1. Fetch water column height from NOAA NDBC (realtime file, which covers about
     the last 45 days; older events fall back to NDBC's monthly/annual archives).
  2. Expected arrival = distance / 200 m/s (deep-ocean long-wave speed). The
     search window runs from 0.7x to 1.3x that time (+1.5 h), starting after the
     seismic surface waves have passed the buoy.
  3. Remove the tide: least-squares fit of the five main constituents
     (M2, S2, N2, K1, O1) plus offset and trend to 7 days of data on BOTH sides
     of the search window. The tide is interpolated across the window, never
     extrapolated: a 15-minute record extrapolated a few hours past a short fit
     drifts by several cm, which looks like a tsunami.
  4. Background = the residual in quiet periods where no tsunami can be present
     (the 24 h before the quake, and after the surface waves but before the
     earliest possible arrival).
  5. Detected when at least MIN_EXCEEDANCES samples in the window exceed
     max(SIGMA_K x background noise, CONTROL_FACTOR x largest background
     excursion, MIN_AMPLITUDE_M). Requiring two samples rejects single-sample
     spikes.

Result format (used by detector_runner.compute_dart_score and scorer.py):
  {buoys_checked, buoys_with_data, confirming_buoys, tsunami_detected,
   results: {buoy_id: {name, distance_km, has_data, detected, detection, reason}}}

Data: https://www.ndbc.noaa.gov/dart.shtml (public, no key required).
"""

from __future__ import annotations

import gzip
import json
import logging
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

log = logging.getLogger(__name__)

CATALOG_FILE = Path(__file__).parent / "dart_stations_pacific.json"
NDBC = "https://www.ndbc.noaa.gov"

# Thresholds below were set on 2026-12-01 while looking at the six 2026 live events.
# They are frozen from that date: results on later events are an independent test.
DART_PARAMS_FROZEN = "2026-12-01"

MAX_DISTANCE_KM = 9000.0
MAX_BUOYS = 10
WAVE_SPEED_MS = 200.0           # deep-ocean long-wave speed (~sqrt(g * 4 km))
SURFACE_WAVE_KMS = 3.0          # seismic surface waves; ignore data before they pass
PRE_QUAKE_HOURS = 7 * 24
POST_QUAKE_HOURS = 36
SIGMA_K = 5.0
CONTROL_FACTOR = 1.5
MIN_AMPLITUDE_M = 0.015
MIN_EXCEEDANCES = 2
MIN_PRE_POINTS = 60
MIN_POST_WINDOW_H = 3.0
HTTP_TIMEOUT = 45

# Tidal constituent periods (hours)
TIDE_PERIODS_H = {"M2": 12.4206012, "S2": 12.0, "N2": 12.65834751, "K1": 23.93447213, "O1": 25.81933871}

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _load_buoys() -> list[dict]:
    try:
        data = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        return [
            {"id": str(s["id"]), "lat": float(s["lat"]), "lon": float(s["lon"]), "name": s.get("name", "")}
            for s in data.get("stations", [])
        ]
    except Exception as e:
        log.warning(f"DART catalog unreadable ({CATALOG_FILE.name}): {e}")
        return []


DART_BUOYS = _load_buoys()


def haversine_km(la1, lo1, la2, lo2) -> float:
    p1, p2 = math.radians(la1), math.radians(la2)
    dla, dlo = p2 - p1, math.radians(lo2 - lo1)
    a = math.sin(dla / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlo / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _parse_utc(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ── Data access ────────────────────────────────────────────────────────────

def parse_dart_text(text: str) -> list[tuple[datetime, float]]:
    """Parse NDBC DART text (YY MM DD hh mm ss T HEIGHT). Skips fill values."""
    rows = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 8:
            continue
        try:
            y, mo, d, h, mi, s = (int(float(p)) for p in parts[:6])
            height = float(parts[7])
        except ValueError:
            continue
        if height >= 9000 or height <= 0:  # 9999.000 = missing
            continue
        if y < 100:
            y += 2000
        rows.append((datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc), height))
    rows.sort(key=lambda r: r[0])
    return rows


def _get_text(url: str) -> str | None:
    try:
        r = requests.get(url, timeout=HTTP_TIMEOUT)
        if r.status_code != 200 or not r.content:
            return None
        raw = r.content
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        text = raw.decode("ascii", errors="replace")
        return None if text.lstrip().startswith("<") else text
    except Exception as e:
        log.debug(f"DART fetch failed {url}: {e}")
        return None


def fetch_buoy_series(buoy_id: str, start: datetime, end: datetime) -> list[tuple[datetime, float]]:
    """Water column height between start and end, from realtime or archive files."""
    urls = [f"{NDBC}/data/realtime2/{buoy_id}.dart"]
    months = {(start.year, start.month), (end.year, end.month)}
    for y, m in sorted(months):
        urls.append(f"{NDBC}/data/dart/{MONTHS[m - 1]}/{buoy_id}{m}{y}.txt.gz")
        urls.append(f"{NDBC}/data/historical/dart/{buoy_id}t{y}.txt.gz")
    rows: dict[datetime, float] = {}
    for url in urls:
        text = _get_text(url)
        if not text:
            continue
        for t, h in parse_dart_text(text):
            if start <= t <= end:
                rows[t] = h
        if rows and min(rows) <= start + timedelta(hours=6) and max(rows) >= end - timedelta(hours=6):
            break
    return sorted(rows.items())


# ── Analysis ───────────────────────────────────────────────────────────────

def _design(hours: np.ndarray) -> np.ndarray:
    cols = [np.ones_like(hours), hours]
    for period in TIDE_PERIODS_H.values():
        w = 2 * math.pi / period
        cols += [np.cos(w * hours), np.sin(w * hours)]
    return np.column_stack(cols)


def analyse_buoy(series: list[tuple[datetime, float]], quake: datetime, dist_km: float) -> dict:
    """Detide one buoy record and look for a tsunami in the expected window."""
    if len(series) < MIN_PRE_POINTS:
        return {"has_data": bool(series), "detected": False, "detection": None,
                "reason": f"too little data ({len(series)} samples)"}
    t = np.array([(ts - quake).total_seconds() / 3600 for ts, _ in series])
    h = np.array([v for _, v in series])

    arrival_h = dist_km * 1000 / WAVE_SPEED_MS / 3600
    quiet_from_h = dist_km / SURFACE_WAVE_KMS / 3600 + 10 / 60
    start_h = max(0.7 * arrival_h - 0.25, quiet_from_h)
    end_h = 1.3 * arrival_h + 1.5
    expected = (quake + timedelta(hours=arrival_h)).isoformat()

    pre = t < -10 / 60
    after = t > end_h + 1.0          # leave 1 h of margin for the tsunami coda
    if pre.sum() < MIN_PRE_POINTS or t[pre].min() > -48:
        return {"has_data": True, "detected": False, "detection": None,
                "reason": "less than 48 h of pre-quake data for the tide fit", "expected_arrival_utc": expected}
    if after.sum() < 4 or t[after].max() < end_h + MIN_POST_WINDOW_H:
        return {"has_data": True, "detected": False, "detection": None,
                "reason": "not enough data after the arrival window yet (tide cannot be interpolated)",
                "expected_arrival_utc": expected}

    fit = pre | after
    coef, *_ = np.linalg.lstsq(_design(t[fit]), h[fit], rcond=None)
    resid = h - _design(t) @ coef

    quiet = ((t >= -24) & pre) | ((t >= quiet_from_h) & (t < start_h))
    base = resid[quiet]
    noise = float(1.4826 * np.median(np.abs(base - np.median(base)))) if base.size else 0.0
    noise = max(noise, 0.002)
    ctrl_max = float(np.max(np.abs(base))) if base.size else 0.0

    win = (t >= start_h) & (t <= end_h)
    if win.sum() < MIN_EXCEEDANCES:
        return {"has_data": True, "detected": False, "detection": None,
                "reason": "no samples in the expected arrival window", "expected_arrival_utc": expected}

    w_t, w_r = t[win], resid[win]
    i_peak = int(np.argmax(np.abs(w_r)))
    peak = float(abs(w_r[i_peak]))
    threshold = max(SIGMA_K * noise, CONTROL_FACTOR * ctrl_max, MIN_AMPLITUDE_M)
    above = np.abs(w_r) >= threshold
    detected = int(above.sum()) >= MIN_EXCEEDANCES
    detection = None
    if detected:
        i_on = int(np.argmax(above))
        detection = {
            "onset_utc": (quake + timedelta(hours=float(w_t[i_on]))).isoformat(),
            "peak_utc": (quake + timedelta(hours=float(w_t[i_peak]))).isoformat(),
            "amplitude_m": round(peak, 4),
            "sigma_score": round(peak / noise, 2),
            "noise_m": round(noise, 4),
        }
    return {
        "has_data": True,
        "evaluated": True,
        "detected": detected,
        "detection": detection,
        "peak_m": round(peak, 4),
        "noise_m": round(noise, 4),
        "background_max_m": round(ctrl_max, 4),
        "threshold_m": round(threshold, 4),
        "samples_above": int(above.sum()),
        "samples_in_window": int(win.sum()),
        "expected_arrival_utc": expected,
        "reason": "signal above threshold" if detected else
                  ("single-sample spike rejected" if above.any() else
                   f"no signal above threshold ({peak * 100:.1f} cm peak vs {threshold * 100:.1f} cm)"),
    }


def check_dart_network(quake_utc: str, epi_lat: float, epi_lon: float) -> dict:
    """Check the nearest DART buoys for a tsunami after this earthquake."""
    quake = _parse_utc(quake_utc)
    near = sorted(
        ((haversine_km(epi_lat, epi_lon, b["lat"], b["lon"]), b) for b in DART_BUOYS),
        key=lambda x: x[0],
    )
    near = [(d, b) for d, b in near if d <= MAX_DISTANCE_KM][:MAX_BUOYS]

    results: dict[str, dict] = {}
    if requests is None:
        log.warning("DART: requests not installed")
    else:
        start = quake - timedelta(hours=PRE_QUAKE_HOURS)
        end = min(quake + timedelta(hours=POST_QUAKE_HOURS), datetime.now(timezone.utc))
        for dist, b in near:
            series = fetch_buoy_series(b["id"], start, end)
            res = analyse_buoy(series, quake, dist)
            res.update({"name": b["name"], "distance_km": round(dist)})
            results[b["id"]] = res
            log.info(
                f"    DART {b['id']} ({b['name'][:28]}, {dist:.0f} km): "
                + (f"DETECTED {res['detection']['amplitude_m'] * 100:.1f} cm, "
                   f"{res['detection']['sigma_score']:.1f} sigma" if res["detected"] else res["reason"])
            )

    # Only buoys whose record could be fully analysed count. A buoy without data
    # after the arrival window yet is "not determined", never "negative".
    evaluated = sum(1 for r in results.values() if r.get("evaluated"))
    confirming = sum(1 for r in results.values() if r.get("detected"))
    return {
        "quake_utc": quake.isoformat(),
        "buoys_checked": evaluated,
        "buoys_with_data": evaluated,
        "buoys_considered": len(results),
        "confirming_buoys": confirming,
        "tsunami_detected": confirming > 0,
        "method": (f"harmonic detide (M2,S2,N2,K1,O1) interpolated across the window; >= {MIN_EXCEEDANCES} samples "
                   f"above max({SIGMA_K:g} sigma, {CONTROL_FACTOR:g}x background max, {MIN_AMPLITUDE_M * 100:g} cm)"),
        "results": results,
    }


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description="Check DART buoys after an earthquake")
    ap.add_argument("quake_utc")
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    a = ap.parse_args()
    out = check_dart_network(a.quake_utc, a.lat, a.lon)
    print(json.dumps({k: v for k, v in out.items() if k != "results"}, indent=2))
