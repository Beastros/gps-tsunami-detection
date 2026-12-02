"""Check fast_rinex against georinex on real NOAA CORS station-days."""
import gzip, sys, time, urllib.request
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import fast_rinex
import georinex as gr

FILES = ["rinex/2011/070/p158/p1580700.11d.gz", "rinex/2011/070/hnlc/hnlc0700.11d.gz",
         "rinex/2011/070/ab02/ab020700.11d.gz", "rinex/2025/210/p158/p1582100.25d.gz",
         "rinex/2025/210/mkea/mkea2100.25d.gz"]
for key in FILES:
    p = Path("/tmp") / key.split("/")[-1]
    try:
        p.write_bytes(urllib.request.urlopen("https://noaa-cors-pds.s3.amazonaws.com/" + key, timeout=120).read())
    except Exception as e:
        print(key, "download failed", e); continue
    plain = p.with_suffix("")
    plain.write_bytes(gzip.decompress(p.read_bytes()))
    t = time.time(); a = fast_rinex.read_gps_l1l2(plain); ta = time.time() - t
    t = time.time(); b = gr.load(str(plain), use="G"); tb = time.time() - t
    b1 = [v for v in b.data_vars if str(v).startswith("L1")]
    b2 = [v for v in b.data_vars if str(v).startswith("L2")]
    if a is None:
        print(key, "fast reader returned None"); continue
    common = [s for s in a.sv.values if s in b.sv.values]
    tt = np.intersect1d(a.time.values, b.time.values)
    x = a["L1"].sel(sv=common, time=tt).values; y = b["L1"].sel(sv=common, time=tt).values
    x2 = a["L2"].sel(sv=common, time=tt).values; y2 = b["L2"].sel(sv=common, time=tt).values
    print(f"{key}: epochs fast {a.sizes['time']} geo {b.sizes['time']}; sv fast {a.sizes['sv']} geo {b.sizes['sv']}; "
          f"L1 nan-match {np.array_equal(np.isnan(x), np.isnan(y))} maxdiff {np.nanmax(np.abs(x-y)):.4f}; "
          f"L2 nan-match {np.array_equal(np.isnan(x2), np.isnan(y2))} maxdiff {np.nanmax(np.abs(x2-y2)):.4f}; "
          f"geo L1/L2 vars {b1}/{b2}; time fast {ta:.1f}s geo {tb:.1f}s")
