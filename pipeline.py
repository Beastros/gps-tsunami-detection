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
import notify_discord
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

    # Discord (same webhook as predictions): Pacific near-misses — phone push via Discord app
    if near_misses:
        try:
            notify_discord.send_near_miss_alerts(near_misses)
        except Exception as d_err:
            log.warning("Discord near-miss notification failed: %s", d_err)

    # Phone alerts: new qualifying events, and big Pacific quakes that did not qualify
    if new > 0:
        new_events = [e for e in queue["events"] if e.get("status") == "queued"][-new:]
        for _ev in new_events:
            alerts.once(f"queued:{_ev['usgs_id']}", alerts.event_queued, _ev)
    for _nm in near_misses or []:
        try:
            if float(_nm.get("mag") or 0) >= alerts.near_miss_min_mag() and _nm.get("reason") != "below threshold":
                alerts.once(f"nearmiss:{_nm.get('ts')}:{_nm.get('place')}", alerts.big_quake_not_queued, _nm)
        except Exception as a_err:
            log.warning("Near-miss phone alert failed: %s", a_err)

    # Step 2: Rolling RINEX cache + retroactive probe + event download
    log.info("\n[2/4] RINEX cache refresh + retroactive check + event download...")
    retro_triggered = rinex_downloader.main() or []
    for _info in retro_triggered:
        try:
            notify_discord.send_retroactive_triggered(_info)
        except Exception as d_err:
            log.warning("Discord retro trigger alert failed: %s", d_err)

    # Step 3: Run detector
    log.info("\n[3/4] Running detector...")
    detector_runner.main()

    # Discord alerts for newly predicted events (incl. retroactive re-runs)
    _queue = usgs_listener.load_queue()
    for _evt in _queue.get("events", []):
        if _evt.get("status") == "predicted" and not _evt.get("discord_alerted"):
            try:
                if _evt.get("retroactive_trigger") or _evt.get("retro_trigger_reason"):
                    notify_discord.send_retroactive_completed(_evt)
                    _evt.pop("retroactive_pending", None)
                else:
                    notify_discord.send_detection_alert(_evt)
            except Exception as d_err:
                log.warning("Discord detection alert failed: %s", d_err)
            _evt["discord_alerted"] = True
    # Phone alert with the detector result: first result, a change of verdict, and
    # the final result. Only for recent events (not retroactive re-runs of old ones).
    for _evt in _queue.get("events", []):
        if _evt.get("status") not in ("predicted", "scored") or not _evt.get("prediction"):
            continue
        try:
            _age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(
                _evt["quake_utc"].replace("Z", "+00:00"))).total_seconds() / 3600
            if _age_h <= 72:
                alerts.once(alerts.result_key(_evt), alerts.detector_result, _evt)
        except Exception as a_err:
            log.warning("Result phone alert failed: %s", a_err)
    for _evt in _queue.get("events", []):
        if _evt.get("retroactive_pending") and _evt.get("status") == "rinex_failed":
            try:
                notify_discord.send_retroactive_aborted(
                    _evt, "Download returned 0 files; will retry on a later cycle if CDDIS fills in."
                )
            except Exception as d_err:
                log.warning("Discord retro abort alert failed: %s", d_err)
            _evt.pop("retroactive_pending", None)
    usgs_listener.save_queue(_queue)

    # Step 4: Score
    log.info("\n[4/4] Scoring predictions...")
    scorer.main()

    # Step 5: DYFI shake ping map -- V8
    log.info("\n[DYFI] Updating shake ping map...")
    dyfi_poller.run()

    # Step 5b: event reports (reports/<id>.json, shown by report.html)
    try:
        import report_builder
        _n = report_builder.build_all()
        log.info(f"\n[REPORTS] {_n} event report(s) built")
    except Exception as r_err:
        log.warning("Report build failed: %s", r_err)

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
            notify_discord.send_pipeline_error("pipeline", str(e))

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

