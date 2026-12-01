"""Backward-compatible wrapper: alerts now live in alerts.py (ntfy push, Gmail, Twilio SMS)."""
import alerts


def send_event_alert(events):
    for ev in events or []:
        alerts.once(f"queued:{ev['usgs_id']}", alerts.event_queued, ev)
