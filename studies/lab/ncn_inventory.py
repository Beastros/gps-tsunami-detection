"""Inventory of NOAA CORS Network (NCN) stations on the public AWS bucket.

For a few key tsunami dates, list which stations have daily RINEX, read each
station's approximate position from its RINEX header (one station-day each),
and count stations per coastal region the tsunami detector would watch.
No login needed: s3://noaa-cors-pds is NOAA Open Data.
"""
import gzip
import io
import json
import math
import re
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

BUCKET = "https://noaa-cors-pds.s3.amazonaws.com"
NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}

REGIONS = {
    "hawaii":        (18.5, 22.5, -160.5, -154.5),
    "pnw_coast":     (40.0, 49.5, -125.5, -121.0),   # N. California, Oregon, Washington west of the Cascades
    "alaska_south":  (51.0, 61.5, -180.0, -140.0),   # Aleutians, Kodiak, Gulf of Alaska
    "guam_cnmi":     (12.5, 21.0, 144.0, 147.0),
    "am_samoa":      (-15.0, -13.5, -171.5, -168.5),
    "california_s":  (32.0, 40.0, -124.5, -116.5),
}
DATES = [("2006", "319", "Kuril M8.3"), ("2009", "272", "Samoa M8.1"), ("2012", "302", "Haida Gwaii M7.8"),
         ("2010", "058", "Chile M8.8 +1d"), ("2011", "070", "Tohoku M9.1"),
         ("2014", "091", "Iquique M8.2"), ("2015", "259", "Illapel M8.3"),
         ("2021", "210", "Chignik M8.2"), ("2025", "210", "Kamchatka M8.8"),
         ("2026", "320", "recent")]


def list_prefixes(prefix):
    out, token = [], None
    while True:
        url = f"{BUCKET}/?list-type=2&delimiter=/&prefix={prefix}" + (f"&continuation-token={urllib.parse.quote(token)}" if token else "")
        root = ET.fromstring(urllib.request.urlopen(url, timeout=60).read())
        out += [p.find("s3:Prefix", NS).text for p in root.findall("s3:CommonPrefixes", NS)]
        if root.find("s3:IsTruncated", NS).text != "true":
            return out
        token = root.find("s3:NextContinuationToken", NS).text


def list_keys(prefix):
    url = f"{BUCKET}/?list-type=2&prefix={prefix}"
    root = ET.fromstring(urllib.request.urlopen(url, timeout=60).read())
    return [c.find("s3:Key", NS).text for c in root.findall("s3:Contents", NS)]


def ecef_to_llh(x, y, z):
    a, e2 = 6378137.0, 6.69437999014e-3
    lon = math.atan2(y, x)
    p = math.hypot(x, y)
    lat = math.atan2(z, p * (1 - e2))
    for _ in range(5):
        n = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        lat = math.atan2(z + e2 * n * math.sin(lat), p)
    return math.degrees(lat), math.degrees(lon)


def position(year, doy, sid):
    keys = list_keys(f"rinex/{year}/{doy}/{sid}/")
    obs = [k for k in keys if re.search(r"o\.gz$|d\.gz$|crx\.gz$|rnx\.gz$", k)]
    if not obs:
        return None, keys
    raw = urllib.request.urlopen(f"{BUCKET}/{obs[0]}", timeout=60).read()
    head = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(20000).decode("ascii", "ignore")
    m = re.search(r"^\s*(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+APPROX POSITION XYZ", head, re.M)
    interval = re.search(r"^\s*(\d+\.\d+)\s+INTERVAL", head, re.M)
    if not m:
        return None, keys
    lat, lon = ecef_to_llh(*map(float, m.groups()))
    return {"lat": round(lat, 3), "lon": round(lon, 3),
            "interval_s": float(interval.group(1)) if interval else None,
            "files": [k.split("/")[-1] for k in keys]}, keys


def region_of(lat, lon):
    for name, (a, b, c, d) in REGIONS.items():
        if a <= lat <= b and c <= lon <= d:
            return name
    return None


import urllib.parse  # noqa: E402

top = list_prefixes("")
print("bucket top-level:", top)
print("years:", list_prefixes("rinex/")[:3], "...", list_prefixes("rinex/")[-3:])

positions = {}
for year, doy, label in DATES:
    sites = [p.split("/")[-2] for p in list_prefixes(f"rinex/{year}/{doy}/")]
    todo = [s for s in sites if s not in positions]
    with ThreadPoolExecutor(32) as ex:
        for sid, (pos, _) in zip(todo, ex.map(lambda s: position(year, doy, s), todo)):
            if pos:
                positions[sid] = pos
    counts = {r: 0 for r in REGIONS}
    names = {r: [] for r in REGIONS}
    for s in sites:
        p = positions.get(s)
        r = region_of(p["lat"], p["lon"]) if p else None
        if r:
            counts[r] += 1
            names[r].append(s)
    print(f"\n{year}-{doy} {label}: {len(sites)} stations in bucket")
    for r in REGIONS:
        print(f"  {r:13s} {counts[r]:4d}  {' '.join(sorted(names[r])[:40])}")

sample = next(iter(positions.items()))
print("\nexample station:", sample)
json.dump(positions, open("/tmp/ncn_positions.json", "w"))
print("positions resolved:", len(positions))
cat = {s: {"lat": p["lat"], "lon": p["lon"], "region": region_of(p["lat"], p["lon"])}
       for s, p in positions.items() if region_of(p["lat"], p["lon"])}
print("CATALOG " + json.dumps(cat, sort_keys=True))
