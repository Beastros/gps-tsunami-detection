"""
Live tide-gauge stage
=====================
For each forecast place with a NOAA CO-OPS tide gauge, watch the water level
around the predicted arrival and report when the tsunami actually arrives
and how big it is.

  residual = observed water level (6-min) - NOAA's own tide prediction
  baseline = median residual in the 3 h before the window opens
  window   = predicted arrival - 30 min ... + 4 h
  arrival  = first time two consecutive samples exceed
             max(10 cm, 4 x robust noise of the 24 h before the quake)

Data: https://api.tidesandcurrents.noaa.gov (public, no key).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

API = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
WINDOW_BEFORE_MIN = 30
WINDOW_AFTER_H = 4.0
BASELINE_H = 3.0
MIN_AMP_M = 0.10
NOISE_K = 4.0
GAUGE_LIVE_FROZEN = "2026-12-02"


def _get(product, station, start, end, extra=None):
    params = {"product": product, "station": station, "datum": "MSL", "units": "metric",
              "time_zone": "gmt", "format": "json", "application": "gps-tsunami-detection",
              "begin_date": start.strftime("%Y%m%d %H:%M"), "end_date": end.strftime("%Y%m%d %H:%M")}
    params.update(extra or {})
    import time
    js = None
    for attempt in range(4):            # NOAA throttles bursts; back off and retry
        try:
            r = requests.get(API, params=params, timeout=45)
            js = r.json()
            if js.get("error") and "rate" in str(js.get("error")).lower():
                raise RuntimeError(js["error"])
            if r.status_code < 500:
                break
        except Exception:
            js = None
        time.sleep(2 * (attempt + 1))
    if not js:
        return []
    key = "predictions" if product == "predictions" else "data"
    out = []
    for row in js.get(key, []) or []:
        try:
            t = datetime.strptime(row["t"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            out.append((t, float(row["v"])))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def fetch(station, start, end):
    """Residual series (time, observed - predicted tide) between start and end."""
    obs = _get("water_level", station, start, end)
    if not obs:
        return []
    import time
    time.sleep(0.3)
    pred = dict(_get("predictions", station, start, end, {"interval": "6"}))
    return [(t, v - pred[t]) for t, v in obs if t in pred]


def assess_place(place, arrival_h, quake, now, series):
    w0 = arrival_h - WINDOW_BEFORE_MIN / 60
    w1 = arrival_h + WINDOW_AFTER_H
    out = {"name": place["name"], "state": place.get("state"), "group": place.get("group"),
           "coops_id": place.get("coops_id"), "predicted_arrival_h": round(arrival_h, 2),
           "predicted_arrival_utc": (quake + timedelta(hours=arrival_h)).isoformat()}
    now_h = (now - quake).total_seconds() / 3600
    if now_h < w0:
        return {**out, "status": "waiting", "eta_min": round((arrival_h - now_h) * 60)}
    if not series:
        return {**out, "status": "no_data"}
    t = np.array([(ts - quake).total_seconds() / 3600 for ts, _ in series])
    r = np.array([v for _, v in series])
    pre = (t >= -24) & (t < 0)
    if pre.sum() < 60:
        return {**out, "status": "no_data", "reason": "gauge gap before the quake"}
    pr = r[pre]
    # noise of the de-trended residual (3-h running median removed)
    k = 30
    med = np.array([np.median(pr[max(0, i - k):i + 1]) for i in range(len(pr))])
    d = pr - med
    noise = 1.4826 * float(np.median(np.abs(d - np.median(d))))
    thr = max(MIN_AMP_M, NOISE_K * noise)
    b = (t >= w0 - BASELINE_H) & (t < w0)
    if b.sum() < 5:
        return {**out, "status": "no_data", "reason": "gauge gap before the window"}
    x = r - float(np.median(r[b]))
    w = (t >= w0) & (t <= min(w1, now_h))
    out["threshold_m"] = round(thr, 3)
    if w.sum() == 0:
        return {**out, "status": "watching" if now_h < w1 else "no_data"}
    xw, tw = x[w], t[w]
    above = np.abs(xw) >= thr
    both = above[:-1] & above[1:] if len(above) > 1 else np.array([], bool)
    peak = float(np.max(np.abs(xw)))
    out["peak_m"] = round(peak, 3)
    if both.any():
        i = int(np.argmax(both))
        return {**out, "status": "arrived", "arrival_utc": (quake + timedelta(hours=float(tw[i]))).isoformat(),
                "arrival_h": round(float(tw[i]), 2), "max_m": round(peak, 2),
                "error_min": round((float(tw[i]) - arrival_h) * 60)}
    return {**out, "status": "watching" if now_h < w1 else "none_seen"}


_NETWORK_FETCH = fetch


def assess(quake_utc, forecast_rows, now=None, fetch_fn=fetch):
    quake = datetime.fromisoformat(quake_utc.replace("Z", "+00:00"))
    now = now or datetime.now(timezone.utc)
    rows = []
    for p in forecast_rows:
        if not p.get("coops_id") or p.get("arrival_h") is None or p["arrival_h"] > 24:
            continue
        a = p["arrival_h"]
        series = []
        if now >= quake + timedelta(hours=a - WINDOW_BEFORE_MIN / 60):
            if fetch_fn is _NETWORK_FETCH:
                import time
                time.sleep(0.5)              # be gentle with NOAA's API
            series = fetch_fn(p["coops_id"], quake - timedelta(hours=26),
                              min(now, quake + timedelta(hours=a + WINDOW_AFTER_H)))
        rows.append(assess_place(p, a, quake, now, series))
    arrived = [r for r in rows if r["status"] == "arrived"]
    return {"version": "gauge-live-1", "frozen": GAUGE_LIVE_FROZEN, "as_of_utc": now.isoformat(),
            "places": rows, "arrived": len(arrived),
            "first_arrival": min(arrived, key=lambda r: r["arrival_h"]) if arrived else None,
            "max_m": max((r["max_m"] for r in arrived), default=None)}
