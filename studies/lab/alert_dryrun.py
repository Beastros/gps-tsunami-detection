"""Replay past events through event_tracker + alerts, printing every push that
would have gone out (nothing is sent). Real DART and tide-gauge data, fetched
only up to each simulated 'now'."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import alerts  # noqa: E402
import event_tracker  # noqa: E402

CASES = [
    {"usgs_id": "us6000qw60", "magnitude": 8.8, "place": "off Kamchatka, Russia", "lat": 52.512, "lon": 160.324,
     "quake_utc": "2025-07-29T23:24:52+00:00"},
    {"usgs_id": "official20110311054624120_30", "magnitude": 9.1, "place": "off Tohoku, Japan", "lat": 38.297,
     "lon": 142.373, "quake_utc": "2011-03-11T05:46:24+00:00"},
    {"usgs_id": "us7000sui3", "magnitude": 7.4, "place": "off Kamchatka, Russia (Jun 2026)", "lat": 52.9,
     "lon": 160.9, "quake_utc": "2026-06-19T06:52:34+00:00"},
    {"usgs_id": "us6000u4j2", "magnitude": 6.9, "place": "Vanuatu (below push threshold)", "lat": -14.056,
     "lon": 165.546, "quake_utc": "2026-10-24T02:31:28+00:00"},
    {"usgs_id": "quiet_test", "magnitude": 8.0, "place": "QUIET DAY test (no real quake)", "lat": 52.512,
     "lon": 160.324, "quake_utc": "2025-07-22T23:24:52+00:00"},
]
STEPS_MIN = [5, 20, 35, 50, 65, 80, 95, 120, 150, 180, 240, 300, 360, 420, 480, 540, 600, 660, 720]

sent = []


def fake_send(title, body, sms_text=None, priority="default", tags=None):
    sent.append((alerts.NOW, title, sms_text, body))
    return {"dryrun": True}


alerts.send = fake_send
alerts.configured_channels = lambda: ["dryrun"]
state = {"sent": {}}
alerts._load_state = lambda: state
alerts._save_state = lambda s: None

for ev in CASES:
    sent.clear()
    state["sent"] = {}
    q = datetime.fromisoformat(ev["quake_utc"])
    print("\n" + "=" * 78 + f"\n{ev['place']}  M{ev['magnitude']}  {ev['quake_utc']}\n" + "=" * 78)
    for i, m in enumerate(STEPS_MIN):
        now = q + timedelta(minutes=m)
        alerts.NOW = now
        due = event_tracker.update(ev, now=now)
        if i == 0 and float(ev["magnitude"]) >= alerts.quake_min_mag():
            alerts.once(f"queued:{ev['usgs_id']}", alerts.quake_alert, ev)
        alerts.dispatch(due)
        tr = ev["tracker"]
        d, g = tr.get("dart") or {}, tr.get("gauges") or {}
        st = {}
        for b in d.get("buoys", []):
            st[b["status"]] = st.get(b["status"], 0) + 1
        print(f"  +{m:4d} min  stage={tr.get('stage'):11s} buoys={st} gauges_arrived={g.get('arrived')}")
    event_tracker.serialisable(ev)
    print(f"\n  PUSHES ({len(sent)}):")
    for t, title, sms, body in sent:
        print(f"  [{(t - q).total_seconds() / 60:+.0f} min] TEXT: {sms}")
    if ev["tracker"].get("gauges"):
        print("\n  Gauge arrivals vs forecast:")
        for p in ev["tracker"]["gauges"]["places"]:
            if p["status"] in ("arrived", "none_seen"):
                print(f"    {p['name']:24s} {p['status']:9s} forecast {p['predicted_arrival_h']:5.2f} h"
                      + (f"  observed {p['arrival_h']:5.2f} h ({p['error_min']:+d} min)  max {p['max_m']} m"
                         if p["status"] == "arrived" else f"  peak {p.get('peak_m')} m"))
