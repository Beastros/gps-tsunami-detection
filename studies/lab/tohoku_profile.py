"""Is a tsunami-driven ionospheric ripple visible in our saved links at all?

For a few large tsunamis and some quiet control days, align every link sample
on the expected tsunami front (offset = time since quake - distance / 200 m/s)
and print, per station, the mean of clipped z^2 in 10-minute offset bins.
A tsunami ripple shows up as a bump near offset 0..+30 min; noise is flat ~1.
Also reports links whose z values are wildly non-Gaussian (broken arcs).
"""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import v7_lab as L  # noqa: E402
import v7_links as V  # noqa: E402

LINKS, META = os.environ["LINKS_DIR"], os.environ["META_DIR"]
CASES = [
    "official20110311054624120_30",   # Tohoku M9.1 2011
    "official20100227063411530_30",   # Maule M8.8 2010
    "usp000exfn",                     # Kuril M8.3 2006
    "official20030925195006360_27",   # Tokachi-oki M8.2 2003
    "us7000dflf",                     # Kermadec M8.1 2021
]
V_MS = 200.0
BINS = np.arange(-180, 181, 10)

meta = L.case_meta(META)
files = {p.stem: p for p in Path(LINKS).rglob("*.npz")}
# a few quiet days that are controls of the cases above
ctrl = [k for k in files if meta.get(k, {}).get("label") == "quiet" and any(c in k for c in CASES)][:4]


def profile(cid):
    m = meta[cid]
    c = L.load_case(files[cid])
    if c is None:
        print(f"\n### {cid}: no links")
        return
    q = np.datetime64(m["quake_utc"].replace("+00:00", "")).astype("datetime64[s]").astype(float)
    th = (c["t_unix"] - q) / 3600
    d = V.hav_km(m["lat"], m["lon"], c["lat"], c["lon"])
    w = (th >= 0) & (th <= 22) & (d >= 300)
    off = (th - d * 1000 / V_MS / 3600) * 60
    z2 = np.minimum(c["z"] ** 2, 25.0)
    # broken-arc check
    n_links = int(c["link"].max()) + 1
    mx = np.array([np.max(np.abs(c["z"][c["link"] == i])) if np.any(c["link"] == i) else 0 for i in range(n_links)])
    print(f"\n### {cid} {m['label']} M{m['mag']} amp={m.get('amp_m')} {m.get('place')}")
    print(f"links {n_links}  max|z| median {np.median(mx):.1f}  links with max|z|>20: {(mx > 20).sum()}  >100: {(mx > 100).sum()}")
    print("offset(min) " + " ".join(f"{b:>4d}" for b in BINS[:-1]))
    for sid in list(np.unique(c["sid"])) + ["ALL"]:
        sel = w & ((c["sid"][c["link"]] == sid) if sid != "ALL" else True)
        if sel.sum() < 50:
            continue
        idx = np.digitize(off[sel], BINS) - 1
        vals = []
        for b in range(len(BINS) - 1):
            k = idx == b
            vals.append(f"{z2[sel][k].mean():4.1f}" if k.sum() >= 20 else "   .")
        dd = d[sel]
        print(f"{sid:>6} {int(dd.min()):>5}-{int(dd.max()):<5}km " + " ".join(vals))


for cid in CASES + ctrl:
    if cid in files and cid in meta:
        profile(cid)
    else:
        print(f"\n### {cid}: not in saved links")
