"""When does the regional detector know? (causal version)

For each region case, compute the v7physclip score S using only link samples
recorded up to a cutoff = estimated arrival at the region + offset. Thresholds
per (region, offset) are the max over the ORIGINAL quiet days (q_*); they are
applied to the tsunamis and to the FRESH quiet days (f_*), which were not used
to set them.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import v7_lab as L  # noqa: E402

LINKS, META = os.environ["LINKS_DIR"], os.environ["META_DIR"]
OFFSETS_MIN = [-120, -60, -30, 0, 30, 60, 120, 360]
SPEEDS = np.arange(190, 251, 10)

meta = {}
for p in Path(META).rglob("shard*.json"):
    for r in json.load(open(p)):
        meta[r["usgs_id"]] = r
files = {p.stem: p for p in Path(LINKS).rglob("*.npz")}
SHARD, SHARDS = int(os.environ.get("SHARD", 0)), int(os.environ.get("SHARDS", 1))
rows = []
for cid, m in sorted(meta.items())[SHARD::SHARDS]:
    if cid not in files:
        continue
    c = L.load_case(files[cid])
    if c is None:
        continue
    q = np.datetime64(m["quake_utc"].replace("+00:00", "")).astype("datetime64[s]").astype(float)
    z2 = np.minimum(c["z"] ** 2, 25.0)
    out = {"id": cid, "region": m["region"], "kind": m["kind"], "place": m["place"],
           "arr_h": m["arrival_h_est"], "S": {}}
    for off in OFFSETS_MIN:
        cut = min(22.0, m["arrival_h_est"] + off / 60.0)
        fr, n_links = L.fronts_for(c, m["lat"], m["lon"], q, SPEEDS, L.V.TAUS_MIN, max_h=cut)
        # causal: drop samples recorded after the cutoff
        fr2 = []
        th = (c["t_unix"] - q) / 3600.0
        for v, tau, gidx, lk, cnt, ok in fr:
            keep = th[gidx] <= cut
            gidx, lk = gidx[keep], lk[keep]
            cnt = np.bincount(lk, minlength=n_links)
            ok = cnt >= L.V.MIN_SAMPLES_ON_FRONT
            if ok.sum() >= L.V.MIN_LINKS:
                keep2 = ok[lk]
                fr2.append((v, tau, gidx[keep2], lk[keep2], cnt, ok))
        out["S"][off] = round(L.stack(z2, fr2, n_links)[0], 3) if fr2 else 0.0
    rows.append(out)
    print("CAUSAL " + json.dumps(out), flush=True)

print("\n=== summary (threshold = max over original quiet days per region and offset)")
for reg in ["hawaii", "pnw_coast", "california_s", "alaska_south"]:
    R = [r for r in rows if r["region"] == reg]
    orig_q = [r for r in R if r["kind"] == "quiet" and r["id"].startswith("q_")]
    fresh_q = [r for r in R if r["kind"] == "quiet" and r["id"].startswith("f_")]
    tsu = [r for r in R if r["kind"] == "tsunami"]
    print(f"\n{reg}: {len(tsu)} tsunamis, {len(orig_q)} original quiet, {len(fresh_q)} fresh quiet")
    for off in OFFSETS_MIN:
        k = str(off) if isinstance(next(iter(R[0]["S"])), str) else off
        thr = max(r["S"][k] for r in orig_q) if orig_q else float("inf")
        hits = [r["place"].split(" M")[0] for r in tsu if r["S"][k] > thr]
        fa = sum(r["S"][k] > thr for r in fresh_q)
        print(f"  cutoff arrival{off:+5d} min: thr {thr:6.2f}  tsunamis {len(hits):2d}/{len(tsu)} {hits}  fresh-quiet FA {fa}/{len(fresh_q)}")
