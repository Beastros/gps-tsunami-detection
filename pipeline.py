"""
GPS Tsunami Detector — Master Pipeline
========================================
Runs the full automated loop:
  1. Check USGS feed for new Pacific events
  2. Download RINEX for events ready (3h+ post-quake)
  3. Run frozen detector on downloaded data
  4. Score predictions against NOAA tide gauge (24h+ post-quake)
  5. Update running log

Usage:
  # Run once (manual trigger):
  python pipeline.py --once

  # Run continuously (every 15 min):
  python pipeline.py

  # Set up as Windows Task Scheduler job:
  # Action: python pipeline.py --once
  # Trigger: every 15 minutes

Environment variables needed:
  EARTHDATA_USER=mthhorn
  EARTHDATA_PASS=<your_password>

Or create a .env file with those lines (never commit to GitHub).
"""

import os
import time
import logging
import argparse
from datetime import datetime, timezone
from pathlib import Path

# Import pipeline modules
import usgs_listener
import rinex_downloader
import detector_runner
import scorer
import alerts
import pipeline_health
import dyfi_poller

LOG_FILE = "pipeline.log"
POLL_INTERVAL = 900  # 15 minutes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

def run_pipeline():
    """Run one full pipeline cycle."""
    log.info(f"\n{'='*55}")
    log.info(f"PIPELINE CYCLE  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    log.info(f"{'='*55}")

    # Step 1: Check USGS feed
    log.info("\n[1/4] Checking USGS feed...")
    queue = usgs_listener.load_queue()
    new, near_misses = usgs_listener.check_feed(queue)
    usgs_listener.save_queue(queue)
    usgs_listener.write_poll_log(new, queue, near_misses)
    log.info(f"  {new} new candidates")

    # Event tracker + alert ladder (shared with fast_quake.py, which polls every minute)
    try:
        new_ids = [e["usgs_id"] for e in queue["events"]][-new:] if new > 0 else []
        alerts.after_poll(queue, new_ids, near_misses)
        usgs_listener.save_queue(queue)
    except Exception as t_err:
        log.warning("Event tracker / alerts failed: %s", t_err)

    # Step 2: Rolling RINEX cache + retroactive probe + event download
    log.info("\n[2/4] RINEX cache refresh + retroactive check + event download...")
    retro_triggered = rinex_downloader.main() or []
    for _info in retro_triggered:
        log.info(f"  retroactive re-run queued: {_info}")

    # Step 3: Run detector
    log.info("\n[3/4] Running detector...")
    detector_runner.main()

    # GPS-ionosphere detector results are research: shown on the dashboard, not pushed.
    _queue = usgs_listener.load_queue()
    for _evt in _queue.get("events", []):
        if _evt.get("retroactive_pending") and _evt.get("status") in ("predicted", "scored", "rinex_failed"):
            _evt.pop("retroactive_pending", None)
    usgs_listener.save_queue(_queue)

    # Step 3b: research step 4, Hawaii ionosphere on NOAA CORS (frozen regional rule; dashboard only)
    try:
        import iono_live
        _q = usgs_listener.load_queue()
        _n = iono_live.update_queue(_q)
        usgs_listener.save_queue(_q)
        if _n:
            log.info(f"[IONO] Hawaii ionosphere scored for {_n} event(s)")
    except Exception as i_err:
        log.warning("Hawaii ionosphere step failed: %s", i_err)

    # Step 4: Score
    log.info("\n[4/4] Scoring predictions...")
    scorer.main()

    # Step 5: DYFI shake ping map -- V8
    log.info("\n[DYFI] Updating shake ping map...")
    dyfi_poller.run()

    # Step 5a: official tsunami.gov messages for each recent event (shown beside ours)
    try:
        import bulletins
        _q = usgs_listener.load_queue()
        _n = bulletins.update_queue(_q)
        usgs_listener.save_queue(_q)
        log.info(f"\n[OFFICIAL] tsunami.gov messages checked for {_n} event(s)")
    except Exception as b_err:
        log.warning("Official bulletin check failed: %s", b_err)

    # Step 5b: event reports (reports/<id>.json, shown by report.html)
    try:
        import report_builder
        _n = report_builder.build_all()
        log.info(f"\n[REPORTS] {_n} event report(s) built")
    except Exception as r_err:
        log.warning("Report build failed: %s", r_err)

    # Step 5c: scoreboard (reports/scoreboard.json, shown by scoreboard.html)
    try:
        import scoreboard
        _s = scoreboard.build()["summary"]
        log.info(f"[SCOREBOARD] {_s['events']} events, grades {_s['grades']}")
    except Exception as s_err:
        log.warning("Scoreboard failed: %s", s_err)

    # Step 6: live health checks -> health.json (dashboard lights + phone alert on failure)
    log.info("\n[HEALTH] Checking every data source and the alert path...")
    try:
        _h = pipeline_health.run_checks()
        for _k, _v in _h["checks"].items():
            log.info(f"  {_v['status'].upper():5} {_v['label']}: {_v['detail']}")
    except Exception as h_err:
        log.warning("Health checks failed: %s", h_err)

    log.info("\nCycle complete.")

def main(once=False):
    log.info("="*55)
    log.info("GPS Tsunami Detector — Live Pipeline")
    log.info("Parameters frozen: 2025-04-22")
    log.info("github.com/Beastros/gps-tsunami-detection")
    log.info("="*55)

    # Create .env reminder if not present
    if not Path(".env").exists():
        log.warning("No .env file found. Create one with:")
        log.warning("  EARTHDATA_USER=mthhorn")
        log.warning("  EARTHDATA_PASS=your_nasa_earthdata_password")

    while True:
        try:
            run_pipeline()
        except Exception as e:
            log.error(f"Pipeline cycle error: {e}")
            import traceback; traceback.print_exc()
            # pipeline_health.py raises a phone alert if cycles keep failing

        if once:
            # ── Fast poll check ────────────────────────────────────────────
            import json as _json
            from datetime import datetime as _dt, timezone as _tz
            _fp = Path("fast_poll.json")
            _fast = False
            if _fp.exists():
                try:
                    _state = _json.loads(_fp.read_text(encoding="utf-8"))
                    _exp   = _dt.fromisoformat(_state.get("expires_utc","2000-01-01T00:00:00+00:00"))
                    _fast  = _state.get("active", False) and _exp > _dt.now(_tz.utc)
                except Exception:
                    pass
            if _fast and os.environ.get("PIPELINE_NO_FAST_POLL") == "1":
                # CI: the next scheduled run picks the event up; looping here for up
                # to 2 h would hold the runner and block the scheduled runs behind it.
                log.info("Fast poll active, but PIPELINE_NO_FAST_POLL=1 -- exiting after one cycle.")
                _fast = False
            if _fast:
                _interval = _state.get("poll_interval_sec", 120)
                _mag      = _state.get("trigger_mag","?")
                _place    = _state.get("trigger_place","?")
                log.info(f"FAST POLL MODE: Mw{_mag} {_place} -- next cycle in {_interval}s")
                time.sleep(_interval)
                continue   # re-run pipeline cycle
            log.info("--once mode, done.")
            break

        log.info(f"\nSleeping {POLL_INTERVAL}s...")
        time.sleep(POLL_INTERVAL)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="GPS Tsunami Detector — Live Pipeline"
    )
    parser.add_argument("--once", action="store_true",
                        help="Run one cycle and exit")
    args = parser.parse_args()
    main(once=args.once)

