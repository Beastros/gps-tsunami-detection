"""
Live DART confirmation stage
============================
While an event is active, watch the deep-ocean pressure buoys (NOAA DART) in
the time window when the tsunami should reach each one, using only data that
already exists (no look-ahead), and report:

  waiting     the wave is not due at this buoy yet (with ETA)
  watching    inside the window, nothing above threshold so far
  confirmed   wave seen in the buoy's own rapid event-mode data (its on-board
              tsunami trigger fired): onset time, amplitude
  possible    above threshold only in slow standard-mode data (15-min samples,
              sent every 6 h). Shown on the dashboard, never pushed: in the
              2006-2025 backtest these were 25 of 25 false on quiet days.
  no_signal   window has passed with nothing above threshold
  no_data     buoy not reporting

Method per buoy:
  * Predicted arrival from tsunami_travel (real ocean depth, ~20 min typical
    error). Window = [arrival - max(20 min, 6%), arrival + 90 min], never before
    the seismic surface waves have passed the buoy.
  * Tide: five constituents + offset + trend fitted to the 7 days BEFORE the
    quake, then extrapolated (live, there is no "after").
  * Baseline: median residual over the 2 h before the window opens, so slow
    tide-extrapolation drift cancels.
  * Threshold: the largest excursion the same operation produces on 48 h of
    pre-quake data (pseudo-windows every hour), x 1.2, and at least 2 cm.
    Two samples must exceed it.
  * DARTs report 15-minute data every 6 h in standard mode, and switch to
    1-minute data sent within minutes when a wave trips their on-board trigger.
    'data_latency' says which applies, so lead times are honest.

Data: https://www.ndbc.noaa.gov (public, no key).
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np

import dart_checker as DC

WINDOW_BEFORE_MIN = 20.0
WINDOW_BEFORE_FRAC = 0.06
WINDOW_AFTER_MIN = 90.0
BASELINE_H = 2.0
MIN_AMP_M = 0.02
NULL_FACTOR = 1.2
MIN_EXCEED = 2
MAX_ARRIVAL_H = 16.0
MAX_BUOYS = 12
STANDARD_MODE_LATENCY_H = 6.0     # 15-min data are sent 4x a day
EVENT_MODE_LATENCY_MIN = 5.0
DART_LIVE_FROZEN = "2026-12-02"
MAX_PLAUSIBLE_M = 5.0     # amendment 2026-12-03: treat larger excursions as data spikes


def parse_with_type(text):
    rows = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        p = line.split()
        if len(p) < 8:
            continue
        try:
            y, mo, d, h, mi, s = (int(float(x)) for x in p[:6])
            typ, height = int(float(p[6])), float(p[7])
        except ValueError:
            continue
        if height >= 9000 or height <= 0:
            continue
        if y < 100:
            y += 2000
        rows.append((datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc), height, typ))
    rows.sort(key=lambda r: r[0])
    return rows


def fetch_series(buoy_id, start, end):
    """(time, height, type) rows between start and end from realtime/archive files."""
    urls = [f"{DC.NDBC}/data/realtime2/{buoy_id}.dart"]
    for y, m in sorted({(start.year, start.month), (end.year, end.month)}):
        urls.append(f"{DC.NDBC}/data/dart/{DC.MONTHS[m - 1]}/{buoy_id}{m}{y}.txt.gz")
        urls.append(f"{DC.NDBC}/data/historical/dart/{buoy_id}t{y}.txt.gz")
    rows = {}
    for url in urls:
        text = DC._get_text(url)
        if not text:
            continue
        for t, h, typ in parse_with_type(text):
            if start <= t <= end:
                rows[t] = (h, typ)
        if rows and min(rows) <= start + timedelta(hours=6) and max(rows) >= end - timedelta(hours=1):
            break
    return [(t, h, typ) for t, (h, typ) in sorted(rows.items())]


def _resid(series, quake):
    t = np.array([(ts - quake).total_seconds() / 3600 for ts, _, _ in series])
    h = np.array([v for _, v, _ in series])
    typ = np.array([k for _, _, k in series])
    pre = t < -10 / 60
    if pre.sum() < 60 or t[pre].min() > -48:
        return None
    coef, *_ = np.linalg.lstsq(DC._design(t[pre]), h[pre], rcond=None)
    return t, h - DC._design(t) @ coef, typ


def _null_threshold(t, r, win_len_h):
    """Largest |r - baseline| the live operation produces on pre-quake data."""
    exc = []
    for t0 in np.arange(-48.0, -win_len_h - 0.5, 1.0):
        b = (t >= t0 - BASELINE_H) & (t < t0)
        w = (t >= t0) & (t <= t0 + win_len_h)
        if b.sum() >= 3 and w.sum() >= 2:
            exc.append(float(np.max(np.abs(r[w] - np.median(r[b])))))
    if len(exc) < 12:
        return None
    return max(MIN_AMP_M, NULL_FACTOR * max(exc))


def assess_buoy(buoy, arrival_h, quake, now, series):
    dist = DC.haversine_km(buoy.get("_epi_lat", 0), buoy.get("_epi_lon", 0), buoy["lat"], buoy["lon"])
    before_h = max(WINDOW_BEFORE_MIN / 60, WINDOW_BEFORE_FRAC * arrival_h)
    surface_h = dist / DC.SURFACE_WAVE_KMS / 3600 + 10 / 60
    w0 = max(arrival_h - before_h, surface_h)
    w1 = arrival_h + WINDOW_AFTER_MIN / 60
    out = {"id": buoy["id"], "name": buoy.get("name", ""), "lat": buoy["lat"], "lon": buoy["lon"],
           "distance_km": round(dist), "predicted_arrival_h": round(arrival_h, 2),
           "predicted_arrival_utc": (quake + timedelta(hours=arrival_h)).isoformat(),
           "window_utc": [(quake + timedelta(hours=w0)).isoformat(), (quake + timedelta(hours=w1)).isoformat()]}
    now_h = (now - quake).total_seconds() / 3600
    if now_h < w0:
        return {**out, "status": "waiting", "eta_min": round((arrival_h - now_h) * 60)}
    if not series:
        return {**out, "status": "no_data"}
    rr = _resid(series, quake)
    if rr is None:
        return {**out, "status": "no_data", "reason": "under 48 h of pre-quake data"}
    t, r, typ = rr
    thr = _null_threshold(t, r, w1 - w0)
    if thr is None:
        return {**out, "status": "no_data", "reason": "pre-quake record too gappy"}
    b = (t >= w0 - BASELINE_H) & (t < w0)
    if b.sum() < 3:
        return {**out, "status": "no_data", "reason": "no data just before the window"}
    base = float(np.median(r[b]))
    w = (t >= w0) & (t <= min(w1, now_h))
    x = r[w] - base
    out.update({"threshold_m": round(thr, 4), "samples_in_window": int(w.sum()),
                "event_mode_in_window": bool(np.any(typ[w] != 1))})
    if w.sum() == 0:
        return {**out, "status": "watching" if now_h < w1 else "no_data"}
    peak = float(np.max(np.abs(x)))
    above = np.abs(x) >= thr
    out["peak_m"] = round(peak, 4)
    if peak > MAX_PLAUSIBLE_M:
        # archive and realtime files carry occasional spikes of 10-30 m; no tsunami
        # has measured more than ~2 m at a DART (Tohoku 2011, 1.9 m)
        return {**out, "status": "no_data", "reason": f"implausible {peak:.1f} m spike in the data"}
    if above.sum() >= MIN_EXCEED:
        k = np.nonzero(above)[0]
        i_on = int(k[MIN_EXCEED - 1])            # time the second exceedance is recorded
        tw, typw = t[w], typ[w]
        fast = bool(typw[i_on] != 1)
        onset_h = float(tw[int(k[0])])
        known_h = float(tw[i_on]) + (EVENT_MODE_LATENCY_MIN / 60 if fast else STANDARD_MODE_LATENCY_H)
        return {**out, "status": "confirmed" if fast else "possible", "amplitude_m": round(peak, 3),
                "onset_utc": (quake + timedelta(hours=onset_h)).isoformat(),
                "known_by_utc": (quake + timedelta(hours=known_h)).isoformat(),
                "known_by_h": round(known_h, 2),
                "data_latency": "event mode (minutes)" if fast else "standard mode (up to 6 h)"}
    return {**out, "status": "watching" if now_h < w1 else "no_signal"}


def assess(quake_utc, epi_lat, epi_lon, now=None, tt=None, fetch=fetch_series):
    """Status of every DART the wave reaches within MAX_ARRIVAL_H, as of `now`."""
    import tsunami_travel as T
    quake = DC._parse_utc(quake_utc)
    now = now or datetime.now(timezone.utc)
    tt = tt or T.TravelTimes.from_quake(epi_lat, epi_lon)
    cands = []
    for b in DC.DART_BUOYS:
        a = tt.arrival_h(b["lat"], b["lon"], snap_km=30)
        if a is not None and 0.2 <= a <= MAX_ARRIVAL_H:
            cands.append((a, {**b, "_epi_lat": epi_lat, "_epi_lon": epi_lon}))
    cands.sort(key=lambda x: x[0])
    rows = []
    for a, b in cands[:MAX_BUOYS]:
        series = []
        if now >= quake + timedelta(hours=max(0.0, a - 1.5)):
            series = fetch(b["id"], quake - timedelta(days=7, hours=2), min(now, quake + timedelta(hours=a + 2)))
        rows.append(assess_buoy(b, a, quake, now, series))
    conf = [r for r in rows if r["status"] == "confirmed"]
    first = min(conf, key=lambda r: r["known_by_h"]) if conf else None
    return {
        "version": "dart-live-1", "frozen": DART_LIVE_FROZEN, "as_of_utc": now.isoformat(),
        "buoys": rows,
        "confirmed": len(conf),
        "first_confirmation": None if not first else {
            "buoy": first["id"], "name": first["name"], "known_by_utc": first["known_by_utc"],
            "known_by_h": first["known_by_h"], "amplitude_m": first["amplitude_m"]},
        "max_amplitude_m": max((r["amplitude_m"] for r in conf), default=None),
        "next_due": next(({"buoy": r["id"], "name": r["name"], "eta_min": r["eta_min"]}
                          for r in rows if r["status"] == "waiting"), None),
    }
