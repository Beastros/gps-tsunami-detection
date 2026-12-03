"""
Wave-size forecast from deep-ocean buoy amplitude (SHADOW TEST, not validated)
==============================================================================
Model M1 from studies/wave_size_study.py, fitted on 28 Pacific tsunamis
2006-2025 (NCEI tide-gauge maxima vs the frozen live DART stage):

    H_place = A_buoy * 10^(c + d * log10(R_place / R_buoy) + s_place)

A_buoy is the amplitude at the confirmed buoy whose direction from the
epicentre is closest to the place's; R is distance from the epicentre;
s_place a shrunk site term (Crescent City, Kahului and Hilo run high).

Why shadow: the pre-registered test (leave one event out, 272 place-event
pairs) found M1 no better than magnitude alone overall (median factor error
1.62 vs 1.62), so by the rule fixed beforehand it does not go live. For waves
of 0.5 m or more it did much better (1.61 vs 2.91, 7 events), but that was
noticed after the fact. So it runs on every live event, is shown in the report
as an untested estimate, is never texted, and the scoreboard grades it on new
events. Prospective rule (frozen 2026-12-03): it may go live once 5 new events
have a measured wave >= 0.3 m at a forecast place, if on those its median
factor error is <= 2 and >= 50% are within a factor of 2.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

MODEL_FILE = Path(__file__).resolve().parent / "data" / "wave_size_model.json"
FAR_KM = 1000.0
MAX_BUOY_M = 5.0
CLASSES = ((0.3, "small (under 0.3 m)"), (1.0, "advisory level (0.3-1 m)"), (99, "warning level (over 1 m)"))


def _km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


def _az(lat1, lon1, lat2, lon2):
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    return math.degrees(math.atan2(math.sin(dl) * math.cos(p2),
                                   math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl))) % 360


def size_class(h: float) -> str:
    return next(lbl for lim, lbl in CLASSES if h < lim)


def load_model() -> dict | None:
    try:
        return json.loads(MODEL_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def forecast(lat: float, lon: float, forecast_rows: list, buoys: list, model: dict | None = None) -> dict | None:
    """Per-place estimate from the buoys confirmed so far, or None if none confirmed."""
    model = model or load_model()
    conf = [b for b in buoys or [] if b.get("status") == "confirmed" and b.get("amplitude_m")
            and b["amplitude_m"] <= MAX_BUOY_M and b.get("lat") is not None]
    if not model or not conf:
        return None
    out = []
    for p in forecast_rows or []:
        if p.get("lat") is None or p.get("arrival_h") is None:
            continue
        R_p = _km(lat, lon, p["lat"], p["lon"])
        if R_p < FAR_KM:
            continue
        az_p = _az(lat, lon, p["lat"], p["lon"])
        b = min(conf, key=lambda b: abs((_az(lat, lon, b["lat"], b["lon"]) - az_p + 180) % 360 - 180))
        R_b = max(_km(lat, lon, b["lat"], b["lon"]), 50.0)
        h = b["amplitude_m"] * 10 ** (model["c"] + model["d"] * math.log10(R_p / R_b) + model["site"].get(p["name"], 0.0))
        out.append({"name": p["name"], "group": p.get("group"), "estimate_m": round(h, 2),
                    "range_m": [round(h / 2, 2), round(h * 2, 2)], "class": size_class(h),
                    "buoy": b["id"], "buoy_amplitude_m": b["amplitude_m"]})
    out.sort(key=lambda r: -r["estimate_m"])
    return {"status": "shadow test (not validated, never texted)", "model": "M1 (studies/wave_size_study.py)",
            "places": out, "places_top": [{k: r[k] for k in ("name", "estimate_m")} for r in out[:3]]}
