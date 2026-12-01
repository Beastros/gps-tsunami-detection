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

Alert types:
  event_queued(event)        a qualifying Pacific earthquake was queued
  detector_result(event)     the detector produced a (provisional or final) result
  big_quake_not_queued(nm)   an M>=ALERT_NEAR_MISS_MIN_MAG Pacific quake did not qualify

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

def _when(ev: dict) -> str:
    return (ev.get("quake_utc") or "")[:16].replace("T", " ") + " UTC"


def event_queued(ev: dict) -> dict:
    mag, place = ev.get("magnitude", "?"), ev.get("place", "?")
    depth = ev.get("depth_km")
    title = f"Quake M{mag} {place}"
    body = (f"M{mag} earthquake, {place}, {_when(ev)}"
            + (f", depth {depth:.0f} km" if isinstance(depth, (int, float)) else "")
            + ".\nQualifies for a tsunami check. GPS data is checked from about 3 h after the quake "
              "and re-checked every 2 h; you will get the result here.")
    sms = f"QUAKE M{mag} {place} {_when(ev)}. Tsunami check started; result in ~3-5 h. {DASHBOARD_URL}"
    return send(title, body, sms, priority="high", tags=["warning", "ocean"])


def detector_result(ev: dict) -> dict:
    p = ev.get("prediction") or {}
    mag, place = ev.get("magnitude", "?"), ev.get("place", "?")
    stage = "provisional" if p.get("provisional") else "final"
    detected = bool(p.get("detected"))
    v6 = p.get("v6") or {}
    strict = bool(v6.get("detected"))
    conf = p.get("combined_confidence")
    n = len(p.get("stations_processed") or [])
    if strict:
        head = "SIGNAL"
        verdict = "tsunami-like ionospheric signal (strict moveout test significant"
        verdict += f", p={v6.get('p_value')})"
    elif detected:
        head = "Weak hint"
        verdict = ("loose pair test fired, strict test did not (the loose test also fires on most "
                   "quiet days, so treat this as noise unless confirmed)")
    else:
        head = "No signal"
        verdict = "no tsunami signal"
    title = f"{head} ({stage}): M{mag} {place}"
    lines = [f"Detector result ({stage}) for M{mag} {place}, {_when(ev)}: {verdict}.",
             f"Stations: {n}. Combined confidence: {conf if conf is not None else 'n/a'}. "
             f"Strict test: {v6.get('reason', 'n/a')}."]
    if detected and p.get("detection_method"):
        lines.append(f"Method: {p['detection_method']}.")
    wf = p.get("wave_forecast") or {}
    if detected and wf.get("predicted_wave_m") is not None:
        lines.append(f"Rough forecast at Hilo: {wf['predicted_wave_m'] * 100:.0f} cm (low accuracy).")
    lines.append("Research system, not an official warning. Follow NOAA/NWS tsunami.gov for official alerts.")
    sms = f"{head} ({stage}) M{mag} {place}. Research only; official: tsunami.gov"
    return send(title, "\n".join(lines), sms,
                priority="urgent" if strict else "default",
                tags=["rotating_light"] if strict else ["white_check_mark"])


def big_quake_not_queued(nm: dict) -> dict:
    mag, place = nm.get("magnitude") or nm.get("mag", "?"), nm.get("place", "?")
    reason = nm.get("reason", "did not meet the tsunami-check criteria")
    title = f"Quake M{mag} {place} (no tsunami check)"
    body = (f"M{mag} earthquake, {place}. Not queued for a tsunami check: {reason}.")
    sms = f"QUAKE M{mag} {place}. Not checked: {reason}."
    return send(title, body, sms, priority="default", tags=["earth_americas"])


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


def result_key(ev: dict) -> str:
    p = ev.get("prediction") or {}
    stage = "provisional" if p.get("provisional") else "final"
    v = "strict" if (p.get("v6") or {}).get("detected") else ("loose" if p.get("detected") else "none")
    return f"result:{ev['usgs_id']}:{stage}:{v}"


def near_miss_min_mag() -> float:
    try:
        return float(_env("ALERT_NEAR_MISS_MIN_MAG", "7.0"))
    except ValueError:
        return 7.0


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
