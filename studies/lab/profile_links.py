"""Where does per-station v7 link extraction spend its time? (one NOAA CORS station-day)"""
import cProfile, gzip, pstats, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from requests.auth import HTTPBasicAuth
import rinex_downloader as rd
import detector_runner as dr
import v7_links

work = Path("/tmp/prof"); work.mkdir(exist_ok=True)
u, p = rd.get_credentials()
sess = rd.earthdata_session(HTTPBasicAuth(u, p))
t = time.time(); ok = rd.ensure_brdc_nav(2011, 70, "11", "p158", work, sess); print("nav", ok, f"{time.time()-t:.1f}s")
nav = dr.parse_nav(dr.decompress(work / "p1580700.11n.gz"))
print("nav sats", len(nav))
obs = work / "p1580700.11d.gz"
obs.write_bytes(urllib.request.urlopen("https://noaa-cors-pds.s3.amazonaws.com/rinex/2011/070/p158/p1580700.11d.gz", timeout=120).read())
plain = dr.decompress(obs)
pr = cProfile.Profile(); t = time.time(); pr.enable()
links = v7_links.extract_links(plain, nav, "p158", 44.4, -124.0, 50.0, dr.keplerian_to_ecef)
pr.disable(); print(f"extract_links: {len(links)} links in {time.time()-t:.1f}s")
pstats.Stats(pr).sort_stats("cumulative").print_stats(18)
