"""Download the Pacific bathymetry grid used by tsunami_travel.py.

Source: ETOPO1 (NOAA NCEI) through NOAA CoastWatch ERDDAP, sub-sampled to
0.1 degree (every 6th 1-arc-minute cell). Pacific basin plus the Sumatra/Andaman
source region, 65S-65N, 90E-295E. The listener already queues shallow Sumatra
quakes; a grid that started at 110E left every one of those epicentres more
than 400 km off the depth field, so the travel-time forecast raised and the
buoy/gauge tracker never ran.
Writes data/bathy_pacific_0p1.npz (lat, lon, z in metres; ocean negative).
"""
import io
import sys
import urllib.request
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "data" / "bathy_pacific_0p1.npz"
# 90E matches usgs_listener Sumatra/Andaman lon_min. 110E was the old western edge.
URLS = [
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo360.nc?altitude%5B(-65):6:(65)%5D%5B(90):6:(295)%5D",
    "https://upwell.pfeg.noaa.gov/erddap/griddap/etopo360.nc?altitude%5B(-65):6:(65)%5D%5B(90):6:(295)%5D",
]


def main():
    import netCDF4
    raw = None
    for url in URLS:
        try:
            print("GET", url, flush=True)
            raw = urllib.request.urlopen(url, timeout=600).read()
            break
        except Exception as e:
            print("  failed:", e)
    if raw is None:
        sys.exit("no bathymetry source reachable")
    ds = netCDF4.Dataset("mem.nc", memory=raw)
    lat = np.array(ds.variables["latitude"][:], dtype="float32")
    lon = np.array(ds.variables["longitude"][:], dtype="float32")
    z = np.array(ds.variables["altitude"][:], dtype="int16")
    if lat[0] > lat[-1]:
        lat, z = lat[::-1], z[::-1]
    print("grid", z.shape, "lat", lat[0], lat[-1], "lon", lon[0], lon[-1], "z range", z.min(), z.max())
    OUT.parent.mkdir(exist_ok=True)
    np.savez_compressed(OUT, lat=lat, lon=lon, z=z,
                        source="ETOPO1 via NOAA CoastWatch ERDDAP etopo360, every 6th cell (0.1 deg)")
    print("wrote", OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
