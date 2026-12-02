"""Predicted (tsunami_travel.py) vs observed (NCEI) tsunami arrival times."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tsunami_travel as T  # noqa: E402

obs = json.loads((Path(__file__).resolve().parent.parent / "data" / "observed_arrivals.json").read_text())["arrivals"]
FAR_KM = 1000      # far-field only: near-field "arrivals" are mostly eyewitness and rupture-dominated
rows, cache = [], {}
for o in obs:
    if o["lat"] is None or o["lon"] is None or o["eq_lat"] is None or not o["travel_min"]:
        continue
    d = float(T._hav_km(o["eq_lat"], o["eq_lon"], o["lat"], o["lon"]))
    if d < FAR_KM:
        continue
    key = o["event"].split(" (")[0]
    if key not in cache:
        cache[key] = T.TravelTimes.from_quake(o["eq_lat"], o["eq_lon"])
    p = cache[key].arrival_h(o["lat"], o["lon"])
    if p is None:
        continue
    rows.append({"event": key, "location": o["location"], "country": o["country"], "dist_km": round(d),
                 "obs_min": o["travel_min"], "pred_min": round(p * 60), "err_min": round(p * 60 - o["travel_min"])})
err = np.array([r["err_min"] for r in rows])
rel = np.array([r["err_min"] / r["obs_min"] for r in rows])
print(f"{len(rows)} far-field observations (>= {FAR_KM} km) with predicted times")
print(f"error minutes: median {np.median(err):+.0f}, median |err| {np.median(np.abs(err)):.0f}, "
      f"80% within +-{np.percentile(np.abs(err), 80):.0f} min; median |relative| {100*np.median(np.abs(rel)):.1f}%")
for ev in sorted({r["event"] for r in rows}):
    e = np.array([r["err_min"] for r in rows if r["event"] == ev])
    print(f"  {ev:24s} n={len(e):3d} median err {np.median(e):+5.0f} min, median |err| {np.median(np.abs(e)):4.0f}")
us = [r for r in rows if r["country"] == "USA"]
print("\nUS sites (sample):")
for r in sorted(us, key=lambda r: (r["event"], r["obs_min"]))[:40]:
    print(f"  {r['event'][:16]:16s} {r['location'][:28]:28s} obs {r['obs_min']:4d}  pred {r['pred_min']:4d}  ({r['err_min']:+d})")
json.dump(rows, open(Path(__file__).resolve().parent / "travel_validation.json", "w"), indent=0)
