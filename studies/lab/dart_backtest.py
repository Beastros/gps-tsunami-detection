"""Backtest the live DART stage (dart_live.py) on past tsunamis and quiet days.

For every case the stage is run "as of" quake + 16 h, using only data recorded
by then, and the time the confirmation would have been known (data latency
included) is compared with the predicted arrival at key coastal places.
"""
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "studies"))
import dart_live as D  # noqa: E402
import regional_study as RS  # noqa: E402
import tsunami_travel as T  # noqa: E402

KEY_PLACES = ["Hilo", "Honolulu", "Crescent City", "Astoria / Seaside", "San Francisco", "Los Angeles", "Kodiak", "Pago Pago"]


def cases():
    out = []
    for day, label in RS.EVENTS:
        t0 = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
        f = RS.fdsn({"starttime": t0.isoformat(), "endtime": (t0 + timedelta(days=1)).isoformat(),
                     "minmagnitude": 7.5, "orderby": "magnitude"})[0]
        lon, lat = f["geometry"]["coordinates"][:2]
        q = datetime.fromtimestamp(f["properties"]["time"] / 1000, tz=timezone.utc)
        out.append({"id": f["id"], "label": label, "kind": "tsunami", "q": q, "lat": lat, "lon": lon})
        n = 0
        for off in (-7, 7, -14, 14):
            t = q + timedelta(days=off)
            if RS.fdsn({"starttime": (t - timedelta(days=2)).isoformat(),
                        "endtime": (t + timedelta(days=2)).isoformat(), "minmagnitude": 6.5}):
                continue
            out.append({"id": f"q{off:+d}_{f['id']}", "label": f"quiet {off:+d} d ({label})", "kind": "quiet",
                        "q": t, "lat": lat, "lon": lon})
            n += 1
            if n >= 2:
                break
    return out


summary = []
for c in cases():
    t0 = time.time()
    tt, rows = T.forecast(c["lat"], c["lon"], c["q"].isoformat())
    res = D.assess(c["q"].isoformat(), c["lat"], c["lon"], now=c["q"] + timedelta(hours=16), tt=tt)
    st = {}
    for b in res["buoys"]:
        st[b["status"]] = st.get(b["status"], 0) + 1
    fc = res["first_confirmation"]
    leads = {}
    if fc:
        for r in rows:
            if r["name"] in KEY_PLACES and r["arrival_h"] is not None:
                leads[r["name"]] = round((r["arrival_h"] - fc["known_by_h"]) * 60)
    row = {"id": c["id"], "label": c["label"], "kind": c["kind"], "statuses": st,
           "first": fc, "max_amp_m": res["max_amplitude_m"], "lead_min": leads,
           "buoys": [{k: b.get(k) for k in ("id", "status", "predicted_arrival_h", "amplitude_m", "peak_m",
                                             "threshold_m", "onset_utc", "known_by_h", "data_latency")}
                     for b in res["buoys"]]}
    summary.append(row)
    print("DARTBT " + json.dumps(row, default=str), flush=True)
    print(f"  {c['label'][:34]:34s} {st} first={fc and (fc['buoy'], fc['known_by_h'], fc['amplitude_m'])} "
          f"leads={leads} ({time.time() - t0:.0f}s)", flush=True)

ts = [s for s in summary if s["kind"] == "tsunami"]
qs = [s for s in summary if s["kind"] == "quiet"]
print(f"\nTSUNAMIS confirmed by >=1 buoy: {sum(bool(s['first']) for s in ts)}/{len(ts)}")
print(f"QUIET days with any false confirmation: {sum(bool(s['first']) for s in qs)}/{len(qs)}")
fb = sum(sum(1 for b in s['buoys'] if b['status'] == 'confirmed') for s in qs)
nb = sum(sum(1 for b in s['buoys'] if b['status'] in ('confirmed', 'no_signal')) for s in qs)
print(f"QUIET buoy-windows falsely confirmed: {fb}/{nb}")
