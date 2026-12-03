"""
Scoreboard: grade every tracked event automatically
===================================================
Reads reports/<id>.json (built each cycle by report_builder.py) and writes
reports/scoreboard.json, shown by scoreboard.html. For each event:

  quake alert     minutes from the quake to our phone alert (M7+ only)
  official        minutes to the first tsunami.gov message, and the highest
                  level any US warning centre issued (bulletins.py)
  head to head    our quake alert minus the first official message (negative =
                  we were earlier). Official centres alert on their own seismic
                  solution, so a few minutes either way is normal.
  verdict         what the alert ladder concluded: confirmed / no_tsunami /
                  undecided (window still open, or buoys silent but too few)
  truth           what was actually measured: the largest wave the warning
                  centres reported in their messages, else our own tide gauges
                  (only counted after a buoy confirmation)
  grade           hit, miss, false alarm, correct all-clear, or not graded
  forecast error  observed minus forecast arrival at confirmed buoys and
                  gauges with a measured arrival, minutes
  buoy lead time  first buoy confirmation to the first forecast US arrival

Thresholds (SIGNIFICANT_M, MINOR_M) were fixed on GRADED_FROM, before any live event was graded.
"""
from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timezone
from pathlib import Path

REPORTS = Path("reports")
OUT = REPORTS / "scoreboard.json"
SIGNIFICANT_M = 0.30      # NOAA advisory level: a wave that matters at the coast
MINOR_M = 0.05            # anything a tide gauge clearly records
FINAL_AFTER_H = 30        # the tracker stops after 30 h: the grade is final then
GRADED_FROM = "2026-12-03"  # scoreboard rules frozen on this date

# Frozen backtests and validations, from studies/ (see studies/LAB_NOTES.md)
VALIDATION = [
    {"stage": "Arrival-time forecast", "test": "806 observed far-field arrivals, 12 tsunamis (NCEI)",
     "result": "median error 16-18 min; 80% within ±42 min", "script": "studies/travel_validation.py"},
    {"stage": "Ocean buoys (DART)", "test": "13 large tsunamis 2006-2025, 26 quiet days, as of quake + 16 h",
     "result": "11/13 confirmed, 0/26 false; misses: Simeonof 2020, Kermadec 2021",
     "script": "studies/lab/dart_backtest.py"},
    {"stage": "Wave size from buoy amplitude (shadow)", "test": "28 tsunamis 2006-2025, 272 place-event pairs, leave one event out",
     "result": "no better than magnitude alone overall (median factor 1.62 vs 1.62): failed the go-live rule; better for waves >= 0.5 m (1.61 vs 2.91) but noticed after the fact",
     "script": "studies/wave_size_study.py"},
    {"stage": "GPS ionosphere, Hawaii CORS (research)", "test": "13 tsunamis x regions; 217 fresh quiet days",
     "result": "Kamchatka 2025, Tohoku 2011, Kuril 2006 detected; ~3% false alarms; detection at arrival, not before",
     "script": "studies/regional_study.py"},
]


def _km(a, b, c, d):
    a, b, c, d = map(math.radians, (a, b, c, d))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


def _utc(s):
    if not s:
        return None
    d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _min(a, b):
    return None if a is None or b is None else round((a - b).total_seconds() / 60)


def truth_of(r: dict) -> dict:
    """Largest measured wave: warning-centre observations first, else our gauges."""
    off = r.get("official") or {}
    obs = off.get("observed") or []
    if obs:
        top = max(obs, key=lambda o: o["amplitude_m"])
        e = r["event"]
        d = None if top.get("lat") is None else round(_km(e["lat"], e["lon"], top["lat"], top["lon"]))
        return {"max_m": top["amplitude_m"], "where": top["place"], "km_from_quake": d,
                "source": "warning-centre messages"}
    tr = r.get("tracker") or {}
    arrived = [p for p in (tr.get("gauges") or {}).get("places", []) if p.get("status") == "arrived"]
    if arrived:
        top = max(arrived, key=lambda p: p.get("max_m") or 0)
        return {"max_m": top.get("max_m"), "where": top["name"], "source": "NOAA tide gauges"}
    if off.get("n_messages"):
        return {"max_m": 0.0, "where": None, "source": "warning-centre messages (no wave reported)"}
    if (tr.get("dart") or {}).get("buoys"):
        return {"max_m": None, "where": None, "source": "no official messages found"}
    return {"max_m": None, "where": None, "source": None}


def wave_size_pairs(r: dict) -> list[dict]:
    """Shadow wave-size estimate vs the measured wave at the same place."""
    ws = r.get("wave_size") or {}
    if not ws.get("places"):
        return []
    gauges = {p["name"]: p for p in ((r.get("tracker") or {}).get("gauges") or {}).get("places", [])}
    obs = {o["place"].lower(): o["amplitude_m"] for o in (r.get("official") or {}).get("observed") or []}
    out = []
    for p in ws["places"]:
        g = gauges.get(p["name"]) or {}
        m = g.get("max_m") if g.get("status") == "arrived" else None
        if m is None:
            key = p["name"].lower().replace(",", " ").split()[0]
            hit = [v for k, v in obs.items() if k.split()[0] == key]
            m = max(hit) if hit else None
        if m:
            out.append({"place": p["name"], "estimate_m": p["estimate_m"], "measured_m": m,
                        "factor": round(10 ** abs(math.log10(p["estimate_m"] / m)), 2)})
    return out


def grade(verdict: str, final: bool, truth: dict) -> str:
    m = truth.get("max_m")
    if m is None:
        return "not graded" if final else "in progress"
    big = m >= SIGNIFICANT_M
    if verdict == "confirmed":
        return "hit" if m >= MINOR_M else "false alarm"
    if verdict == "no_tsunami":
        return "miss" if big else "correct all-clear"
    return ("missed (undecided)" if big else "undecided") if final else "in progress"


def score_event(r: dict, now: datetime) -> dict:
    e = r["event"]
    q = _utc(e["quake_utc"])
    age_h = (now - q).total_seconds() / 3600
    final = age_h >= FINAL_AFTER_H
    tr = r.get("tracker") or {}
    d, g = tr.get("dart") or {}, tr.get("gauges") or {}
    off = r.get("official") or {}
    al = r.get("alerts") or {}
    stage = tr.get("stage")
    verdict = {"confirmed": "confirmed", "arriving": "confirmed", "no_tsunami": "no_tsunami"}.get(stage, "undecided")

    qa = _min(_utc(al.get("quake_alert")), q)
    of = _min(_utc(off.get("first_issued_utc")), q)
    errs = []
    for b in d.get("buoys", []):
        if b.get("status") == "confirmed" and b.get("onset_utc") and b.get("predicted_arrival_utc"):
            errs.append({"where": f"buoy {b['id']}", "min": _min(_utc(b["onset_utc"]), _utc(b["predicted_arrival_utc"]))})
    for p in g.get("places", []):
        if p.get("status") == "arrived" and p.get("error_min") is not None:
            errs.append({"where": p["name"], "min": p["error_min"]})
    fc = d.get("first_confirmation") or {}
    first_us = min((x for x in tr.get("forecast", []) if x.get("arrival_h") is not None
                    and x.get("group") in ("hawaii", "west_coast", "alaska")), key=lambda x: x["arrival_h"], default=None)
    lead = None
    if fc.get("known_by_h") is not None and first_us:
        lead = {"place": first_us["name"], "min": round((first_us["arrival_h"] - fc["known_by_h"]) * 60)}
    t = truth_of(r)
    return {
        "usgs_id": r["usgs_id"], "place": e.get("place"), "magnitude": e.get("magnitude"),
        "quake_utc": e["quake_utc"], "age_h": round(age_h, 1), "final": final,
        "backfilled": bool(r.get("backfilled")),
        "texted": qa is not None,
        "quake_alert_min": qa,
        "official_first_min": of,
        "official_level": off.get("highest_level"),
        "official_audience": off.get("highest_level_audience"),
        "official_us_alerts": sorted({f"{a['level']} ({a['audience']})" for a in off.get("us_alerts") or []}),
        "head_to_head_min": None if qa is None or of is None else qa - of,
        "verdict": verdict,
        "buoys_confirmed": d.get("confirmed") or 0,
        "buoys_quiet": sum(1 for b in d.get("buoys", []) if b.get("status") == "no_signal"),
        "buoy_max_m": d.get("max_amplitude_m"),
        "confirmed_after_min": None if fc.get("known_by_h") is None else round(fc["known_by_h"] * 60),
        "buoy_lead": lead,
        "forecast_errors": errs,
        "truth": t,
        "grade": grade(verdict, final, t),
        "ionosphere": {k: (r.get("ionosphere_live") or {}).get(k) for k in ("status", "S", "threshold_S", "detected")},
        "wave_size_pairs": wave_size_pairs(r),
    }


def _ws_summary(rows):
    big = [p for r in rows if not r["backfilled"] for p in r.get("wave_size_pairs") or [] if p["measured_m"] >= 0.3]
    ev = {r["usgs_id"] for r in rows if not r["backfilled"]
          and any(p["measured_m"] >= 0.3 for p in r.get("wave_size_pairs") or [])}
    f = [p["factor"] for p in big]
    return {"events_with_wave_0p3m": len(ev), "pairs": len(big),
            "median_factor": None if not f else round(statistics.median(f), 2),
            "within_x2": None if not f else round(sum(x <= 2 for x in f) / len(f), 2),
            "rule": "live once 5 new events have a measured wave >= 0.3 m, if median factor <= 2 and >= 50% within x2"}


def summarise(rows: list[dict]) -> dict:
    def med(xs):
        xs = [x for x in xs if x is not None]
        return None if not xs else round(statistics.median(xs), 1)
    graded = [r for r in rows if r["final"]]
    counts = {}
    for r in graded:
        counts[r["grade"]] = counts.get(r["grade"], 0) + 1
    errs = [abs(e["min"]) for r in rows for e in r["forecast_errors"] if e["min"] is not None]
    return {
        "events": len(rows), "final": len(graded), "grades": counts,
        "texted": sum(r["texted"] for r in rows),
        "median_quake_alert_min": med([r["quake_alert_min"] for r in rows]),
        "median_official_first_min": med([r["official_first_min"] for r in rows]),
        "median_head_to_head_min": med([r["head_to_head_min"] for r in rows]),
        "forecast_abs_error_median_min": med(errs), "forecast_error_n": len(errs),
        "median_buoy_lead_min": med([(r["buoy_lead"] or {}).get("min") for r in rows]),
        "wave_size_shadow": _ws_summary(rows),
    }


def build(now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    rows = []
    for p in sorted(REPORTS.glob("*.json")):
        if p.name in ("index.json", "scoreboard.json") or p.name.endswith(".iso.json") or p.name.endswith(".tec.json"):
            continue
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
            if "event" in r:
                rows.append(score_event(r, now))
        except Exception as ex:  # one bad report must not hide the rest
            print(f"[scoreboard] {p.name}: {ex}")
    rows.sort(key=lambda x: x["quake_utc"], reverse=True)
    out = {"built_utc": now.isoformat(), "rules_frozen": GRADED_FROM,
           "thresholds": {"significant_m": SIGNIFICANT_M, "minor_m": MINOR_M, "final_after_h": FINAL_AFTER_H},
           "summary": summarise(rows), "events": rows, "validation": VALIDATION}
    REPORTS.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    s = build()
    print(json.dumps(s["summary"], indent=1))
    for r in s["events"]:
        print(f"{r['quake_utc'][:10]} M{r['magnitude']} {r['place'][:34]:34s} {r['verdict']:11s} {r['grade']:18s} "
              f"alert={r['quake_alert_min']} official={r['official_first_min']} truth={r['truth']['max_m']}")
