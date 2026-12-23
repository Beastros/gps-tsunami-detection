"""
Fast quake check (runs every minute between full pipeline cycles)
=================================================================
Polls the USGS feed; if a new qualifying Pacific quake appears it is queued,
its tsunami arrival forecast is computed, the phone alert goes out, and its
report is built, all within about a minute, instead of waiting for the next
15-minute cycle. Exit code 10 means something changed and should be committed.
"""
import logging
import sys

import alerts
import usgs_listener

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")


def main() -> int:
    queue = usgs_listener.load_queue()
    n_seen = len(queue.get("seen_ids", []))
    new, near_misses = usgs_listener.check_feed(queue)
    big_nm = [nm for nm in near_misses if float(nm.get("mag") or 0) >= alerts.near_miss_min_mag()]
    decided = [nm for nm in near_misses if float(nm.get("mag") or 0) >= usgs_listener.MW_THRESHOLD]
    if new == 0 and not big_nm:
        # A failed first quake text must be retried: the event is already in
        # seen_ids, so later polls would otherwise never call after_poll for it.
        if alerts.retry_missing_quake_alerts(queue):
            usgs_listener.save_queue(queue)
            return 10
        if decided:                     # M6.5+ judged not tsunami-type: commit so it is not re-fetched
            usgs_listener.save_queue(queue)
            return 10
        return 0
    new_ids = [e["usgs_id"] for e in queue["events"]][-new:] if new else []
    logging.info(f"fast check: {new} new event(s) {new_ids}, {len(big_nm)} big non-tsunami quake(s)")
    alerts.after_poll(queue, new_ids, big_nm)
    usgs_listener.save_queue(queue)
    try:
        import report_builder
        for eid in new_ids:
            report_builder.build_all(only=eid, fetch_gauges=False)
    except Exception as e:
        logging.warning(f"report build failed: {e}")
    return 10


if __name__ == "__main__":
    sys.exit(main())
