"""
Regional dense-network study (NOAA CORS)
========================================
Question: with dozens of GPS receivers along one coast (instead of ~10 across
the whole Pacific), does the v7 front stack see tsunamis arriving from far
away, and stay quiet on quiet days?

Cases: large far-field tsunamis 2006-2025 x coastal regions they reached
(Hawaii, Pacific Northwest, California, southern Alaska), plus two quiet
days per event with the same geometry. A region is skipped when the epicentre
is inside it (near field) or the wave would arrive more than 20 h later.

For each case-region this saves per-link raw TEC (same .npz format as the
main study) so detector variants run in the lab in minutes:

  python studies/regional_study.py build --out regional_events.json
  python studies/regional_study.py run --events regional_events.json --shard 0 --shards 20 \\
         --out rshard0.json --links links/
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

NCN = "https://noaa-cors-pds.s3.amazonaws.com/rinex"
FDSN = "https://earthquake.usgs.gov/fdsnws/event/1/query"
EVENTS = [  # (UTC date, label) - the largest quake that day is used
    ("2006-11-15", "Kuril Islands M8.3"), ("2007-01-13", "Kuril Islands M8.1"),
    ("2009-09-29", "Samoa M8.1"), ("2010-02-27", "Maule, Chile M8.8"),
    ("2011-03-11", "Tohoku, Japan M9.1"), ("2012-10-28", "Haida Gwaii M7.8"),
    ("2014-04-01", "Iquique, Chile M8.2"), ("2015-09-16", "Illapel, Chile M8.3"),
    ("2018-01-23", "Gulf of Alaska M7.9"), ("2020-07-22", "Simeonof, Alaska M7.8"),
    ("2021-03-04", "Kermadec M8.1"), ("2021-07-29", "Chignik, Alaska M8.2"),
    ("2025-07-29", "Kamchatka M8.8"),
]
CONTROL_OFFSETS = (-7, 7, -14, 14, -21, 21)
CONTROLS_PER_EVENT = 2
# Fresh quiet days (REGIONAL_SET=fresh), never used before the regional rule
# was frozen on 2026-12-01: offsets disjoint from the ones the first run
# could have picked.
FRESH_OFFSETS = (-28, 28, -35, 35, -42, 42, -49, 49, -56, 56, -63, 63)
FRESH_PER_EVENT = 6
QUIET_MAG = 6.5
SPEED_MS = 200.0
MAX_ARRIVAL_H = 20.0
MIN_SPACING_KM = 40.0
MAX_STATIONS = 40
REGION_BOX = {
    "hawaii": (18.5, 22.5, -160.5, -154.5),
    "pnw_coast": (40.0, 49.5, -125.5, -121.0),
    "california_s": (32.0, 40.0, -124.5, -116.5),
    "alaska_south": (51.0, 61.5, -180.0, -140.0),
}


def hav_km(la1, lo1, la2, lo2):
    la1, lo1, la2, lo2 = map(math.radians, (la1, lo1, la2, lo2))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(min(1.0, a)))


def fdsn(params):
    q = urllib.parse.urlencode({"format": "geojson", **params})
    for attempt in range(4):
        try:
            return json.loads(urllib.request.urlopen(f"{FDSN}?{q}", timeout=60).read())["features"]
        except Exception as e:
            print("FDSN retry", e)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("FDSN failed")


def catalog():
    return json.loads((REPO / "studies" / "ncn_regions.json").read_text())["stations"]


def region_centre(region):
    st = [v for v in catalog().values() if v["region"] == region]
    return float(np.mean([s["lat"] for s in st])), float(np.mean([s["lon"] for s in st]))


def regions_for(lat, lon):
    out = []
    for r, (a, b, c, d) in REGION_BOX.items():
        if a <= lat <= b and c <= lon <= d:
            continue                              # near field
        clat, clon = region_centre(r)
        arr_h = hav_km(lat, lon, clat, clon) * 1000 / SPEED_MS / 3600
        if arr_h <= MAX_ARRIVAL_H:
            out.append({"region": r, "arrival_h_est": round(arr_h, 2)})
    return out


# ── build ──────────────────────────────────────────────────────────────────

def build(out: Path):
    cases = []
    for day, label in EVENTS:
        t0 = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
        feats = fdsn({"starttime": t0.isoformat(), "endtime": (t0 + timedelta(days=1)).isoformat(),
                      "minmagnitude": 7.5, "orderby": "magnitude"})
        if not feats:
            print("no USGS event for", day, label)
            continue
        f = feats[0]
        lon, lat = f["geometry"]["coordinates"][:2]
        q = datetime.fromtimestamp(f["properties"]["time"] / 1000, tz=timezone.utc)
        regs = regions_for(lat, lon)
        ev = {"id": f["id"], "kind": "tsunami", "label": label, "quake_utc": q.isoformat(),
              "lat": lat, "lon": lon, "mag": f["properties"]["mag"], "regions": regs}
        fresh = os.environ.get("REGIONAL_SET") == "fresh"
        if not fresh:
            cases.append(ev)
        print(f"+ {ev['id']} {q:%Y-%m-%d %H:%M} M{ev['mag']} {label}: {[r['region'] for r in regs]}")
        n = 0
        offsets, per = (FRESH_OFFSETS, FRESH_PER_EVENT) if fresh else (CONTROL_OFFSETS, CONTROLS_PER_EVENT)
        for off in offsets:
            t = q + timedelta(days=off)
            if fdsn({"starttime": (t - timedelta(days=2)).isoformat(),
                     "endtime": (t + timedelta(days=2)).isoformat(), "minmagnitude": QUIET_MAG}):
                continue
            if t > datetime.now(timezone.utc) - timedelta(days=3):
                continue
            cases.append({**ev, "id": f"{'f' if fresh else 'q'}_{ev['id']}_{off:+d}d", "kind": "quiet", "quake_utc": t.isoformat(),
                          "control_of": ev["id"], "label": f"QUIET ({off:+d} d) for {label}"})
            print(f"  ~ quiet {off:+d} d")
            n += 1
            if n >= per:
                break
            time.sleep(0.5)
    out.write_text(json.dumps({"built_utc": datetime.now(timezone.utc).isoformat(), "cases": cases}, indent=1))
    print(f"{len(cases)} cases, {sum(len(c['regions']) for c in cases)} case-regions")


# ── run ────────────────────────────────────────────────────────────────────

def pick_stations(region, available):
    st = sorted((s, v) for s, v in catalog().items() if v["region"] == region and s in available)
    chosen = []
    for s, v in st:
        if all(hav_km(v["lat"], v["lon"], w["lat"], w["lon"]) >= MIN_SPACING_KM for _, w in chosen):
            chosen.append((s, v))
        if len(chosen) >= MAX_STATIONS:
            break
    return chosen


def list_day(year, doy):
    import xml.etree.ElementTree as ET
    ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
    out, token = set(), None
    while True:
        url = f"https://noaa-cors-pds.s3.amazonaws.com/?list-type=2&delimiter=/&prefix=rinex/{year}/{doy:03d}/"
        if token:
            url += "&continuation-token=" + urllib.parse.quote(token)
        root = ET.fromstring(urllib.request.urlopen(url, timeout=60).read())
        out |= {p.find("s3:Prefix", ns).text.split("/")[-2] for p in root.findall("s3:CommonPrefixes", ns)}
        if root.find("s3:IsTruncated", ns).text != "true":
            return out
        token = root.find("s3:NextContinuationToken", ns).text


def fetch_obs(sid, year, doy, work):
    yy = year % 100
    for name in (f"{sid}{doy:03d}0.{yy:02d}d.gz", f"{sid}{doy:03d}0.{yy:02d}o.gz"):
        dest = work / name[:-3]
        if dest.exists():
            return dest
        try:
            raw = urllib.request.urlopen(f"{NCN}/{year}/{doy:03d}/{sid}/{name}", timeout=120).read()
            dest.write_bytes(gzip.decompress(raw))
            return dest
        except Exception:
            continue
    return None


def run(events_file: Path, shard: int, shards: int, out: Path, links_dir: Path):
    from requests.auth import HTTPBasicAuth
    import rinex_downloader as rd
    import detector_runner as dr
    import v7_links

    os.environ.setdefault("V7_DUMP_DIR", str(links_dir))
    v7_links.KEEP_RAW = True
    u, p = rd.get_credentials()
    sess = rd.earthdata_session(HTTPBasicAuth(u, p))
    cases = json.loads(events_file.read_text())["cases"]
    jobs = [(c, r) for c in cases for r in c["regions"]][shard::shards]
    print(f"shard {shard}: {len(jobs)} case-regions", flush=True)
    rows = []
    listing = {}
    for c, r in jobs:
        t0 = time.time()
        q = datetime.fromisoformat(c["quake_utc"])
        end = q + timedelta(hours=min(22.0, r["arrival_h_est"] + 6.0))
        days = sorted({(d.year, d.timetuple().tm_yday) for d in (q, end)})
        work = Path(f"/tmp/reg_{shard}"); work.mkdir(exist_ok=True)
        links = []
        nst = 0
        for year, doy in days:
            if (year, doy) not in listing:
                listing[(year, doy)] = list_day(year, doy)
            sts = pick_stations(r["region"], listing[(year, doy)])
            yr2 = f"{year % 100:02d}"
            if not rd.ensure_brdc_nav(year, doy, yr2, "navx", work, sess):
                print("  no nav", year, doy)
                continue
            nav = dr.parse_nav(dr.decompress(work / f"navx{doy:03d}0.{yr2}n.gz"))
            with ThreadPoolExecutor(16) as ex:
                paths = list(ex.map(lambda s: fetch_obs(s[0], year, doy, work), sts))
            for (sid, v), path in zip(sts, paths):
                if path is None:
                    continue
                nst += 1
                links += v7_links.extract_links(path, nav, sid, v["lat"], v["lon"], 0.0, dr.keplerian_to_ecef)
                path.unlink(missing_ok=True)
        cid = f"{c['id']}__{r['region']}"
        dr._dump_links(links, links_dir / f"{cid}.npz")
        row = {"usgs_id": cid, "study": "regional" if c["kind"] == "tsunami" else "regional_control",
               "event": c["id"], "region": r["region"], "arrival_h_est": r["arrival_h_est"],
               "quake_utc": c["quake_utc"], "lat": c["lat"], "lon": c["lon"], "magnitude": c["mag"],
               "place": c["label"], "kind": c["kind"], "n_stations": nst, "n_links": len(links),
               "runtime_s": round(time.time() - t0)}
        rows.append(row)
        out.write_text(json.dumps(rows, indent=1))
        print(f"[{shard}] {cid:40s} {r['region']:13s} st={nst:3d} links={len(links):5d} ({row['runtime_s']} s)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--out", type=Path, required=True)
    r = sub.add_parser("run")
    r.add_argument("--events", type=Path, required=True)
    r.add_argument("--shard", type=int, default=0)
    r.add_argument("--shards", type=int, default=1)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--links", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.out)
    else:
        a.links.mkdir(parents=True, exist_ok=True)
        run(a.events, a.shard, a.shards, a.out, a.links)


if __name__ == "__main__":
    main()
