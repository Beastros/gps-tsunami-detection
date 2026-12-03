"""
Live research step 4: the Hawaii ionosphere detector (NOAA CORS)
================================================================
Runs the frozen regional rule from the 2026-12-01 study (studies/LAB_NOTES.md)
on every tracked quake whose wave reaches Hawaii from outside it:

  data      up to 40 NOAA CORS GPS receivers on the Hawaiian Islands, at least
            40 km apart (studies/regional_study.py pick_stations), daily
            30-s RINEX from the public NOAA CORS archive on AWS
  detector  v7physclip: band-passed slant TEC per satellite link, stacked on
            fronts moving out from the epicentre at 190-250 m/s, z^2 capped at 25
  rule      alarm if the stack score S > 6.09 (the largest of 26 quiet days)
  tested    detected Kamchatka 2025, Tohoku 2011 and Kuril 2006; about 3% false
            alarms on 217 fresh quiet days that set nothing

The daily files are complete only after the UTC day ends, so this result comes
roughly a day after the quake. It is research: shown in the report and on the
scoreboard, never texted. The study found the signal appears as the wave reaches
Hawaii, not before, so even a real-time version would confirm rather than warn
Hawaii; its value is for coasts further downstream.
"""
from __future__ import annotations

import logging
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent
REGION = "hawaii"
THRESHOLD_S = 6.09
VARIANT = "v7physclipS"
RULE_FROZEN = "2026-12-01"
CORS_LATENCY_H = 4.0          # daily files appear a few hours after the UTC day ends
GIVE_UP_DAYS = 6
MAX_PER_CYCLE = 1             # one event per pipeline cycle (each takes a few minutes)


def _imports():
    sys.path.insert(0, str(ROOT / "studies"))
    import regional_study as RS
    import v7_lab as L
    return RS, L


def plan(ev: dict) -> dict | None:
    """Hawaii case for this quake (study geometry), or None if not applicable."""
    RS, _ = _imports()
    regs = {r["region"]: r for r in RS.regions_for(ev["lat"], ev["lon"])}
    if REGION not in regs:
        return None
    q = datetime.fromisoformat(ev["quake_utc"].replace("Z", "+00:00"))
    arr = regs[REGION]["arrival_h_est"]
    end = q + timedelta(hours=min(22.0, arr + 6.0))
    days = sorted({(d.year, d.timetuple().tm_yday) for d in (q, end)})
    last_day_end = datetime(end.year, end.month, end.day, tzinfo=timezone.utc) + timedelta(days=1)
    return {"arrival_h_est": arr, "days": days, "ready_utc": last_day_end + timedelta(hours=CORS_LATENCY_H)}


def run_event(ev: dict, work: Path | None = None) -> dict:
    """Download, extract links, score. Same steps as regional_study.run for one case."""
    import numpy as np
    import rinex_downloader as rd
    import detector_runner as dr
    import v7_links
    RS, L = _imports()
    p = plan(ev)
    if p is None:
        return {"status": "not_applicable"}
    work = work or Path(tempfile.mkdtemp(prefix="iono_"))
    work.mkdir(parents=True, exist_ok=True)
    keep_raw = v7_links.KEEP_RAW
    v7_links.KEEP_RAW = True          # raw slant TEC is what the lab detector re-filters
    try:
        return _run(ev, p, work, rd, dr, v7_links, RS, L, np)
    finally:
        v7_links.KEEP_RAW = keep_raw
        import shutil
        shutil.rmtree(work, ignore_errors=True)


def _run(ev, p, work, rd, dr, v7_links, RS, L, np):
    from requests.auth import HTTPBasicAuth
    u, pw = rd.get_credentials()
    sess = rd.earthdata_session(HTTPBasicAuth(u, pw))
    links, stations = [], set()
    from concurrent.futures import ThreadPoolExecutor
    for year, doy in p["days"]:
        sts = RS.pick_stations(REGION, RS.list_day(year, doy))
        yr2 = f"{year % 100:02d}"
        if not rd.ensure_brdc_nav(year, doy, yr2, "navx", work, sess):
            return {"status": "no_data", "reason": f"no broadcast orbits for {year}-{doy:03d}"}
        nav = dr.parse_nav(dr.decompress(work / f"navx{doy:03d}0.{yr2}n.gz"))
        with ThreadPoolExecutor(16) as ex:
            paths = list(ex.map(lambda s: RS.fetch_obs(s[0], year, doy, work), sts))
        for (sid, v), path in zip(sts, paths):
            if path is None:
                continue
            stations.add(sid)
            links += v7_links.extract_links(path, nav, sid, v["lat"], v["lon"], 0.0, dr.keplerian_to_ecef)
            path.unlink(missing_ok=True)
    if not links:
        return {"status": "no_data", "reason": "no NOAA CORS files for Hawaii on these days", "n_stations": 0}
    npz = work / f"{ev['usgs_id']}__{REGION}.npz"
    dr._dump_links(links, npz)
    c = L.load_case(npz)
    if c is None:
        return {"status": "no_data", "reason": "no usable satellite arcs", "n_stations": len(stations)}
    speeds, taus, kw = L.VARIANTS[VARIANT]
    meta = {"quake_utc": ev["quake_utc"].replace("Z", "+00:00"), "lat": ev["lat"], "lon": ev["lon"]}
    res = L.evaluate(c, meta, speeds, taus, **kw)
    S = float(res["S"])
    return {"status": "done", "region": REGION, "S": round(S, 3), "threshold_S": THRESHOLD_S,
            "detected": S > THRESHOLD_S, "speed_ms": res.get("v"), "tau_min": res.get("tau"),
            "links_on_front": res.get("links_on"), "stations_on_front": res.get("stations_on"),
            "n_stations": len(stations), "n_links": int(len(np.unique(c["link"]))),
            "arrival_h_est": p["arrival_h_est"], "rule": f"{VARIANT}, S > {THRESHOLD_S} (frozen {RULE_FROZEN})"}


def update_queue(queue: dict, now: datetime | None = None) -> int:
    """Score up to MAX_PER_CYCLE events whose Hawaii data is complete."""
    now = now or datetime.now(timezone.utc)
    done = 0
    for ev in sorted(queue.get("events", []), key=lambda e: e.get("quake_utc") or "", reverse=True):
        if done >= MAX_PER_CYCLE:
            break
        if ev.get("lat") is None or not ev.get("quake_utc"):
            continue
        cur = ev.get("ionosphere_live") or {}
        if cur.get("status") in ("done", "not_applicable", "gave_up", "no_data", "error"):
            continue
        q = datetime.fromisoformat(ev["quake_utc"].replace("Z", "+00:00"))
        if now - q > timedelta(days=GIVE_UP_DAYS):
            if cur:
                ev["ionosphere_live"] = {**cur, "status": "gave_up"}
            continue
        try:
            p = plan(ev)
        except Exception as e:
            log.warning("iono plan %s: %s", ev.get("usgs_id"), e)
            continue
        if p is None:
            ev["ionosphere_live"] = {"status": "not_applicable", "reason": "wave does not reach Hawaii from outside within 20 h"}
            continue
        if now < p["ready_utc"]:
            ev["ionosphere_live"] = {"status": "waiting", "ready_utc": p["ready_utc"].isoformat(),
                                     "arrival_h_est": p["arrival_h_est"]}
            continue
        try:
            res = run_event(ev)
        except Exception as e:
            log.warning("iono run %s: %s", ev.get("usgs_id"), e)
            res = {"status": "error", "reason": str(e)[:200]}
        res["computed_utc"] = now.isoformat()
        res["attempts"] = cur.get("attempts", 0) + 1
        if res["status"] in ("no_data", "error") and res["attempts"] < 4:
            res["status_detail"] = res["status"]
            res["status"] = "retrying"
        ev["ionosphere_live"] = res
        done += 1
    return done


if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO)
    qp = Path("event_queue.json")
    queue = json.loads(qp.read_text(encoding="utf-8"))
    ids = set(sys.argv[1:])
    for ev in queue["events"]:
        if ids and ev["usgs_id"] in ids:
            print(ev["usgs_id"], json.dumps(run_event(ev), indent=1))
