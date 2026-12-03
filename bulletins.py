"""
Official tsunami messages (tsunami.gov) for each tracked earthquake
===================================================================
The two US Tsunami Warning Centers publish every message they issue:
  PAAQ  National Tsunami Warning Center (Palmer, AK): Alaska, BC, US West Coast
  PHEB  Pacific Tsunami Warning Center (Honolulu): Hawaii, Guam, American Samoa,
        and threat messages for the rest of the Pacific
This module reads their public message archive (tsunami.gov/php/prevEventresults.php),
matches messages to our events by origin time and position, and pulls the alert
level, the regions named and any measured wave heights out of each message text.

Nothing here feeds the alert ladder: it is shown next to our own timeline so a
reader can compare, and the scoreboard uses it to grade timing.
"""
from __future__ import annotations

import html
import json
import logging
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

log = logging.getLogger(__name__)

SITE = "https://www.tsunami.gov"
ARCHIVE = SITE + "/php/prevEventresults.php"
UA = {"User-Agent": "gps-tsunami-detection research (github.com/Beastros/gps-tsunami-detection)"}
MATCH_MINUTES = 5          # origin-time agreement with USGS
MATCH_KM = 250             # epicentre agreement with USGS
CACHE = Path("data/bulletins")

# WMO product id -> (audience, kind). Kind is refined from the message text.
PRODUCTS = {
    "WEAK51": ("Alaska, BC, US West Coast", "alert"), "WEPA41": ("Alaska, BC, US West Coast", "alert"),
    "WEAK53": ("Alaska, BC, US West Coast", "information"), "WEPA43": ("Alaska, BC, US West Coast", "information"),
    "WEHW40": ("Hawaii", "alert"), "WEHW42": ("Hawaii", "information"),
    "WEGM40": ("Guam / CNMI", "alert"), "WEGM42": ("Guam / CNMI", "information"),
    "WEZS40": ("American Samoa", "alert"), "WEZS42": ("American Samoa", "information"),
    "WEPA40": ("Pacific (non-US)", "threat"), "WEPA42": ("Pacific (non-US)", "information"),
    "WECA40": ("Puerto Rico / USVI", "alert"), "WECA41": ("Caribbean (non-US)", "threat"),
    "WECA42": ("Puerto Rico / USVI", "information"), "WECA43": ("Caribbean (non-US)", "information"),
    "WEXX20": ("US East / Gulf", "alert"), "WEXX30": ("US East / Gulf", "alert"),
    "WEXX22": ("US East / Gulf", "information"), "WEXX32": ("US East / Gulf", "information"),
}
CENTRES = {"PAAQ": "National Tsunami Warning Center (Palmer, AK)",
           "PHEB": "Pacific Tsunami Warning Center (Honolulu)"}
LEVEL_RANK = {"warning": 4, "threat": 3, "advisory": 3, "watch": 2, "information": 1, "cancellation": 0}


def _km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


def _get(url, params=None, timeout=45):
    for _ in range(3):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout)
            if r.status_code == 200:
                return r.text
            if r.status_code == 404:
                return None
        except Exception as e:  # network blip
            log.debug("bulletins: %s %s", url, e)
    return None


def _ll(s):
    m = re.match(r"\s*(-?[\d.]+)\s*(?:&deg;|°)?\s*([NSEW])?", s)
    if not m:
        return None
    v = float(m.group(1))
    return -v if m.group(2) in ("S", "W") else v


def parse_archive(page: str) -> list[dict]:
    """Rows of the archive's results table -> message dicts (no text yet)."""
    out = []
    body = page.split('id="myTable"', 1)[-1]
    for tr in re.findall(r"(?s)<tr>\s*<td valign=\"middle\">.*?</tr>", body):
        tds = re.findall(r"(?s)<td[^>]*>(.*?)</td>", tr)
        if len(tds) < 8:
            continue
        txt = [html.unescape(re.sub(r"<[^>]+>", " ", t)).strip() for t in tds]
        m = re.search(r'href="(/events/(PAAQ|PHEB)/\d{4}/\d\d/\d\d/([^/]+)/(\d+)/([A-Z0-9]+)/\5\.txt)"', tr)
        if not m:
            continue
        try:
            issued = datetime.strptime(re.sub(r"\s+", " ", txt[0]), "%m-%d-%Y %H:%M:%S").replace(tzinfo=timezone.utc)
            origin = datetime.strptime(re.sub(r"\s+", " ", txt[1]), "%m-%d-%Y %H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        wmo = m.group(5)
        aud, kind = PRODUCTS.get(wmo, ("", "information"))
        try:
            mag = float(txt[2].split()[0])
        except (ValueError, IndexError):
            mag = None
        out.append({
            "centre": m.group(2), "twc_event": m.group(3), "number": int(m.group(4)), "wmo": wmo,
            "issued_utc": issued.isoformat(), "origin_utc": origin.isoformat(), "magnitude": mag,
            "lat": _ll(txt[4]), "lon": _ll(txt[5]), "location": re.sub(r"\s+", " ", txt[6]),
            "label": re.sub(r"\s+", " ", txt[7]), "audience": aud, "kind": kind,
            "url": SITE + m.group(1), "page": f"{SITE}/?p={m.group(1)[8:].rsplit('/', 2)[0]}",
        })
    return out


def fetch_archive(start: datetime, end: datetime, count: int = 200) -> list[dict]:
    page = _get(ARCHIVE, {"twc": "Any", "start_date": start.strftime("%Y-%m-%d"),
                          "end_date": end.strftime("%Y-%m-%d"), "bulletin_count": str(count), "Submit": "Submit"})
    return parse_archive(page) if page else []


# ── message text ────────────────────────────────────────────────
OBS_PTWC = re.compile(r"^\s*([A-Z][A-Z .,'()/-]*?[A-Z)])\s+(\d{1,2}\.\d)([NS])\s+(\d{1,3}\.\d)([EW])\s+(\d{4})Z?\s+"
                      r"(\d+\.\d+)\s*M", re.M)
OBS_LINE = re.compile(r"^\s{0,3}(\S.*?\S)\s{2,}.*?(\d+\.\d+)\s*(FT|M)\s*$", re.I)


def _ntwc_obs(text: str) -> list[dict]:
    """NTWC table rows: 'Adak  Alaska   2321  PDT Jul 29   2.7ft' (inside OBSERVATIONS)."""
    out, inside = [], False
    for line in text.splitlines():
        u = line.upper()
        if u.startswith("OBSERVATIONS OF TSUNAMI"):
            inside = True
            continue
        if inside and re.match(r"^[A-Z][A-Z ]{6,}$", line.strip()) and not line.startswith(" "):
            break                                   # next section heading
        if not inside:
            continue
        m = OBS_LINE.match(line)
        if m and not line.strip().startswith(("*", "-", "SITE")):
            v = float(m.group(2))
            hhmm = re.search(r"\s(\d{4})\s+[A-Z]{3,4}\b", line)
            out.append({"place": re.sub(r"\s+", " ", line[:30]).strip().title(), "time_hhmm": hhmm and hhmm.group(1),
                        "amplitude_m": round(v * 0.3048, 2) if m.group(3).upper() == "FT" else v})
    return out


def _level(head: str, flat: str) -> str:
    if re.search(r"CANCEL|NO LONGER (?:A|IN EFFECT)|HAS EXPIRED", head):
        return "cancellation"
    for key in ("WARNING", "ADVISORY", "WATCH"):
        if re.search(rf"TSUNAMI {key}", head):
            return key.lower()
    if "NO LONGER A TSUNAMI THREAT" in flat:
        return "cancellation"
    if re.search(r"HAZARDOUS TSUNAMI WAVES (?:ARE|IS|WERE) (?:POSSIBLE|FORECAST|OBSERVED)", flat):
        return "threat"
    for key in ("WARNING", "ADVISORY", "WATCH"):
        if re.search(rf"(?:A|THE) TSUNAMI {key}S? (?:IS|ARE|REMAINS?|CONTINUES?) (?:NOW )?(?:IN EFFECT|ISSUED)", flat):
            return key.lower()
    return "information"


def parse_text(text: str) -> dict:
    """Alert level, final/cancel flags and measured wave heights from one message."""
    up = text.upper()
    flat = re.sub(r"\s+", " ", up.replace("...", " "))
    head = ""
    m = re.search(r"^SUBJECT\s*-\s*(.+)$", up, re.M)            # PTWC messages for US states
    if m:
        head = m.group(1).strip()
    else:
        for line in text.splitlines():                           # "...A TSUNAMI WARNING IS NOW IN EFFECT..."
            t = line.strip()
            if t.startswith("...") and len(t) > 8:
                head = t.strip(". ").upper()
                break
    level = _level(head, flat)
    obs = []
    for m in OBS_PTWC.finditer(up):
        la = float(m.group(2)) * (-1 if m.group(3) == "S" else 1)
        lo = float(m.group(4)) * (-1 if m.group(5) == "W" else 1)
        obs.append({"place": m.group(1).title(), "lat": la, "lon": lo, "time_hhmm": m.group(6),
                    "amplitude_m": float(m.group(7))})
    if not obs:
        obs = _ntwc_obs(text)
    final = bool(re.search(r"(?:LAST|FINAL) (?:U\.S\. )?(?:NATIONAL TSUNAMI WARNING CENTER |PTWC )?(?:TSUNAMI )?"
                           r"(?:THREAT )?(?:MESSAGE|STATEMENT)", flat))
    return {"level": level, "final": final, "observations": obs, "headline": head.capitalize()[:160]}


def message_text(msg: dict, cache: Path | None = CACHE) -> str | None:
    key = f"{msg['centre']}_{msg['twc_event']}_{msg['number']}_{msg['wmo']}.txt"
    if cache and (cache / key).exists():
        return (cache / key).read_text(encoding="utf-8")
    t = _get(msg["url"])
    if t and cache:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / key).write_text(t, encoding="utf-8")
    return t


def for_event(ev: dict, messages: list[dict] | None = None, with_text: bool = True) -> dict:
    """Every official message about this earthquake, in issue order, plus a summary."""
    q = datetime.fromisoformat(ev["quake_utc"].replace("Z", "+00:00"))
    if messages is None:
        messages = fetch_archive(q - timedelta(days=1), q + timedelta(days=2))
    mine = []
    for m in messages:
        o = datetime.fromisoformat(m["origin_utc"])
        if abs((o - q).total_seconds()) > MATCH_MINUTES * 60:
            continue
        if m["lat"] is not None and m["lon"] is not None and _km(m["lat"], m["lon"], ev["lat"], ev["lon"]) > MATCH_KM:
            continue
        mm = dict(m)
        if with_text:
            t = message_text(m)
            if t:
                mm.update(parse_text(t))
        mm.setdefault("level", "information" if m["kind"] == "information" else m["kind"])
        mm["issued_h"] = round((datetime.fromisoformat(m["issued_utc"]) - q).total_seconds() / 3600, 3)
        mine.append(mm)
    mine.sort(key=lambda m: m["issued_utc"])
    top = max(mine, key=lambda m: LEVEL_RANK.get(m.get("level"), 1), default=None)
    us_alert = [m for m in mine if m.get("level") in ("warning", "advisory", "watch")]
    obs = {}
    for m in mine:
        for o in m.get("observations") or []:
            if o["amplitude_m"] > obs.get(o["place"], {}).get("amplitude_m", -1):
                obs[o["place"]] = {**o, "reported_in": f"{m['centre']} #{m['number']} {m['wmo']}"}
    return {
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "n_messages": len(mine),
        "first_issued_utc": mine[0]["issued_utc"] if mine else None,
        "first_issued_h": mine[0]["issued_h"] if mine else None,
        "highest_level": top.get("level") if top else None,
        "highest_level_audience": top.get("audience") if top else None,
        "us_alerts": [{"level": m["level"], "audience": m["audience"], "issued_utc": m["issued_utc"],
                       "issued_h": m["issued_h"], "centre": m["centre"]} for m in us_alert],
        "observed": sorted(obs.values(), key=lambda o: -o["amplitude_m"]),
        "messages": [{k: m.get(k) for k in ("centre", "number", "wmo", "audience", "label", "level", "headline",
                                            "issued_utc", "issued_h", "final", "url", "page", "magnitude")}
                     for m in mine],
    }


def update_queue(queue: dict, now: datetime | None = None, max_age_h: float = 72) -> int:
    """Refresh ev['official'] for events younger than max_age_h (or never checked)."""
    now = now or datetime.now(timezone.utc)
    n = 0
    cache: dict[str, list] = {}
    for ev in queue.get("events", []):
        if not ev.get("quake_utc") or ev.get("lat") is None:
            continue
        q = datetime.fromisoformat(ev["quake_utc"].replace("Z", "+00:00"))
        age = (now - q).total_seconds() / 3600
        off = ev.get("official") or {}
        stale = any("lat" not in o for o in off.get("observed") or [])   # parsed before positions were kept
        if off and age > max_age_h and off.get("final_check") and not stale:
            continue
        day = q.strftime("%Y-%m-%d")
        if day not in cache:
            cache[day] = fetch_archive(q - timedelta(days=1), q + timedelta(days=2))
        if not cache[day] and off:
            continue                      # archive unreachable: keep what we had
        res = for_event(ev, cache[day])
        res["final_check"] = age > max_age_h
        ev["official"] = res
        n += 1
    return n


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    qp = Path("event_queue.json")
    q = json.loads(qp.read_text(encoding="utf-8"))
    ids = set(sys.argv[1:])
    for ev in q["events"]:
        if ids and ev["usgs_id"] not in ids:
            continue
        r = for_event(ev)
        print(ev["usgs_id"], ev["place"], json.dumps({k: v for k, v in r.items() if k != "messages"}, indent=1))
        for m in r["messages"]:
            print("  ", m["issued_utc"][:16], m["centre"], m["wmo"], m["level"], m["label"], "|", m["headline"])
