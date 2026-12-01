"""
Detector v7 — per-link TEC at ionospheric pierce points + tsunami-front stack
===========================================================================
Design fixed 2026-12-01 before any evaluation. Nothing here was tuned on events.

Why: v5/v6 used one median-stacked TEC series per station. A tsunami-driven
travelling ionospheric disturbance (TID) is seen by individual satellite-receiver
links at their ionospheric pierce points (IPPs), which can lie hundreds of km
from the receiver and move with the satellite; median stacking washes it out.

1. Links. For every GPS satellite-receiver arc: geometry-free phase L4 = L1*lam1 -
   L2*lam2 (slant TEC), split at cycle slips, elevation >= 20 deg, >= 90 min long.
   IPP at 300 km from broadcast orbits, every 2 minutes.
2. Filter. Each arc is band-passed to 10-30 min periods (tsunami-driven gravity
   waves), scaled by the IPP obliquity factor (slant -> vertical), resampled to
   2 min and normalised by its own robust spread (1.4826 x MAD), so z ~ N(0, 1)
   for noise on every link.
3. Front. A tsunami travelling at speed v reaches distance d at t = d / v; its
   TID appears at the IPP after a delay tau (upward propagation, ~10 min).
   For v in 150..300 m/s and tau in 0..30 min, collect every link sample within
   +-FRONT_HALF_MIN of t = d/v + tau (only IPPs >= 300 km from the epicentre and
   fronts >= 20 min after the quake, to exclude near-field co-seismic signals).
   Per link, mean(z^2) of those samples; the statistic S is the mean over links
   with >= 5 samples on the front. Noise gives S ~ 1.
4. Significance. Each link's z series is circularly shifted by a random offset
   (keeps every link's own variance and spectrum; breaks alignment with the
   front), N_SHUFFLE times; p = (1 + #null S >= observed S) / (N + 1).
   Detected if p <= P_MAX and the best front is covered by >= MIN_LINKS links
   from >= MIN_STATIONS stations.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from datetime import timezone

from scipy.signal import butter, filtfilt

log = logging.getLogger(__name__)

F1, F2 = 1575.42e6, 1227.60e6
LAM1, LAM2 = 2.998e8 / F1, 2.998e8 / F2
K_TEC = 40.3e16 * (1 / F2**2 - 1 / F1**2)
RE_M = 6371000.0
H_IPP_M = 300e3

ELEV_MIN_DEG = 20.0
MIN_ARC_MIN = 90
BAND_MIN = (10.0, 30.0)        # periods kept, minutes
STEP_S = 120                   # analysis sampling
SPEEDS_MS = np.arange(150, 301, 10)
TAUS_MIN = np.arange(0, 31, 5)
FRONT_HALF_MIN = 10.0
MIN_IPP_DIST_KM = 300.0
MIN_FRONT_MIN = 20.0
MAX_POST_H = 22.0
MIN_SAMPLES_ON_FRONT = 5
MIN_LINKS = 4
MIN_STATIONS = 2
N_SHUFFLE = 200
P_MAX = 0.01
DESIGN_FROZEN = "2026-12-01"
import os as _os
KEEP_RAW = bool(_os.environ.get("V7_DUMP_DIR"))


# ── Geometry ───────────────────────────────────────────────────────────────

def _rx_ecef(lat, lon, alt):
    la, lo = np.radians(lat), np.radians(lon)
    r = RE_M + alt
    return np.array([r * np.cos(la) * np.cos(lo), r * np.cos(la) * np.sin(lo), r * np.sin(la)])


def ipp_and_elev(rx, sat):
    """Elevation (deg) and IPP lat/lon (deg) on a 300 km shell, spherical Earth."""
    los = sat - rx
    rng = np.linalg.norm(los)
    u = los / rng
    up = rx / np.linalg.norm(rx)
    el = np.degrees(np.arcsin(np.clip(np.dot(u, up), -1, 1)))
    # intersect ray rx + s*u with sphere of radius RE+H
    R = RE_M + H_IPP_M
    b = 2 * np.dot(rx, u)
    c = np.dot(rx, rx) - R * R
    disc = b * b - 4 * c
    if disc < 0:
        return el, None, None
    s = (-b + np.sqrt(disc)) / 2
    p = rx + s * u
    lat = np.degrees(np.arcsin(p[2] / np.linalg.norm(p)))
    lon = np.degrees(np.arctan2(p[1], p[0]))
    return el, lat, lon


def hav_km(la1, lo1, la2, lo2):
    la1, lo1, la2, lo2 = map(np.radians, (la1, lo1, la2, lo2))
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


# ── Link extraction ────────────────────────────────────────────────────────

def _bandpass(x, fs):
    nyq = 0.5 * fs
    lo = 1 / (BAND_MIN[1] * 60) / nyq
    hi = 1 / (BAND_MIN[0] * 60) / nyq
    b, a = butter(3, [lo, min(hi, 0.99)], btype="band")
    return filtfilt(b, a, x, padlen=min(len(x) - 1, 3 * max(len(a), len(b))))


def extract_links(obs_path, nav, sid, lat, lon, alt, keplerian_to_ecef):
    """List of links: dict(sid, sv, t [UTC datetime64 array, STEP_S], z, ipp_lat, ipp_lon)."""
    try:
        import georinex as gr
        obs = gr.load(str(obs_path), use="G")
    except Exception as e:
        log.warning(f"v7 load failed {obs_path}: {e}")
        return []
    l1 = [v for v in obs.data_vars if str(v).startswith("L1")]
    l2 = [v for v in obs.data_vars if str(v).startswith("L2")]
    if not l1 or not l2 or not nav:
        return []
    cnt = lambda v: int(np.count_nonzero(~np.isnan(obs[v].values)))
    l1v, l2v = max(l1, key=cnt), max(l2, key=cnt)
    rx = _rx_ecef(lat, lon, alt)
    links = []
    for sv in obs.sv.values:
        sv = str(sv)
        recs = nav.get(sv)
        if not recs:
            continue
        a = obs[l1v].sel(sv=sv).values
        b = obs[l2v].sel(sv=sv).values
        tt = obs.time.values
        ok = ~np.isnan(a) & ~np.isnan(b)
        if ok.sum() < MIN_ARC_MIN * 2:
            continue
        a, b, tt = a[ok], b[ok], tt[ok]
        l4 = a * LAM1 - b * LAM2
        gaps = np.where((np.abs(np.diff(l4)) > 0.5) | (np.diff(tt).astype("timedelta64[s]").astype(float) > 300))[0] + 1
        for s0, e0 in zip(np.r_[0, gaps], np.r_[gaps, len(l4)]):
            seg_t = tt[s0:e0]
            if (seg_t[-1] - seg_t[0]).astype("timedelta64[s]").astype(float) < MIN_ARC_MIN * 60:
                continue
            seg = pd.Series(l4[s0:e0] / K_TEC, index=pd.to_datetime(seg_t)).resample("30s").mean().interpolate(limit=4)
            seg = seg.dropna()
            if len(seg) < MIN_ARC_MIN * 2:
                continue
            # geometry every STEP_S
            grid = seg.resample(f"{STEP_S}s").mean().dropna().index
            els, glat, glon = [], [], []
            for ts in grid:
                t_py = ts.to_pydatetime().replace(tzinfo=timezone.utc)
                cl = min(recs, key=lambda r: abs((r[0] - t_py).total_seconds()))
                if abs((cl[0] - t_py).total_seconds()) > 7200:
                    els.append(np.nan); glat.append(np.nan); glon.append(np.nan); continue
                pos = keplerian_to_ecef(cl[1], t_py)
                if not pos:
                    els.append(np.nan); glat.append(np.nan); glon.append(np.nan); continue
                el, ila, ilo = ipp_and_elev(rx, np.array(pos))
                els.append(el); glat.append(ila if ila is not None else np.nan); glon.append(ilo if ilo is not None else np.nan)
            els = np.array(els, dtype=float)
            good = els >= ELEV_MIN_DEG
            if good.sum() * STEP_S < MIN_ARC_MIN * 60:
                continue
            # keep the longest contiguous high-elevation run
            idx = np.where(good)[0]
            runs = np.split(idx, np.where(np.diff(idx) > 1)[0] + 1)
            run = max(runs, key=len)
            if len(run) * STEP_S < MIN_ARC_MIN * 60:
                continue
            t0, t1 = grid[run[0]], grid[run[-1]]
            x = seg[(seg.index >= t0) & (seg.index <= t1)]
            if len(x) < MIN_ARC_MIN * 2:
                continue
            try:
                f = pd.Series(_bandpass(x.values - x.values.mean(), 1 / 30.0), index=x.index)
            except Exception:
                continue
            f = f.resample(f"{STEP_S}s").mean().reindex(grid[run]).interpolate(limit=2)
            el_run = els[run]
            zen = np.radians(90 - el_run)
            obliq = np.sqrt(1 - (RE_M * np.sin(zen) / (RE_M + H_IPP_M)) ** 2)
            v = f.values * obliq
            # drop filter edge effects (one longest period at each end)
            edge = int(BAND_MIN[1] * 60 / STEP_S)
            if len(v) <= 2 * edge + 10:
                continue
            sl = slice(edge, len(v) - edge)
            v = v[sl]
            mad = np.nanmedian(np.abs(v - np.nanmedian(v)))
            if not np.isfinite(mad) or mad <= 0:
                continue
            z = (v - np.nanmedian(v)) / (1.4826 * mad)
            keep = np.isfinite(z)
            lk = {
                "sid": sid, "sv": sv,
                "t": grid[run][sl].values[keep],
                "z": z[keep],
                "ipp_lat": np.array(glat)[run][sl][keep],
                "ipp_lon": np.array(glon)[run][sl][keep],
            }
            if KEEP_RAW:
                # unfiltered slant TEC on the 2-min grid of the whole high-elevation run,
                # so the study lab can re-filter without re-reading RINEX
                lk["raw"] = {
                    "t": grid[run].values,
                    "stec": x.resample(f"{STEP_S}s").mean().reindex(grid[run]).values.astype("float64"),
                    "el": el_run,
                    "ipp_lat": np.array(glat)[run],
                    "ipp_lon": np.array(glon)[run],
                }
            links.append(lk)
    return links


# ── Front stack ────────────────────────────────────────────────────────────

def _prepare(links, epi_lat, epi_lon, quake_utc):
    q = np.datetime64(pd.Timestamp(quake_utc).tz_convert(None))
    T, D, Z, L, S, LA, LO = [], [], [], [], [], [], []
    for li, lk in enumerate(links):
        th = (lk["t"] - q).astype("timedelta64[s]").astype(float) / 3600
        d = hav_km(epi_lat, epi_lon, lk["ipp_lat"], lk["ipp_lon"])
        m = (th >= MIN_FRONT_MIN / 60 - FRONT_HALF_MIN / 60) & (th <= MAX_POST_H) & (d >= MIN_IPP_DIST_KM) & np.isfinite(d)
        if m.sum() < MIN_SAMPLES_ON_FRONT:
            continue
        T.append(th[m]); D.append(d[m]); Z.append(lk["z"][m]); L.append(np.full(m.sum(), li)); S.append(lk["sid"])
        LA.append(lk["ipp_lat"][m]); LO.append(lk["ipp_lon"][m])
    if not T:
        return None
    return {"t": np.concatenate(T), "d": np.concatenate(D), "z": np.concatenate(Z),
            "lat": np.concatenate(LA), "lon": np.concatenate(LO),
            "link": np.concatenate(L), "link_sid": {i: links[i]["sid"] for i in range(len(links))},
            "seg_bounds": [len(x) for x in Z]}


def _fronts(t, d, link, n_links):
    """Precompute, for every candidate front (v, tau), which samples lie on it.

    Only the z values move under the permutation null, so these index sets are
    computed once per event.
    """
    out = []
    for v in SPEEDS_MS:
        tf = d * 1000.0 / v / 3600.0
        for tau in TAUS_MIN:
            pred = tf + tau / 60.0
            on = (np.abs(t - pred) <= FRONT_HALF_MIN / 60.0) & (pred >= MIN_FRONT_MIN / 60.0) & (pred <= MAX_POST_H)
            idx = np.where(on)[0]
            if idx.size < MIN_SAMPLES_ON_FRONT * MIN_LINKS:
                continue
            cnt = np.bincount(link[idx], minlength=n_links)
            ok = cnt >= MIN_SAMPLES_ON_FRONT
            if ok.sum() < MIN_LINKS:
                continue
            keep = ok[link[idx]]
            idx = idx[keep]
            out.append((float(v), float(tau), idx, link[idx], cnt, ok))
    return out


def _stack(z2, fronts, n_links):
    """Best S over the precomputed fronts: (S, v, tau, n_links_on_front, links_on_front)."""
    best = (0.0, None, None, 0, None)
    for v, tau, idx, lk, cnt, ok in fronts:
        ssum = np.bincount(lk, weights=z2[idx], minlength=n_links)
        S = float(np.mean(ssum[ok] / cnt[ok]))
        if S > best[0]:
            best = (S, v, tau, int(ok.sum()), np.where(ok)[0])
    return best


def detect_front(links, epi_lat, epi_lon, quake_utc, seed=0):
    out = {"version": "v7-links", "design_frozen": DESIGN_FROZEN, "detected": False,
           "n_links": len(links), "n_stations": len({l['sid'] for l in links})}
    prep = _prepare(links, epi_lat, epi_lon, quake_utc)
    if prep is None:
        out["reason"] = "no link samples in the analysis window"
        return out
    t, d, z, link = prep["t"], prep["d"], prep["z"], prep["link"]
    n_links = len(links)
    z2 = z * z
    fronts = _fronts(t, d, link, n_links)
    S, v, tau, nl, on_links = _stack(z2, fronts, n_links)
    # diagnostics: per-station coverage of the analysis window
    diag = {}
    for li, lk in enumerate(links):
        dd = diag.setdefault(lk["sid"], {"links": 0, "samples": 0, "d_min_km": 1e9, "d_max_km": 0, "t_min_h": 99, "t_max_h": -99})
        dd["links"] += 1
        m = link == li
        if m.any():
            dd["samples"] += int(m.sum())
            dd["d_min_km"] = round(min(dd["d_min_km"], float(d[m].min())))
            dd["d_max_km"] = round(max(dd["d_max_km"], float(d[m].max())))
            dd["t_min_h"] = round(min(dd["t_min_h"], float(t[m].min())), 1)
            dd["t_max_h"] = round(max(dd["t_max_h"], float(t[m].max())), 1)
    out["coverage"] = diag
    out["z_rms_all"] = round(float(np.sqrt(np.mean(z2))), 3)
    out.update({"links_in_window": int(len(np.unique(link))), "S": round(S, 3), "speed_ms": v,
                "tau_min": tau, "links_on_front": nl})
    if v is None:
        out["reason"] = f"fewer than {MIN_LINKS} links cover any candidate front"
        return out
    sids_on = sorted({prep["link_sid"][i] for i in on_links})
    out["stations_on_front"] = sids_on
    # samples on the best front, for the event report (capped)
    pred = d * 1000.0 / v / 3600.0 + tau / 60.0
    on = np.abs(t - pred) <= FRONT_HALF_MIN / 60.0
    out["front_samples"] = int(on.sum())
    out["first_front_h"] = round(float(t[on].min()), 3) if on.any() else None
    idx = np.where(on)[0]
    if idx.size > 800:
        idx = idx[np.argsort(-np.abs(z[idx]))[:800]]
    out["front_points"] = [[round(float(prep["lat"][i]), 2), round(float(prep["lon"][i]), 2),
                            round(float(t[i]), 3), round(float(d[i])), round(float(z[i]), 2),
                            prep["link_sid"][int(link[i])]] for i in idx]
    # null: circular shift of each link's z within the link (samples of a link are
    # contiguous in prep order, so a shift is an index rotation inside its block)
    rng = np.random.default_rng(seed)
    sizes = np.bincount(link, minlength=n_links)
    starts = np.r_[0, np.cumsum(sizes)[:-1]]
    pos = np.arange(len(link)) - starts[link]          # position inside the link block
    ge = 0
    for _ in range(N_SHUFFLE):
        shift = rng.integers(1, np.maximum(sizes, 2))   # per link
        src = starts[link] + (pos + shift[link]) % np.maximum(sizes[link], 1)
        if _stack(z2[src], fronts, n_links)[0] >= S:
            ge += 1
    p = (ge + 1) / (N_SHUFFLE + 1)
    out["p_value"] = round(p, 4)
    out["detected"] = bool(p <= P_MAX and nl >= MIN_LINKS and len(sids_on) >= MIN_STATIONS)
    out["reason"] = ("significant front" if out["detected"]
                     else f"not significant (p={p:.3f})" if p > P_MAX
                     else f"significant but only {len(sids_on)} station(s)")
    return out
