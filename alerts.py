"""
Phone alerts for seismic events and detector results
=====================================================
Sends the same short alert through every channel that is configured. Channels
are optional and independent; set the variables in .env (local) or as GitHub
repository secrets (CI).

  ntfy push (free, recommended)   NTFY_TOPIC            e.g. gpstsu-7f3k9q2m
                                  NTFY_SERVER           optional, default https://ntfy.sh
  Email (Gmail app password)      NOTIFY_EMAIL, NOTIFY_APP_PASSWORD
                                  NOTIFY_TO             optional, comma list (default NOTIFY_EMAIL)
  SMS via Twilio (paid)           TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM, SMS_TO
  Discord webhook                 DISCORD_WEBHOOK_URL   posts with @everyone so the phone app
                                  notifies even on "only @mentions" servers
                                  (DISCORD_ALERT_MENTION=none to turn the mention off)

US carriers have shut down their email-to-text gateways (AT&T June 2025;
Verizon and T-Mobile earlier), so an email sent to <number>@vtext.com etc. no
longer arrives. Use ntfy (push) or Twilio (real SMS) instead.

Alert ladder (one push per step per event; event_tracker.py decides when):
  quake_alert(event)         M>=ALERT_QUAKE_MIN_MAG (7.0) Pacific quake queued: tsunami
                             POSSIBLE, with forecast arrival times for Hawaii, the
                             West Coast and Alaska (real ocean-depth travel times)
  confirmed(event)           a deep-ocean DART buoy's own tsunami trigger fired:
                             tsunami CONFIRMED, wave size at the buoy, arrival times
  no_tsunami(event)          3+ buoys in the wave's path saw nothing: stand down
  arrived((event, place))    waves measured at a US tide gauge (first per region)
  big_quake_not_queued(nm)   M>=ALERT_NEAR_MISS_MIN_MAG (7.5) Pacific quake that is
                             deep or strike-slip, so no tsunami check
The GPS-ionosphere detectors are research: their results are on the dashboard,
not pushed. Times are shown in ALERT_TZ (default America/New_York).

Test all configured channels:  python alerts.py --test
"""

from __future__ import annotations

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

import requests

log = logging.getLogger(__name__)

DASHBOARD_URL = "https://beastros.github.io/gps-tsunami-detection/"
HTTP_TIMEOUT = 20


def _load_env(path: str = ".env") -> None:
    try:
        raw = open(path, "rb").read().lstrip(b"\xef\xbb\xbf").decode("utf-8")
    except OSError:
        return
    for line in raw.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_env()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def configured_channels() -> list[str]:
    ch = []
    if _env("DISCORD_WEBHOOK_URL"):
        ch.append("discord")
    if _env("NTFY_TOPIC"):
        ch.append("ntfy")
    if _env("NOTIFY_EMAIL") and _env("NOTIFY_APP_PASSWORD"):
        ch.append("email")
    if all(_env(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM", "SMS_TO")):
        ch.append("sms")
    return ch


# ── Channels ───────────────────────────────────────────────────────────────

def _send_ntfy(title: str, body: str, priority: str, tags: list[str]) -> bool:
    server = _env("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    r = requests.post(
        f"{server}/{_env('NTFY_TOPIC')}",
        data=body.encode("utf-8"),
        headers={
            "Title": title.encode("ascii", "replace").decode(),
            "Priority": priority,
            "Tags": ",".join(tags),
            "Click": DASHBOARD_URL,
        },
        timeout=HTTP_TIMEOUT,
    )
    r.raise_for_status()
    return True


def _send_discord(title: str, body: str, priority: str) -> bool:
    mention = _env("DISCORD_ALERT_MENTION", "@everyone")
    mention = "" if mention.lower() == "none" else mention + " "
    colour = {"urgent": 0xFF4A4A, "high": 0xFFA726}.get(priority, 0x00C8FF)
    r = requests.post(
        _env("DISCORD_WEBHOOK_URL"),
        json={
            "content": f"{mention}**{title}**",
            "allowed_mentions": {"parse": ["everyone"]},
            "embeds": [{"description": body[:3900], "color": colour, "url": DASHBOARD_URL,
                        "title": "Open dashboard"}],
        },
        timeout=HTTP_TIMEOUT,
    )
    r.raise_for_status()
    return True


def _send_email(title: str, body: str) -> bool:
    addr = _env("NOTIFY_EMAIL")
    pwd = _env("NOTIFY_APP_PASSWORD").replace(" ", "")
    to = [a.strip() for a in (_env("NOTIFY_TO") or addr).split(",") if a.strip()]
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = addr
    msg["To"] = ", ".join(to)
    msg.set_content(body + f"\n\n{DASHBOARD_URL}\n")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(addr, pwd)
        s.send_message(msg)
    return True


def _send_sms(sms_text: str) -> bool:
    sid = _env("TWILIO_ACCOUNT_SID")
    ok = True
    for to in [n.strip() for n in _env("SMS_TO").split(",") if n.strip()]:
        r = requests.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
            data={"From": _env("TWILIO_FROM"), "To": to, "Body": sms_text[:320]},
            auth=(sid, _env("TWILIO_AUTH_TOKEN")),
            timeout=HTTP_TIMEOUT,
        )
        if r.status_code >= 300:
            log.error("Twilio SMS to %s failed: %s %s", to, r.status_code, r.text[:200])
            ok = False
    return ok


def send(title: str, body: str, sms_text: str | None = None,
         priority: str = "default", tags: list[str] | None = None) -> dict:
    """Send through every configured channel. Never raises; returns {channel: ok}."""
    results = {}
    channels = configured_channels()
    if not channels:
        log.warning("No alert channel configured (NTFY_TOPIC / NOTIFY_EMAIL / TWILIO_*) — alert not sent: %s", title)
        return results
    for ch in channels:
        try:
            if ch == "discord":
                results[ch] = _send_discord(title, body, priority)
            elif ch == "ntfy":
                results[ch] = _send_ntfy(title, body, priority, tags or [])
            elif ch == "email":
                results[ch] = _send_email(title, body)
            elif ch == "sms":
                results[ch] = _send_sms(sms_text or f"{title}. {body}")
        except Exception as e:
            log.error("Alert via %s failed: %s", ch, e)
            results[ch] = False
    log.info("Alert sent (%s): %s", ", ".join(f"{k}={'ok' if v else 'FAILED'}" for k, v in results.items()), title)
    try:  # remembered for the dashboard's "Phone alerts" health light
        from datetime import datetime, timezone
        st = _load_state()
        st["last_delivery"] = {"when": datetime.now(timezone.utc).isoformat(), "title": title,
                               "ok": any(results.values()),
                               "detail": ", ".join(f"{k}={'ok' if v else 'failed'}" for k, v in results.items())}
        _save_state(st)
    except Exception:
        pass
    return results


# ── Alert types ────────────────────────────────────────────────────────────

OFFICIAL = "Official alerts: tsunami.gov"


def _tz():
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(_env("ALERT_TZ", "America/New_York"))
    except Exception:
        return ZoneInfo("America/New_York")


def _clock(iso: str) -> str:
    """'7:24 pm ET' style local clock time."""
    from datetime import datetime
    t = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(_tz())
    return t.strftime("%-I:%M %p").lower() + " " + (t.tzname() or "")


def _in(hours: float) -> str:
    m = int(round(hours * 60))
    return f"{m // 60}h{m % 60:02d}m" if m >= 60 else f"{m} min"


NOW = None   # dry runs set this to replay a past event at a chosen moment


def _now():
    from datetime import datetime, timezone
    return NOW or datetime.now(timezone.utc)


def _hours_from_now(iso: str) -> float:
    from datetime import datetime
    return (datetime.fromisoformat(iso.replace("Z", "+00:00")) - _now()).total_seconds() / 3600


GROUP_LABEL = {"hawaii": "Hawaii", "west_coast": "West Coast", "alaska": "Alaska", "pacific_islands": "Pacific isl."}


def _arrivals(ev: dict, n: int = 3, future_only: bool = True) -> list[str]:
    import event_tracker
    rows = (ev.get("tracker") or {}).get("forecast") or []
    out = []
    for r in event_tracker.headline_places(rows):
        if not r.get("arrival_utc"):
            continue
        if future_only and _hours_from_now(r["arrival_utc"]) < -0.25:
            continue
        out.append(f"{r['name']} {_clock(r['arrival_utc'])}")
        if len(out) >= n:
            break
    return out


def _link(ev: dict) -> str:
    return f"{DASHBOARD_URL}report.html?id={ev['usgs_id']}"


def quake_alert(ev: dict) -> dict:
    mag, place = ev.get("magnitude", "?"), ev.get("place", "?")
    arr = _arrivals(ev)
    if ev.get("low_tsunami_potential"):
        ft = (ev.get("focal_mechanism") or {}).get("fault_type") or "sideways"
        title = f"M{mag} {place}: big tsunami unlikely ({ft})"
        body = (f"M{mag} earthquake, {place}, at {_clock(ev['quake_utc'])}. The fault moved {ft}, which rarely "
                f"makes a large tsunami, but official centres may still issue a local warning. Watching ocean buoys; "
                f"you will get CONFIRMED or STAND DOWN next.\n"
                + ("If a tsunami formed, first waves would reach:\n  " + "\n  ".join(arr) + "\n" if arr else "")
                + f"{_link(ev)}\n{OFFICIAL}")
        sms = (f"M{mag} {place} {_clock(ev['quake_utc'])}. {ft.capitalize()} fault: big tsunami unlikely; "
               f"watching buoys. Check tsunami.gov for local warnings. {_link(ev)}")
        return send(title, body, sms, priority="high", tags=["warning", "ocean"])
    title = f"M{mag} {place}: tsunami possible"
    body = (f"M{mag} earthquake, {place}, at {_clock(ev['quake_utc'])}. A tsunami is possible but not confirmed.\n"
            + ("If one formed, first waves would reach:\n  " + "\n  ".join(arr) + "\n" if arr else "")
            + "Watching deep-ocean buoys in its path; you will get CONFIRMED or NO TSUNAMI next.\n"
            + f"{_link(ev)}\n{OFFICIAL}")
    sms = (f"M{mag} {place} {_clock(ev['quake_utc'])}. Tsunami POSSIBLE. "
           + ("If so: " + "; ".join(arr) + ". " if arr else "")
           + f"Watching buoys. {_link(ev)}")
    return send(title, body, sms, priority="high", tags=["warning", "ocean"])


def ftin(m: float) -> str:
    """Wave height in feet and inches (US texts); data stay in metres."""
    inch = abs(m) * 39.3701
    if inch < 0.5:
        return "under 1 in"
    if inch < 11.5:
        return f"{round(inch)} in"
    f, r = divmod(round(inch), 12)
    return f"{f} ft {r} in" if r else f"{f} ft"


def confirmed(ev: dict) -> dict:
    d = (ev.get("tracker") or {}).get("dart") or {}
    f = d.get("first_confirmation") or {}
    amp = d.get("max_amplitude_m") or f.get("amplitude_m")
    n = d.get("confirmed", 0)
    arr = _arrivals(ev)
    title = f"TSUNAMI CONFIRMED: M{ev.get('magnitude')} {ev.get('place')}"
    seen = (f"Deep-ocean buoy {f.get('buoy')} ({f.get('name')}) tripped its tsunami trigger; "
            f"largest wave so far {ftin(amp)}" if amp is not None else "A deep-ocean buoy measured the wave")
    body = (f"{seen}; {n} buoy(s) confirm so far. (Open-ocean height; waves grow near shore.)\n"
            + ("First waves:\n  " + "\n  ".join(arr) + "\n" if arr else "")
            + f"{_link(ev)}\n{OFFICIAL}")
    sms = (f"TSUNAMI CONFIRMED M{ev.get('magnitude')} {ev.get('place')}: "
           + (f"{ftin(amp)} in open ocean (grows near shore). " if amp is not None else "seen by ocean buoy. ")
           + ("First waves: " + "; ".join(arr) + ". " if arr else "") + OFFICIAL)
    return send(title, body, sms, priority="urgent", tags=["rotating_light", "ocean"])


def no_tsunami(ev: dict) -> dict:
    d = (ev.get("tracker") or {}).get("dart") or {}
    n = sum(1 for b in d.get("buoys", []) if b["status"] == "no_signal")
    title = f"No significant tsunami: M{ev.get('magnitude')} {ev.get('place')}"
    body = (f"{n} deep-ocean buoys in the wave's path passed their arrival window without triggering. "
            f"A damaging distant tsunami is unlikely; small sea-level wiggles are still possible near the quake. "
            f"Tide gauges stay on the dashboard.\n{_link(ev)}")
    sms = (f"Stand down: no significant tsunami from M{ev.get('magnitude')} {ev.get('place')}. "
           f"{n} ocean buoys saw nothing.")
    return send(title, body, sms, priority="default", tags=["white_check_mark"])


def arrived(arg) -> dict:
    ev, p = arg
    rows = (ev.get("tracker") or {}).get("forecast") or []
    nxt = [r for r in rows if r.get("arrival_utc") and r.get("group") != p.get("group")
           and _hours_from_now(r["arrival_utc"]) > 0.1]
    nxt_txt = f" Next: {nxt[0]['name']} {_clock(nxt[0]['arrival_utc'])}." if nxt else ""
    title = f"Waves arriving: {p['name']} {ftin(p['max_m'])}"
    body = (f"Tsunami waves measured at the {p['name']} tide gauge: {ftin(p['max_m'])} so far, "
            f"first at {_clock(p['arrival_utc'])} (forecast {_clock(p['predicted_arrival_utc'])})."
            f"{nxt_txt}\n{_link(ev)}\n{OFFICIAL}")
    sms = f"Waves at {p['name']}: {ftin(p['max_m'])} at {_clock(p['arrival_utc'])}.{nxt_txt}"
    return send(title, body, sms, priority="high", tags=["ocean"])


def big_quake_not_queued(nm: dict) -> dict:
    mag, place = nm.get("magnitude") or nm.get("mag", "?"), nm.get("place", "?")
    reason = nm.get("reason", "did not meet the tsunami-check criteria")
    title = f"M{mag} {place}: not a tsunami type"
    body = f"M{mag} earthquake, {place}. No tsunami check: {reason}. Quakes like this rarely make tsunamis."
    sms = f"M{mag} {place}: {reason}; tsunami unlikely."
    return send(title, body, sms, priority="default", tags=["earth_americas"])


def quake_min_mag() -> float:
    try:
        return float(_env("ALERT_QUAKE_MIN_MAG", "7.0"))
    except ValueError:
        return 7.0


def _track_hours() -> float:
    try:
        import event_tracker
        return float(event_tracker.TRACK_HOURS)
    except Exception:
        return 30.0


def _event_age_h(ev: dict) -> float | None:
    from datetime import datetime, timezone
    raw = ev.get("quake_utc")
    if not raw:
        return None
    try:
        quake = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - quake).total_seconds() / 3600


def quake_alert_pending(ev: dict) -> bool:
    """True when an M7+ live event still needs its first phone text."""
    uid = ev.get("usgs_id")
    if not uid or ev.get("backfilled"):
        return False
    try:
        if float(ev.get("magnitude") or 0) < quake_min_mag():
            return False
    except (TypeError, ValueError):
        return False
    if f"queued:{uid}" in _load_state().get("sent", {}):
        return False
    age = _event_age_h(ev)
    return age is not None and age <= _track_hours()


def send_quake_alerts(queue: dict, new_ids: list | None = None) -> bool:
    """Send the quake text for new M7+ events, and retry a failed first send
    while the event is still inside the 30 h watch. Returns True if any send
    succeeded on this call."""
    new_id_set = set(new_ids or [])
    sent_any = False
    for ev in queue.get("events", []):
        uid = ev.get("usgs_id")
        if not uid:
            continue
        try:
            mag_ok = float(ev.get("magnitude") or 0) >= quake_min_mag()
        except (TypeError, ValueError):
            mag_ok = False
        if not mag_ok:
            continue
        is_new = uid in new_id_set
        if not is_new and not quake_alert_pending(ev):
            continue
        res = once(f"queued:{uid}", quake_alert, ev)
        if res and any(res.values()):
            sent_any = True
    return sent_any


def retry_missing_quake_alerts(queue: dict) -> bool:
    """Fast-path retry: do not re-run the buoy/gauge tracker every minute."""
    return send_quake_alerts(queue, [])


def after_poll(queue: dict, new_ids: list, near_misses: list | None = None) -> None:
    """Shared by pipeline.py (every 15 min) and fast_quake.py (every minute):
    update trackers, send the quake alert for new events, then any due ladder steps."""
    import event_tracker
    due = []
    try:
        due = event_tracker.run(queue)
    except Exception as e:
        log.warning("Event tracker failed: %s", e)
    send_quake_alerts(queue, new_ids)
    dispatch(due)
    for nm in near_misses or []:
        try:
            if float(nm.get("mag") or 0) >= near_miss_min_mag() and nm.get("reason") != "below threshold":
                once(f"nearmiss:{nm.get('ts')}:{nm.get('place')}", big_quake_not_queued, nm)
        except Exception as e:
            print(f"[alerts] near-miss alert failed: {e}")


def dispatch(due: list) -> None:
    """Send the tracker's due alerts once each, in ladder order."""
    fns = {"confirmed": confirmed, "no_tsunami": no_tsunami, "arrived": arrived}
    for key, kind, payload in due:
        ev = payload[0] if isinstance(payload, tuple) else payload
        if float(ev.get("magnitude") or 0) < quake_min_mag():
            continue
        if kind == "no_tsunami" and f"confirmed:{ev['usgs_id']}" in _load_state().get("sent", {}):
            continue
        once(key, fns[kind], payload)


# ── De-duplication (alert_state.json, committed by CI like the other JSON) ──

STATE_FILE = "alert_state.json"


def _load_state() -> dict:
    import json
    try:
        return json.load(open(STATE_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return {"sent": {}}


def _save_state(state: dict) -> None:
    import json
    from datetime import datetime, timedelta, timezone
    cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    state["sent"] = {k: v for k, v in state.get("sent", {}).items() if v >= cutoff}
    json.dump(state, open(STATE_FILE, "w", encoding="utf-8"), indent=1, sort_keys=True)


def once(key: str, fn, *args) -> dict | None:
    """Run fn(*args) unless an alert with this key was already sent (and a channel exists)."""
    from datetime import datetime, timezone
    state = _load_state()
    if key in state.get("sent", {}):
        return None
    if not configured_channels():
        return None
    res = fn(*args)
    if res and any(res.values()):
        state = _load_state()  # send() may have updated it
        state.setdefault("sent", {})[key] = datetime.now(timezone.utc).isoformat()
        _save_state(state)
    return res


def near_miss_min_mag() -> float:
    try:
        return float(_env("ALERT_NEAR_MISS_MIN_MAG", "7.5"))
    except ValueError:
        return 7.5


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Phone alerts")
    ap.add_argument("--test", action="store_true", help="send a test alert through every configured channel")
    a = ap.parse_args()
    print("Configured channels:", configured_channels() or "none")
    if a.test:
        res = send("Test alert: GPS tsunami pipeline",
                   "If you can read this on your phone, alerts work.",
                   "GPS tsunami pipeline test alert: alerts work.", priority="default", tags=["test_tube"])
        print(res)
        raise SystemExit(0 if res and all(res.values()) else 1)
