"""
Tsunami travel times from real ocean depth
==========================================
A tsunami is a long wave: its speed is sqrt(g * depth). Arrival times follow
from the fastest path through the depth field (Huygens / eikonal equation),
solved here with the fast-marching method (scikit-fmm) on a Mercator grid,
where the map scale is the same in both directions, so the isotropic solver
is exact up to grid resolution.

Bathymetry: ETOPO1 sub-sampled to 0.1 degree (data/bathy_pacific_0p1.npz,
built by scripts/build_bathy.py). The grid runs from 90E to 295E so Sunda
sources west of 110E, including the Java Trench, have ocean within the
400 km source snap. Validated against NCEI observed arrival times by
studies/lab/travel_validation.py.

    tt = TravelTimes.from_quake(lat, lon)
    tt.arrival_h(lat, lon)            # hours after the quake, or None
    tt.isochrones_geojson(hours=...)  # map contours for the dashboard
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

BATHY = Path(__file__).resolve().parent / "data" / "bathy_pacific_0p1.npz"
G = 9.81
R_EARTH = 6371000.0
MIN_DEPTH_M = 20.0          # shallower cells are treated as land
SOURCE_RADIUS_KM = 60.0     # rupture is not a point: start the front on a small ring
SNAP_KM = 60.0              # coastal points snap to the nearest ocean cell within this
# Observed far-field tsunamis arrive ~2% later than linear long-wave theory
# (dispersion, elastic Earth, seawater compressibility). One factor, fitted on
# 806 NCEI observations from 12 events; leave-one-event-out it removes the bias
# and cuts the 80th-percentile error from 51 to 42 min (studies/travel_validation.py).
TIME_SCALE = 1.023
TYPICAL_ERROR_MIN = 20      # median |error| ~18 min; 80% within ~42 min


def _merc_y(lat_deg):
    return np.log(np.tan(np.pi / 4 + np.radians(lat_deg) / 2))


def _merc_lat(y):
    return np.degrees(2 * np.arctan(np.exp(y)) - np.pi / 2)


@lru_cache(maxsize=1)
def _grid():
    f = np.load(BATHY)
    lat, lon, z = f["lat"].astype(float), f["lon"].astype(float), f["z"].astype(float)
    dlon = np.radians(lon[1] - lon[0])
    y0, y1 = _merc_y(lat[0]), _merc_y(lat[-1])
    ny = int(round((y1 - y0) / dlon)) + 1
    ym = y0 + np.arange(ny) * dlon
    latm = _merc_lat(ym)
    # depth on Mercator rows (nearest source row; rows are 0.1 deg apart)
    idx = np.clip(np.round((latm - lat[0]) / (lat[1] - lat[0])).astype(int), 0, len(lat) - 1)
    depth = -z[idx, :]
    ocean = depth >= MIN_DEPTH_M
    # speed in grid cells per second: a cell spans R*cos(lat)*dlon metres
    cell_m = R_EARTH * np.cos(np.radians(latm))[:, None] * dlon
    speed = np.where(ocean, np.sqrt(G * np.maximum(depth, MIN_DEPTH_M)) / cell_m, 0.0)
    return {"lat": latm, "lon": lon, "speed": speed, "ocean": ocean, "depth": depth,
            "cell_km": cell_m[:, 0] / 1000.0}


def _norm_lon(lon, lon0):
    lon = lon % 360.0
    return lon if lon >= lon0 else lon + 360.0


def _hav_km(la1, lo1, la2, lo2):
    la1, lo1, la2, lo2 = map(np.radians, (la1, lo1, la2, lo2))
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def _cell(g, lat, lon):
    i = int(np.argmin(np.abs(g["lat"] - lat)))
    j = int(round((_norm_lon(lon, g["lon"][0]) - g["lon"][0]) / (g["lon"][1] - g["lon"][0])))
    return i, j


def _nearest_ocean(g, lat, lon, max_km):
    i, j = _cell(g, lat, lon)
    ni, nj = g["ocean"].shape
    r = int(max_km / max(g["cell_km"][min(max(i, 0), ni - 1)], 1.0)) + 2
    i0, i1, j0, j1 = max(i - r, 0), min(i + r + 1, ni), max(j - r, 0), min(j + r + 1, nj)
    if i0 >= i1 or j0 >= j1:
        return None
    sub = g["ocean"][i0:i1, j0:j1]
    if not sub.any():
        return None
    ii, jj = np.nonzero(sub)
    ii, jj = ii + i0, jj + j0
    d = _hav_km(lat, lon, g["lat"][ii], g["lon"][jj])
    k = int(np.argmin(d))
    return (int(ii[k]), int(jj[k])) if d[k] <= max_km else None


class TravelTimes:
    def __init__(self, t_s, quake_lat, quake_lon):
        self.t_s = t_s                  # masked array, seconds
        self.quake_lat, self.quake_lon = quake_lat, quake_lon

    @classmethod
    def from_quake(cls, lat, lon, source_radius_km=SOURCE_RADIUS_KM):
        import skfmm
        g = _grid()
        src = _nearest_ocean(g, lat, lon, 400.0)
        if src is None:
            raise ValueError("no ocean within 400 km of the epicentre")
        si, sj = src
        ni, nj = g["speed"].shape
        ii, jj = np.mgrid[0:ni, 0:nj]
        dist_cells = np.hypot(ii - si, jj - sj)
        r_cells = max(1.5, source_radius_km / g["cell_km"][si])
        phi = np.ma.MaskedArray(dist_cells - r_cells, mask=~g["ocean"])
        speed = np.ma.MaskedArray(g["speed"], mask=~g["ocean"])
        t = skfmm.travel_time(phi, speed, dx=1.0, order=1)
        # inside the source ring: time 0
        t = np.ma.where(dist_cells <= r_cells, 0.0, t)
        return cls(t, lat, lon)

    def arrival_h(self, lat, lon, snap_km=SNAP_KM):
        """Time at the nearest ocean cell the wave can reach (bays and sounds
        narrower than the grid are sealed off at 0.1 deg, so they snap to the
        open coast outside them)."""
        g = _grid()
        i, j = _cell(g, lat, lon)
        ni, nj = g["ocean"].shape
        r = int(snap_km / max(g["cell_km"][min(max(i, 0), ni - 1)], 1.0)) + 2
        i0, i1, j0, j1 = max(i - r, 0), min(i + r + 1, ni), max(j - r, 0), min(j + r + 1, nj)
        if i0 >= i1 or j0 >= j1:
            return None
        sub = np.ma.filled(self.t_s[i0:i1, j0:j1], np.nan)
        ok = np.isfinite(sub)
        if not ok.any():
            return None
        ii, jj = np.nonzero(ok)
        d = _hav_km(lat, lon, g["lat"][ii + i0], g["lon"][jj + j0])
        k = int(np.argmin(d))
        if d[k] > snap_km:
            return None
        return float(sub[ii[k], jj[k]]) * TIME_SCALE / 3600.0

    def isochrones_geojson(self, hours=(1, 2, 3, 4, 6, 8, 10, 12, 15, 18, 21, 24), step=3):
        """Contour lines of arrival time, lon in -180..180, coarsened by `step` cells."""
        import contourpy
        g = _grid()
        t = np.ma.filled(self.t_s, np.nan)[::step, ::step] * TIME_SCALE / 3600.0
        lat, lon = g["lat"][::step], g["lon"][::step]
        gen = contourpy.contour_generator(lon, lat, t)
        feats = []
        for h in hours:
            lines = gen.lines(h)
            coords = []
            for ln in lines:
                if len(ln) < 4:
                    continue
                pts = [[round(((x + 180) % 360) - 180, 2), round(y, 2)] for x, y in ln]
                coords.append(pts)
            if coords:
                feats.append({"type": "Feature", "properties": {"hours": h},
                              "geometry": {"type": "MultiLineString", "coordinates": coords}})
        return {"type": "FeatureCollection", "features": feats}


# ── Coastal forecast points (tide gauges / towns people care about) ───────
PLACES_FILE = Path(__file__).resolve().parent / "data" / "forecast_places.json"


def places():
    return json.loads(PLACES_FILE.read_text())["places"]


def forecast(lat, lon, quake_utc=None):
    """Arrival estimate for every forecast place. Returns (TravelTimes, rows)."""
    from datetime import datetime, timedelta
    tt = TravelTimes.from_quake(lat, lon)
    q = datetime.fromisoformat(quake_utc) if quake_utc else None
    rows = []
    for p in places():
        h = tt.arrival_h(p["lat"], p["lon"])
        row = {**p, "arrival_h": None if h is None else round(h, 2)}
        if h is not None and q is not None:
            row["arrival_utc"] = (q + timedelta(hours=h)).isoformat()
        rows.append(row)
    rows.sort(key=lambda r: (r["arrival_h"] is None, r["arrival_h"] or 0))
    return tt, rows
