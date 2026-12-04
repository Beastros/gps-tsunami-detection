"""
Live pipeline health
====================
Runs at the end of every pipeline cycle and writes health.json, which drives the
status lights on the dashboard. Every light is the result of a real check made
in that cycle, never a hard-coded label. When a check turns red, or recovers,
a phone alert goes out (alerts.py).

    python pipeline_health.py          # run the checks and print them

Statuses: ok (green), warn (amber), fail (red), off (not configured / not checked).
"""

from __future__ import annotations

import json
import time
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

log = logging.getLogger(__name__)

HEALTH_FILE = Path("health.json")
TIMEOUT = 25
USGS_FEED = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson"
FAIL_CYCLES = 2          # consecutive failing cycles before a health page
SWPC_KP = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
NDBC = "https://www.ndbc.noaa.gov/data/realtime2/{}.dart"
DART_PROBES = ("51407", "21413", "46404", "52406")     # Hawaii, Japan, Oregon, Solomon Sea
GIRO_PROBE = ("GU513", "WP937", "KJ609", "AT138")      # ionosondes used by ionosonde_checker


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _res(status: str, detail: str, **extra) -> dict:
    return {"status": status, "detail": detail, "checked_utc": _now().isoformat(), **extra}


# ── Individual checks ──────────────────────────────────────────────────────

def check_usgs() -> dict:
    try:
        r = requests.get(USGS_FEED, timeout=TIMEOUT)
        r.raise_for_status()
        n = len(r.json().get("features", []))
        return _res("ok", f"feed reachable, {n} M4.5+ quakes this week")
    except Exception as e:
        return _res("fail", f"USGS feed unreachable: {e}")


def check_gps_archive() -> dict:
    """NASA CDDIS login + how many corridor stations posted hourly files recently."""
    try:
        import rinex_downloader as rd
        from requests.auth import HTTPBasicAuth
        user, pwd = rd.get_credentials()
        if not user or not pwd:
            return _res("fail", "Earthdata credentials missing")
        sess = rd.earthdata_session(HTTPBasicAuth(user, pwd))
        now = _now()
        y, doy = now.year, now.timetuple().tm_yday
        if now.hour < 2:  # very early in the UTC day: look at yesterday's last hours
            prev = now - timedelta(days=1)
            y, doy = prev.year, prev.timetuple().tm_yday
        sites = rd.hourly_sites(y, doy, sess)
        corridor = sorted(set(rd.all_corridor_station_ids()) & sites)
        n = len(corridor)
        status = "ok" if n >= 6 else "warn" if n >= 2 else "fail"
        return _res(status, f"{n} corridor stations posting hourly data", stations=corridor)
    except Exception as e:
        return _res("fail", f"CDDIS check failed: {e}")


def check_last_event() -> dict:
    """Stations and data the most recent processed event actually got."""
    try:
        q = json.loads(Path("event_queue.json").read_text(encoding="utf-8"))
    except Exception as e:
        return _res("fail", f"event_queue.json unreadable: {e}")
    done = [e for e in q.get("events", []) if e.get("prediction")]
    if not done:
        return _res("off", "no processed event yet")
    e = max(done, key=lambda x: x.get("detector_run_utc") or x.get("quake_utc", ""))
    p = e["prediction"]
    n = len(p.get("stations_processed") or [])
    consts = (p.get("constellation_agreement") or {}).get("n_available")
    status = "ok" if n >= 6 else "warn" if n >= 3 else "fail"
    return _res(status, f"last event {e['usgs_id']}: {n} stations, {consts or 0} constellations",
                event=e["usgs_id"], n_stations=n, n_constellations=consts)


def check_dart() -> dict:
    fresh = 0
    for b in DART_PROBES:
        try:
            r = requests.get(NDBC.format(b), timeout=TIMEOUT)
            if r.status_code != 200:
                continue
            for line in r.text.splitlines():
                if line and not line.startswith("#"):
                    y, mo, d, h, mi = (int(x) for x in line.split()[:5])
                    age_h = (_now() - datetime(y, mo, d, h, mi, tzinfo=timezone.utc)).total_seconds() / 3600
                    if age_h < 12:
                        fresh += 1
                    break
        except Exception:
            continue
    status = "ok" if fresh >= 2 else "warn" if fresh == 1 else "fail"
    return _res(status, f"{fresh}/{len(DART_PROBES)} probe buoys reporting in the last 12 h")


def check_space_weather() -> dict:
    """Kp feed. Only the research detector uses it, so a problem here is a warning, never a page.
    SWPC occasionally serves a truncated file: retry once before reporting."""
    err = None
    for attempt in range(2):
        try:
            r = requests.get(SWPC_KP, timeout=TIMEOUT)
            r.raise_for_status()
            rows = r.json()
            return _res("ok", f"NOAA SWPC Kp feed reachable ({len(rows)} rows)")
        except ValueError as e:
            err = f"SWPC sent a malformed file ({e})"
        except Exception as e:
            err = f"SWPC unreachable: {e}"
        if attempt == 0:
            time.sleep(5)
    return _res("warn", err + " (research input only; alerts unaffected)")


def check_ionosonde() -> dict:
    try:
        import ionosonde_checker as ic
        got = 0
        t = _now() - timedelta(hours=6)
        for code in GIRO_PROBE:
            try:
                series = ic.fetch_fof2(code, t, hours_before=6, hours_after=0)
                if series is not None and len(series) > 0:
                    got += 1
            except Exception:
                continue
        status = "ok" if got >= 2 else "warn" if got == 1 else "fail"
        return _res(status, f"{got}/{len(GIRO_PROBE)} ionosondes returned foF2 for the last 6 h")
    except Exception as e:
        return _res("fail", f"ionosonde check failed: {e}")


def check_tide_gauges() -> dict:
    """NOAA CO-OPS gauges used by the coast stage: recent water level at a few key sites."""
    try:
        import gauge_live
        probe = {"1617760": "Hilo", "9419750": "Crescent City", "9410660": "Los Angeles", "9455090": "Seward"}
        end = _now()
        got = []
        for sid, name in probe.items():
            rows = gauge_live._get("water_level", sid, end - timedelta(hours=3), end)
            if rows and (end - rows[-1][0]) < timedelta(hours=2):
                got.append(name)
        status = "ok" if len(got) >= 3 else "warn" if got else "fail"
        return _res(status, f"{len(got)}/{len(probe)} key gauges reporting in the last 2 h"
                    + (f" ({', '.join(got)})" if got and len(got) < len(probe) else ""))
    except Exception as e:
        return _res("fail", f"tide gauge check failed: {e}")


def check_alerts() -> dict:
    try:
        import alerts
        ch = alerts.configured_channels()
        if not ch:
            return _res("fail", "no alert channel configured")
        st = alerts._load_state()
        last = st.get("last_delivery") or {}
        if last and not last.get("ok"):
            return _res("fail", f"last alert failed ({last.get('when', '')[:16]}): {last.get('detail', '')}",
                        channels=ch)
        when = (last.get("when") or "")[:16].replace("T", " ")
        return _res("ok", f"channels: {', '.join(ch)}" + (f"; last delivered {when} UTC" if when else ""),
                    channels=ch)
    except Exception as e:
        return _res("fail", f"alert check failed: {e}")


CHECKS = {
    "usgs": ("USGS earthquake feed", check_usgs),
    "gps_archive": ("NASA GPS archive (CDDIS)", check_gps_archive),
    "last_event": ("Data reaching the detector", check_last_event),
    "dart": ("DART buoys (NOAA NDBC)", check_dart),
    "space_weather": ("Space weather (NOAA SWPC)", check_space_weather),
    "tide_gauges": ("NOAA tide gauges", check_tide_gauges),
    "alerts": ("Phone alerts", check_alerts),
}


def run_checks(notify: bool = True) -> dict:
    try:
        prev = json.loads(HEALTH_FILE.read_text(encoding="utf-8"))
    except Exception:
        prev = {}
    checks = {}
    for key, (label, fn) in CHECKS.items():
        try:
            r = fn()
        except Exception as e:
            r = _res("fail", f"check crashed: {e}")
        r["label"] = label
        old = (prev.get("checks") or {}).get(key, {})
        r["since_utc"] = old.get("since_utc") if old.get("status") == r["status"] else r["checked_utc"]
        r["fail_streak"] = (old.get("fail_streak", 0) + 1) if r["status"] == "fail" else 0
        r["paged"] = bool(old.get("paged")) and r["status"] == "fail"
        checks[key] = r
    worst = "ok"
    for r in checks.values():
        if r["status"] == "fail":
            worst = "fail"
        elif r["status"] == "warn" and worst == "ok":
            worst = "warn"
    health = {"generated_utc": _now().isoformat(), "overall": worst, "checks": checks,
              "cycle_interval_min": 15}
    if notify and prev.get("checks"):
        _notify_changes(prev["checks"], checks)      # marks paged checks before saving
    HEALTH_FILE.write_text(json.dumps(health, indent=1), encoding="utf-8")
    return health


def _notify_changes(old: dict, new: dict) -> None:
    import alerts
    # page only once a check has failed FAIL_CYCLES cycles in a row (one bad
    # response from a NOAA server is not an outage), and announce recovery only
    # for problems we actually paged about
    broke = [(k, v) for k, v in new.items()
             if v["status"] == "fail" and v.get("fail_streak", 0) >= FAIL_CYCLES and not v.get("paged")]
    for _, v in broke:
        v["paged"] = True
    fixed = [(k, v) for k, v in new.items()
             if (old.get(k) or {}).get("paged") and v["status"] in ("ok", "warn")]
    if broke:
        lines = [f"• {v['label']}: {v['detail']}" for _, v in broke]
        alerts.send(f"Pipeline problem: {', '.join(v['label'] for _, v in broke)}",
                    "\n".join(lines) + "\n\nDashboard lights show the live status.",
                    "Pipeline problem: " + "; ".join(v["label"] for _, v in broke),
                    priority="high", tags=["warning"])
    if fixed:
        alerts.send(f"Recovered: {', '.join(v['label'] for _, v in fixed)}",
                    "\n".join(f"• {v['label']}: {v['detail']}" for _, v in fixed),
                    priority="low", tags=["white_check_mark"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    h = run_checks(notify=os.environ.get("HEALTH_NOTIFY") == "1")
    for k, v in h["checks"].items():
        print(f"{v['status'].upper():5} {v['label']:32} {v['detail']}")
    print("OVERALL:", h["overall"])
