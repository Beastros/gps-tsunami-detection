"""
Fast RINEX 2.x observation reader for GPS phase (L1, L2) only.

georinex parses every observable of every constellation into xarray and takes
~1-2 minutes per station-day. The tsunami detectors need two GPS carrier
phases, so this reader skips everything else: ~1 s per station-day.

Returns an xarray.Dataset shaped like georinex's (dims time, sv; variables
L1, L2) so callers can switch with no other change. Handles Hatanaka-compressed
files (via the `hatanaka` package) and epoch event records (flags 2-5).
RINEX 3 files are not handled here; callers fall back to georinex.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np


def _decode(path: Path) -> str | None:
    raw = Path(path).read_bytes()
    if raw[:2] == b"\x1f\x8b":
        import gzip
        raw = gzip.decompress(raw)
    head = raw[:200].decode("ascii", "ignore")
    if "COMPACT RINEX" in head or "CRINEX" in head:
        import hatanaka
        raw = hatanaka.decompress(raw)
        if isinstance(raw, str):
            raw = raw.encode()
    return raw.decode("ascii", "ignore")


def _f(s: str) -> float:
    s = s.strip()
    return float(s) if s else np.nan


def read_gps_l1l2(path):
    """xarray.Dataset(L1, L2) over (time, sv) for GPS, or None if not RINEX 2."""
    import xarray as xr

    text = _decode(path)
    if text is None:
        return None
    lines = text.splitlines()
    types: list[str] = []
    n_types = 0
    i = 0
    version = None
    while i < len(lines):
        ln = lines[i]
        label = ln[60:80].strip()
        if label == "RINEX VERSION / TYPE":
            version = _f(ln[:9])
        elif label == "# / TYPES OF OBSERV":
            if not types:
                n_types = int(ln[:6])
            types += ln[6:60].split()
        elif label == "END OF HEADER":
            i += 1
            break
        i += 1
    if version is None or version >= 3 or not types:
        return None
    types = types[:n_types]
    # carrier phase observables: L1 / L2 (RINEX 2.11). Keep first match.
    try:
        k1, k2 = types.index("L1"), types.index("L2")
    except ValueError:
        return None
    lines_per_sat = (n_types + 4) // 5

    times, rows = [], []
    sv_index: dict[str, int] = {}
    n = len(lines)
    while i < n:
        ln = lines[i]
        if len(ln) < 32:
            i += 1
            continue
        try:
            flag = int(ln[26:29] or 0)
            nsat = int(ln[29:32])
        except ValueError:
            i += 1
            continue
        if flag > 1:            # event record: nsat header lines follow
            i += 1 + nsat
            continue
        # satellite list (12 per line, continuation lines)
        sats = []
        s = ln[32:68]
        j = i
        while len(sats) < nsat:
            for c in range(0, len(s), 3):
                tok = s[c:c + 3]
                if tok.strip():
                    sats.append(tok.replace(" ", "G") if tok[0] == " " else tok)
                if len(sats) == nsat:
                    break
            if len(sats) < nsat:
                j += 1
                s = lines[j][32:68] if j < n else ""
                if j >= n:
                    break
        try:
            yy, mo, dd, hh, mi = (int(ln[1:3]), int(ln[4:6]), int(ln[7:9]), int(ln[10:12]), int(ln[13:15]))
            sec = float(ln[15:26])
        except ValueError:
            i = j + 1
            continue
        yr = yy + (2000 if yy < 80 else 1900)
        t = np.datetime64(datetime(yr, mo, dd, hh, mi)) + np.timedelta64(int(round(sec * 1e6)), "us")
        i = j + 1
        l1 = {}
        for sv in sats:
            block = "".join(lines[i + k].ljust(80)[:80] for k in range(lines_per_sat) if i + k < n)
            i += lines_per_sat
            if not sv.startswith("G"):
                continue
            sv = f"G{int(sv[1:]):02d}"
            a = _f(block[16 * k1:16 * k1 + 14])
            b = _f(block[16 * k2:16 * k2 + 14])
            if a == 0.0:
                a = np.nan
            if b == 0.0:
                b = np.nan
            l1[sv] = (a, b)
            sv_index.setdefault(sv, len(sv_index))
        times.append(t)
        rows.append(l1)

    if not times:
        return None
    svs = sorted(sv_index)
    col = {s: c for c, s in enumerate(svs)}
    L1 = np.full((len(times), len(svs)), np.nan)
    L2 = np.full((len(times), len(svs)), np.nan)
    for r, d in enumerate(rows):
        for sv, (a, b) in d.items():
            L1[r, col[sv]] = a
            L2[r, col[sv]] = b
    tt = np.array(times, dtype="datetime64[ns]")
    return xr.Dataset({"L1": (("time", "sv"), L1), "L2": (("time", "sv"), L2)},
                      coords={"time": tt, "sv": svs})


def load_gps(path):
    """Fast path for RINEX 2, georinex for anything else."""
    try:
        ds = read_gps_l1l2(path)
        if ds is not None:
            return ds
    except Exception:
        pass
    import georinex as gr
    return gr.load(str(path), use="G")
