"""Does geomagnetic activity explain v7's high-scoring quiet days?

Joins studies/results.json with the GFZ Potsdam definitive Kp record and
prints, for each case, the maximum Kp in the v7 window (quake time to +22 h).
Then shows what a Kp exclusion rule would have done to hits and false alarms.

    python studies/space_weather_check.py
"""
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

KP_URL = "https://kp.gfz-potsdam.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt"
WINDOW_H = 22


def load_kp():
    txt = urllib.request.urlopen(KP_URL, timeout=120).read().decode()
    kp = {}
    for line in txt.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        f = line.split()
        y, m, d = int(f[0]), int(f[1]), int(f[2])
        vals = [float(v) for v in f[7:15]]
        for i, v in enumerate(vals):
            if v >= 0:
                kp[datetime(y, m, d, 3 * i, tzinfo=timezone.utc)] = v
    return kp


def window_kp(kp, t0):
    start = t0.replace(minute=0, second=0, microsecond=0)
    start -= timedelta(hours=start.hour % 3)
    vals = []
    t = start
    while t <= t0 + timedelta(hours=WINDOW_H):
        if t in kp:
            vals.append(kp[t])
        t += timedelta(hours=3)
    return max(vals) if vals else None


def main():
    root = Path(__file__).parent
    ev = json.load(open(root / "results.json"))["events"]
    kp = load_kp()
    rows = []
    for e in ev:
        if e.get("v7_S") is None:
            continue
        t0 = datetime.fromisoformat(e["quake_utc"])
        if e["study"] == "backtest":
            grp = "tsunami" if e.get("gauge_tsunami") else "quake_no_tsunami"
        else:
            grp = e["study"]
        rows.append(dict(id=e["usgs_id"], grp=grp, date=e["quake_utc"][:10],
                         S=e["v7_S"], p=e["v7_p"], det=bool(e.get("v7_detected")),
                         kp=window_kp(kp, t0)))

    quiet = [r for r in rows if r["grp"] in ("control", "control_fresh")]
    print("\nTop quiet-day v7 scores and their max Kp:")
    for r in sorted(quiet, key=lambda r: -r["S"])[:15]:
        print(f"  {r['date']} {r['grp']:14s} S={r['S']:6.1f} p={r['p']:.3f} det={r['det']!s:5s} maxKp={r['kp']}")

    S = np.array([r["S"] for r in quiet])
    K = np.array([r["kp"] if r["kp"] is not None else np.nan for r in quiet])
    ok = ~np.isnan(K)
    print(f"\nQuiet days: Spearman-ish corr(S, Kp) = {np.corrcoef(np.argsort(np.argsort(S[ok])), np.argsort(np.argsort(K[ok])))[0,1]:.2f}")
    hi = S >= 10
    print(f"Quiet days with S>=10: {hi.sum()}; median Kp {np.nanmedian(K[hi]):.2f} vs S<10 median Kp {np.nanmedian(K[~hi]):.2f}")

    print("\nEffect of skipping windows with max Kp >= k (v7 frozen p<=0.01 rule):")
    for k in (4, 5, 6, 99):
        out = {}
        for g in ("tsunami", "quake_no_tsunami", "control", "control_fresh"):
            G = [r for r in rows if r["grp"] == g]
            kept = [r for r in G if r["kp"] is None or r["kp"] < k]
            out[g] = f"{sum(r['det'] for r in kept)}/{len(kept)} (of {len(G)})"
        print(f"  k={k:>2}: " + "  ".join(f"{g}={v}" for g, v in out.items()))

    json.dump(rows, open(root / "kp_vs_v7.json", "w"), indent=1)


if __name__ == "__main__":
    main()
