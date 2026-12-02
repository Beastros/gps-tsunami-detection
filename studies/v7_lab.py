"""v7 lab: re-run detector variants on saved per-link TEC in seconds per case.

Input: the per-case .npz files the validation study saves (V7_DUMP_DIR) and
studies/results.json for case metadata and tide-gauge truth.

Honesty rule (fixed 2026-12-01, before any variant was run):
  DEV     = cases with quake/geometry time before 2023-01-01 (11 tsunamis,
            13 quakes without tsunami, 42 quiet days). Variants are compared
            and tuned on DEV only.
  HOLDOUT = cases from 2023-01-01 on (11 tsunamis, 7 non-tsunami quakes,
            42 quiet days). Scored once, for the final chosen variant.

    python studies/v7_lab.py --links DIR [--shard i --shards n] [--set dev|holdout|all]

Prints one JSON line per case: "LAB {...}".
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.signal import butter, filtfilt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import v7_links as V  # noqa: E402

SPLIT_UTC = "2023-01-01"
STEP_S = V.STEP_S
RE_M, H_M = V.RE_M, V.H_IPP_M


# ── data ──────────────────────────────────────────────────────────────────

def load_case(npz_path: Path, band=V.BAND_MIN, elev_min=V.ELEV_MIN_DEG):
    """Re-filter raw slant TEC into z-normalised links (same recipe as v7)."""
    f = np.load(npz_path)
    sizes = f["sizes"]
    starts = np.r_[0, np.cumsum(sizes)[:-1]]
    fs = 1.0 / STEP_S
    nyq = 0.5 * fs
    b, a = butter(3, [1 / (band[1] * 60) / nyq, min(1 / (band[0] * 60) / nyq, 0.99)], btype="band")
    edge = int(band[1] * 60 / STEP_S)
    T, Z, LA, LO, L, SID = [], [], [], [], [], []
    for li, (s0, n) in enumerate(zip(starts, sizes)):
        sl = slice(s0, s0 + n)
        x = f["stec"][sl].astype(float)
        el = f["el"][sl].astype(float)
        ok = np.isfinite(x)
        if ok.sum() < 10:
            continue
        if not ok.all():
            idx = np.arange(n)
            x = np.interp(idx, idx[ok], x[ok])
        try:
            y = filtfilt(b, a, x - x.mean(), padlen=min(n - 1, 12))
        except Exception:
            continue
        zen = np.radians(90 - el)
        y = y * np.sqrt(1 - (RE_M * np.sin(zen) / (RE_M + H_M)) ** 2)
        if n <= 2 * edge + 10:
            continue
        k = slice(edge, n - edge)
        y = y[k]
        good = (el[k] >= elev_min) & np.isfinite(y)
        if good.sum() < 10:
            continue
        mad = np.median(np.abs(y[good] - np.median(y[good])))
        if mad <= 0:
            continue
        z = (y - np.median(y[good])) / (1.4826 * mad)
        T.append(f["t"][sl][k][good]); Z.append(z[good])
        LA.append(f["ipp_lat"][sl][k][good].astype(float)); LO.append(f["ipp_lon"][sl][k][good].astype(float))
        L.append(np.full(good.sum(), len(SID))); SID.append(str(f["sid"][li]))
    if not T:
        return None
    return {"t_unix": np.concatenate(T).astype(float), "z": np.concatenate(Z), "lat": np.concatenate(LA),
            "lon": np.concatenate(LO), "link": np.concatenate(L), "sid": np.array(SID)}


def case_meta(extra=None):
    ev = json.load(open(ROOT / "studies" / "results.json"))["events"]
    for p in sorted(Path(extra).rglob("shard*.json")) if extra else []:
        ev += json.load(open(p))
    out = {}
    for e in ev:
        if e["study"] in ("backtest", "big"):
            lab = "tsunami" if (e.get("gauge_tsunami") or e.get("any_gauge_tsunami")) else "quake_no_tsunami"
        elif e["study"] == "regional":
            lab = "tsunami"
        else:
            lab = "quiet"
        out[e["usgs_id"]] = {"id": e["usgs_id"], "study": e["study"], "label": lab,
                             "set": ("regional" if e["study"].startswith("regional") else
                                     "big" if e["study"].startswith("big") else
                                     "dev" if e["quake_utc"] < SPLIT_UTC else "holdout"),
                             "amp_m": e.get("amplitude_actual_m"),
                             "quake_utc": e["quake_utc"], "lat": e["lat"], "lon": e["lon"],
                             "mag": e.get("magnitude"), "place": e.get("place"), "region": e.get("region")}
    return out


# ── front stack for an arbitrary origin and time ──────────────────────────

def hours_since(c, quake_unix):
    return (c["t_unix"] - quake_unix) / 3600.0


def fronts_for(c, olat, olon, quake_unix, speeds, taus, half_min=V.FRONT_HALF_MIN,
               min_d=V.MIN_IPP_DIST_KM, min_front_min=V.MIN_FRONT_MIN, max_h=V.MAX_POST_H):
    t = hours_since(c, quake_unix)
    d = V.hav_km(olat, olon, c["lat"], c["lon"])
    win = (t >= 0) & (t <= max_h) & (d >= min_d)
    idx0 = np.where(win)[0]
    t, d, link = t[idx0], d[idx0], c["link"][idx0]
    n_links = int(c["link"].max()) + 1
    out = []
    for v in speeds:
        tf = d * 1000.0 / v / 3600.0
        for tau in taus:
            pred = tf + tau / 60.0
            on = (np.abs(t - pred) <= half_min / 60.0) & (pred >= min_front_min / 60.0) & (pred <= max_h)
            idx = np.where(on)[0]
            if idx.size < V.MIN_SAMPLES_ON_FRONT * V.MIN_LINKS:
                continue
            cnt = np.bincount(link[idx], minlength=n_links)
            ok = cnt >= V.MIN_SAMPLES_ON_FRONT
            if ok.sum() < V.MIN_LINKS:
                continue
            idx = idx[ok[link[idx]]]
            out.append((float(v), float(tau), idx0[idx], link[idx], cnt, ok))
    return out, n_links


def stack(z2, fronts, n_links):
    best = (0.0, None, None, 0, None)
    for v, tau, gidx, lk, cnt, ok in fronts:
        ssum = np.bincount(lk, weights=z2[gidx], minlength=n_links)
        S = float(np.mean(ssum[ok] / cnt[ok]))
        if S > best[0]:
            best = (S, v, tau, int(ok.sum()), np.where(ok)[0])
    return best


def shift_null(c, fronts, n_links, S_obs, n=200, seed=0, clip=None):
    """v7's frozen null: circular shift inside every link independently."""
    z2 = c["z"] ** 2
    if clip:
        z2 = np.minimum(z2, clip)
    link = c["link"]
    sizes = np.bincount(link, minlength=n_links)
    starts = np.r_[0, np.cumsum(sizes)[:-1]]
    pos = np.arange(len(link)) - starts[link]
    rng = np.random.default_rng(seed)
    ge = 0
    for _ in range(n):
        shift = rng.integers(1, np.maximum(sizes, 2))
        src = starts[link] + (pos + shift[link]) % np.maximum(sizes[link], 1)
        if stack(z2[src], fronts, n_links)[0] >= S_obs:
            ge += 1
    return (ge + 1) / (n + 1)


# ── fake origins ──────────────────────────────────────────────────────────

def _unit(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.array([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def _latlon(u):
    u = u / np.linalg.norm(u)
    return float(np.degrees(np.arcsin(u[2]))), float(np.degrees(np.arctan2(u[1], u[0])))


def _rotate(u, axis, ang):
    axis = axis / np.linalg.norm(axis)
    return (u * np.cos(ang) + np.cross(axis, u) * np.sin(ang) + axis * np.dot(axis, u) * (1 - np.cos(ang)))


def fake_origins(c, epi_lat, epi_lon, quake_unix, min_rot_deg=40, step_deg=10, scales=(0.8, 1.0, 1.25)):
    """Epicentre rotated about the centroid of the IPPs seen in the window, at
    several angular distances: same kind of geometry, wrong place."""
    t = hours_since(c, quake_unix)
    w = (t >= 0) & (t <= V.MAX_POST_H)
    cen = np.mean([_unit(a, b) for a, b in zip(c["lat"][w][::50], c["lon"][w][::50])], axis=0)
    cen /= np.linalg.norm(cen)
    e = _unit(epi_lat, epi_lon)
    ang0 = np.arccos(np.clip(np.dot(cen, e), -1, 1))
    perp = np.cross(cen, e)
    out = []
    for sc in scales:
        # move along the centroid->epicentre great circle to scale the distance
        e_s = _rotate(cen, perp, ang0 * sc) if np.linalg.norm(perp) > 0 else e
        for rot in range(0, 360, step_deg):
            if sc == 1.0 and (rot < min_rot_deg or rot > 360 - min_rot_deg):
                continue
            out.append(_latlon(_rotate(e_s, cen, np.radians(rot))))
    return out


# ── variants ──────────────────────────────────────────────────────────────

def evaluate(c, meta, speeds, taus, do_shift_null=True, do_origin=True, origin_kw=None, clip=None):
    q = np.datetime64(meta["quake_utc"].replace("+00:00", "")).astype("datetime64[s]").astype(float)
    z2 = c["z"] ** 2
    if clip:
        z2 = np.minimum(z2, clip)
    fr, n_links = fronts_for(c, meta["lat"], meta["lon"], q, speeds, taus)
    S, v, tau, nl, on = stack(z2, fr, n_links)
    res = {"S": round(S, 3), "v": v, "tau": tau, "links_on": nl,
           "stations_on": int(len(set(c["sid"][on]))) if on is not None else 0}
    if v is None:
        return res
    if do_shift_null:
        res["p_shift"] = round(shift_null(c, fr, n_links, S, clip=clip), 4)
    if do_origin:
        fakes = []
        for la, lo in fake_origins(c, meta["lat"], meta["lon"], q, **(origin_kw or {})):
            f2, _ = fronts_for(c, la, lo, q, speeds, taus)
            fakes.append(stack(z2, f2, n_links)[0] if f2 else 0.0)
        fakes = np.array(fakes)
        res["n_fake"] = len(fakes)
        res["p_origin"] = round(float((1 + np.sum(fakes >= S)) / (len(fakes) + 1)), 4)
        med = np.median(fakes)
        mad = 1.4826 * np.median(np.abs(fakes - med)) or 1e-9
        res["z_origin"] = round(float((S - med) / mad), 3)
        res["S_fake_med"] = round(float(med), 3)
        res["S_fake_max"] = round(float(fakes.max()), 3)
    return res


VARIANTS = {
    # name: (speeds, taus)
    "v7": (V.SPEEDS_MS, V.TAUS_MIN),
    # physical prior, chosen from ocean depth before running: c = sqrt(g h),
    # h = 4-6 km over the Pacific paths -> 198-243 m/s
    "v7phys": (np.arange(190, 251, 10), V.TAUS_MIN),
    # robustness: cap each sample's z^2 at 25 (5 sigma) so broken arcs cannot dominate
    "v7clip": (V.SPEEDS_MS, V.TAUS_MIN, {"clip": 25.0}),
    "v7physclip": (np.arange(190, 251, 10), V.TAUS_MIN, {"clip": 25.0}),
    # S only (the frozen regional rule needs nothing else): seconds per case
    "v7physclipS": (np.arange(190, 251, 10), V.TAUS_MIN, {"clip": 25.0, "do_shift_null": False, "do_origin": False}),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--links", required=True)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--set", default="dev", choices=["dev", "holdout", "big", "regional", "all"])
    ap.add_argument("--meta", default=None, help="folder with study shard*.json for cases not in results.json")
    ap.add_argument("--variants", default="v7,v7phys")
    args = ap.parse_args()
    meta = case_meta(args.meta)
    files = sorted(Path(args.links).rglob("*.npz"))
    files = [p for p in files if p.stem in meta and (args.set == "all" or meta[p.stem]["set"] == args.set)]
    files = files[args.shard::args.shards]
    print(f"{len(files)} cases in this shard", flush=True)
    for p in files:
        m = meta[p.stem]
        t0 = time.time()
        c = load_case(p)
        row = {k: m[k] for k in ("id", "study", "label", "set", "mag", "amp_m", "place")}
        row["region"] = m.get("region")
        if c is None:
            row["error"] = "no links"
        else:
            row["n_links"] = int(c["link"].max()) + 1
            for name in args.variants.split(","):
                sp, ta, *kw = VARIANTS[name]
                row[name] = evaluate(c, m, sp, ta, **(kw[0] if kw else {}))
        row["sec"] = round(time.time() - t0, 1)
        print("LAB " + json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
