"""
Wave-size forecast from deep-ocean buoy amplitude: fit and honest validation
============================================================================
Question: once DART buoys have confirmed a tsunami, how well can their
open-ocean amplitude predict the largest wave at a US tide gauge?

Data (studies/lab/wave_size_data.py -> data/wave_size_data.json):
  every NCEI Pacific earthquake tsunami 2006-2025 (M>=7.0) with a tide-gauge
  record at one of our 29 forecast places; the frozen live DART stage run as of
  quake + 16 h; NCEI maximum water height at each place.

Rules fixed BEFORE looking at any fit (2026-12-03):
  * far field only: place more than 1000 km from the epicentre
  * a buoy amplitude counts for a place only if the buoy's window closed (and
    the result was known) at least 30 min before the forecast arrival there
  * models
      M0  magnitude only:  log10 H = a + b * Mw           (what the quake text knows)
      M1  buoy-scaled:     log10 H = log10 A + c + d * log10(R_place / R_buoy) + s_place
          A = amplitude at the confirmed buoy whose direction from the epicentre is
          closest to the place's; R = distance from the epicentre; s_place a site
          term shrunk toward 0 (n / (n + 3))
  * validation: leave one EVENT out (the event being predicted is never in the fit)
  * scores: median factor error 10^|log10(pred/obs)|, share within a factor of 2,
    and NOAA class accuracy (<0.3 m, 0.3-1 m, >=1 m)
  * M1 goes live (dashboard and texts as a rough size) only if it beats M0 on
    median factor error AND has >=50% within a factor of 2. Otherwise it stays here.

    python studies/wave_size_study.py data/wave_size_data.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FAR_KM = 1000.0
LEAD_MIN = 30.0
SHRINK_K = 3.0
CLASSES = (0.3, 1.0)
OUT = ROOT / "studies" / "wave_size_results.json"


def km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


def azimuth(lat1, lon1, lat2, lon2):
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.atan2(y, x)) % 360


def pick_buoy(ev, place, arrival_h):
    """Directional buoy known >= LEAD_MIN before the forecast arrival at the place."""
    az_p = azimuth(ev["lat"], ev["lon"], place["lat"], place["lon"])
    best = None
    for b in ev["buoys"]:
        if b.get("status") != "confirmed" or not b.get("amplitude_m") or b["amplitude_m"] > 5:
            continue
        known_h = b["predicted_arrival_h"] + 1.5 + 5 / 60       # window end + event-mode latency
        if arrival_h is None or known_h > arrival_h - LEAD_MIN / 60:
            continue
        daz = abs((azimuth(ev["lat"], ev["lon"], b["lat"], b["lon"]) - az_p + 180) % 360 - 180)
        if best is None or daz < best[0]:
            best = (daz, b, known_h)
    return best


def rows_from(data, places):
    P = {p["name"]: p for p in places}
    rows = []
    for ev in data["events"]:
        for name, obs in ev["places"].items():
            p = P.get(name)
            if p is None or not obs.get("max_m") or obs["max_m"] <= 0:
                continue
            R_p = km(ev["lat"], ev["lon"], p["lat"], p["lon"])
            if R_p < FAR_KM:
                continue
            arr = (ev.get("forecast") or {}).get(name)
            pick = pick_buoy(ev, p, arr)
            row = {"event": ev["ncei_id"], "label": ev["label"], "mag": ev["mag"], "place": name,
                   "obs_m": obs["max_m"], "R_place_km": R_p, "arrival_h": arr}
            if pick:
                daz, b, known_h = pick
                row.update({"buoy": b["id"], "A_m": b["amplitude_m"], "daz": round(daz),
                            "R_buoy_km": km(ev["lat"], ev["lon"], b["lat"], b["lon"]),
                            "lead_h": round(arr - known_h, 2)})
            rows.append(row)
    return rows


def fit_m0(train):
    X = np.array([[1.0, r["mag"]] for r in train])
    y = np.array([math.log10(r["obs_m"]) for r in train])
    return np.linalg.lstsq(X, y, rcond=None)[0]


def pred_m0(coef, r):
    return 10 ** (coef[0] + coef[1] * r["mag"])


def _m1_x(r):
    return math.log10(r["R_place_km"] / max(r["R_buoy_km"], 50.0))


def fit_m1(train):
    tr = [r for r in train if "A_m" in r]
    if len(tr) < 4:
        return None
    y = np.array([math.log10(r["obs_m"] / r["A_m"]) for r in tr])
    X = np.array([[1.0, _m1_x(r)] for r in tr])
    coef = np.linalg.lstsq(X, y, rcond=None)[0]
    res = y - X @ coef
    site = {}
    for r, e in zip(tr, res):
        site.setdefault(r["place"], []).append(e)
    site = {k: float(np.sum(v) / (len(v) + SHRINK_K)) for k, v in site.items()}
    return {"c": float(coef[0]), "d": float(coef[1]), "site": site, "n": len(tr)}


def pred_m1(m, r):
    if m is None or "A_m" not in r:
        return None
    return r["A_m"] * 10 ** (m["c"] + m["d"] * _m1_x(r) + m["site"].get(r["place"], 0.0))


def cls(h):
    return 0 if h < CLASSES[0] else 1 if h < CLASSES[1] else 2


def scores(pairs):
    pairs = [(p, o) for p, o in pairs if p]
    if not pairs:
        return {"n": 0}
    f = np.array([10 ** abs(math.log10(p / o)) for p, o in pairs])
    lr = np.array([math.log10(p / o) for p, o in pairs])
    return {"n": len(pairs), "median_factor": round(float(np.median(f)), 2),
            "within_x2": round(float(np.mean(f <= 2)), 2), "within_x3": round(float(np.mean(f <= 3)), 2),
            "bias_log10": round(float(np.mean(lr)), 3),
            "class_accuracy": round(float(np.mean([cls(p) == cls(o) for p, o in pairs])), 2),
            "big_waves_n": int(sum(o >= CLASSES[0] for _, o in pairs)),
            "big_waves_flagged": int(sum(o >= CLASSES[0] and p >= CLASSES[0] for p, o in pairs)),
            "false_big": int(sum(o < CLASSES[0] and p >= CLASSES[0] for p, o in pairs))}


def main(path):
    data = json.loads(Path(path).read_text())
    places = json.loads((ROOT / "data" / "forecast_places.json").read_text())["places"]
    rows = rows_from(data, places)
    events = sorted({r["event"] for r in rows})
    p0, p1, both = [], [], []
    detail = []
    for e in events:
        train = [r for r in rows if r["event"] != e]
        test = [r for r in rows if r["event"] == e]
        c0, m1 = fit_m0(train), fit_m1(train)
        for r in test:
            a, b = pred_m0(c0, r), pred_m1(m1, r)
            p0.append((a, r["obs_m"]))
            if b is not None:
                p1.append((b, r["obs_m"]))
                both.append((a, b, r["obs_m"]))
            detail.append({**{k: r.get(k) for k in ("label", "place", "obs_m", "A_m", "buoy", "lead_h")},
                           "m0_m": round(a, 3), "m1_m": None if b is None else round(b, 3)})
    s0_all = scores(p0)
    s0_same = scores([(a, o) for a, _, o in both])
    s1 = scores(p1)
    full = fit_m1(rows)
    go = bool(s1.get("n") and s1["median_factor"] < s0_same["median_factor"] and s1["within_x2"] >= 0.5)
    res = {"rules_frozen": "2026-12-03", "n_events": len(events), "n_rows": len(rows),
           "n_rows_with_buoy": len(p1),
           "M0_all_rows": s0_all, "M0_same_rows_as_M1": s0_same, "M1": s1,
           "decision": "ship M1 (rough size, factor-of-2 class)" if go else "do not ship: M1 not good enough",
           "go_live": go, "model": full,
           "rows": detail}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k not in ("rows", "model")}, indent=1))
    if full:
        print("full fit: c=%.3f d=%.3f, sites %s" % (full["c"], full["d"],
                                                       {k: round(v, 2) for k, v in full["site"].items()}))
    return res


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "data" / "wave_size_data.json")
