"""
Validation studies
==================
Runs the live pipeline (downloader -> detector -> scorer, parameters frozen
2025-04-22) on two event sets, in an isolated working folder so the live
event_queue.json / running_log.json are never touched.

  backtest  Every USGS M>=7.0 earthquake from 2016-01-01 to 2026-04-30 that the
            live listener would have queued (Pacific zone, depth <= 100 km,
            not strike-slip by ShakeMap). Ground truth = the scorer's tide gauges.

  control   Quiet days: the same epicentres and magnitudes, shifted to a date
            with no M>=6.0 earthquake anywhere from 2 days before to 2 days
            after. There is no tsunami, so any detection is a false alarm.

Usage (GitHub Actions runs these; see .github/workflows/studies.yml):
  python studies/run_study.py build  --out studies/events.json
  python studies/run_study.py run    --events studies/events.json --shard 0 --shards 8 --out shard0.json
  python studies/run_study.py report --inputs shard*.json --out-dir studies
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parent.parent
FDSN = "https://earthquake.usgs.gov/fdsnws/event/1/query"
BACKTEST_START, BACKTEST_END = "2016-01-01", "2026-04-30"
BACKTEST_MIN_MAG = 7.0
CONTROL_QUIET_MAG = 6.0
CONTROL_OFFSETS_DAYS = (-7, -14, -21, 7, 14)
# A second, independent set of quiet days (never used in any earlier run),
# for evaluating detector changes made after the first study.
FRESH_CONTROL_OFFSETS_DAYS = (-10, -17, 10, 17, -24, 24, -31)
# "big" set (STUDY_SET=big): the tsunamis that matter for warning. Every M>=7.8
# Pacific earthquake 2000-2015 that the live filters would queue, with up to
# three quiet control days each. Added 2026-12-01 after finding that 2016-2026
# held only one tsunami above 0.3 m at the scoring gauges.
BIG_START, BIG_END, BIG_MIN_MAG = "2000-01-01", "2015-12-31", 7.8
BIG_CONTROL_OFFSETS_DAYS = (-7, 7, -14, 14, -21, 21, -28)
PIPELINE_FILES = [
    "rinex_downloader.py", "detector_runner.py", "scorer.py", "space_weather.py",
    "ionosonde_checker.py", "dart_checker.py", "dyfi_checker.py", "retroactive_rinex.py", "v7_links.py", "fast_rinex.py",
    "dart_stations_pacific.json", "igs_station_catalog.json", "rinex_station_aliases.json",
]


def utc(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def fdsn(params: dict) -> list[dict]:
    for attempt in range(4):
        try:
            r = requests.get(FDSN, params={"format": "geojson", **params}, timeout=60)
            r.raise_for_status()
            return r.json().get("features", [])
        except Exception as e:
            print(f"  FDSN retry {attempt + 1}: {e}")
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("USGS FDSN query failed")


# ── build ──────────────────────────────────────────────────────────────────

def build(out: Path) -> None:
    sys.path.insert(0, str(REPO))
    import usgs_listener  # noqa: E402  (same filters as the live pipeline)

    if os.environ.get("STUDY_SET") == "big":
        return build_big(out, usgs_listener)
    feats = fdsn({"starttime": BACKTEST_START, "endtime": BACKTEST_END,
                  "minmagnitude": BACKTEST_MIN_MAG, "orderby": "time-asc", "eventtype": "earthquake"})
    print(f"USGS M>={BACKTEST_MIN_MAG}: {len(feats)} earthquakes {BACKTEST_START}..{BACKTEST_END}")
    backtest = []
    for f in feats:
        ev = usgs_listener.assess_event(f)
        if ev:
            ev["study"] = "backtest"
            backtest.append(ev)
            print(f"  + {ev['usgs_id']} {ev['quake_utc'][:10]} Mw{ev['magnitude']} {ev['place'][:50]}")
    print(f"Backtest events (live-pipeline filters): {len(backtest)}")

    live = json.loads((REPO / "event_queue.json").read_text(encoding="utf-8"))["events"]
    controls = make_controls(backtest + live, CONTROL_OFFSETS_DAYS, "control", "ctrl")
    fresh = make_controls(backtest + live, FRESH_CONTROL_OFFSETS_DAYS, "control_fresh", "fresh")
    print(f"Control days: {len(controls)}  fresh control days: {len(fresh)}")
    controls += fresh
    only = [x.strip() for x in os.environ.get("STUDY_ONLY", "").split(",") if x.strip()]
    if only:
        allev = backtest + controls
        backtest = [e for e in allev if e["usgs_id"] in only or e.get("control_of") in only and e is not None]
        backtest = [e for e in backtest if e["usgs_id"] in only] + \
                   [e for e in allev if e.get("control_of") in only][:1]
        controls = []
        print(f"STUDY_ONLY: {len(backtest)} events")
    out.write_text(json.dumps({"built_utc": datetime.now(timezone.utc).isoformat(),
                               "events": backtest + controls}, indent=2), encoding="utf-8")


def build_big(out: Path, usgs_listener) -> None:
    feats = fdsn({"starttime": BIG_START, "endtime": BIG_END, "minmagnitude": BIG_MIN_MAG,
                  "orderby": "time-asc", "eventtype": "earthquake"})
    print(f"USGS M>={BIG_MIN_MAG}: {len(feats)} earthquakes {BIG_START}..{BIG_END}")
    big = []
    for f in feats:
        ev = usgs_listener.assess_event(f)
        if ev:
            ev["study"] = "big"
            big.append(ev)
            print(f"  + {ev['usgs_id']} {ev['quake_utc'][:10]} Mw{ev['magnitude']} {ev['place'][:50]}")
    print(f"Big events (live-pipeline filters): {len(big)}")
    ctrl = make_controls(big, BIG_CONTROL_OFFSETS_DAYS, "big_control", "bigc", per_source=3)
    print(f"Big control days: {len(ctrl)}")
    out.write_text(json.dumps({"built_utc": datetime.now(timezone.utc).isoformat(),
                               "events": big + ctrl}, indent=2), encoding="utf-8")


def make_controls(sources: list[dict], offsets, study: str, prefix: str, per_source: int = 1) -> list[dict]:
    out = []
    for src in sources:
        q = utc(src["quake_utc"])
        taken = 0
        for off in offsets:
            t = q + timedelta(days=off)
            if t > datetime.now(timezone.utc) - timedelta(days=3):
                continue
            if fdsn({"starttime": (t - timedelta(days=2)).isoformat(),
                     "endtime": (t + timedelta(days=2)).isoformat(),
                     "minmagnitude": CONTROL_QUIET_MAG}):
                continue
            ctrl = {k: src.get(k) for k in (
                "magnitude", "depth_km", "lat", "lon", "zones", "primary_anchor", "anchor_note",
                "detection_window", "focal_mechanism", "tsunamigenic_index")}
            ctrl.update({
                "usgs_id": f"{prefix}_{src['usgs_id']}_{off:+d}d", "control_of": src["usgs_id"],
                "quake_utc": t.isoformat(), "place": f"CONTROL ({off:+d} d) for {src.get('place', '')}",
                "status": "queued", "rinex_downloaded": False, "detector_run": False,
                "scored": False, "result": None, "study": study,
            })
            out.append(ctrl)
            print(f"  ~ {study} {ctrl['usgs_id']} {t.isoformat()[:16]}")
            taken += 1
            if taken >= per_source:
                break
        time.sleep(0.5)
    return out


# ── run ────────────────────────────────────────────────────────────────────

def summarise(e: dict) -> dict:
    p, s = e.get("prediction") or {}, e.get("score") or {}
    det = p.get("detection") or {}
    return {
        "usgs_id": e["usgs_id"], "study": e.get("study"), "control_of": e.get("control_of"),
        "quake_utc": e["quake_utc"], "magnitude": e.get("magnitude"), "place": e.get("place"),
        "lat": e.get("lat"), "lon": e.get("lon"), "status": e.get("status"),
        "n_stations": len(p.get("stations_processed") or []),
        "stations": p.get("stations_processed"),
        "tec_detected": p.get("detected"), "reason": p.get("reason") or s.get("detection_reason"),
        "pair": det.get("pair"), "post_h": det.get("post_h"), "speed_ms": det.get("speed_ms"),
        "constellations": (p.get("constellation_agreement") or {}).get("agreement_label"),
        "dart_status": p.get("dart_status"), "combined_confidence": p.get("combined_confidence"),
        "v7_detected": (p.get("v7") or {}).get("detected"),
        "v7_p": (p.get("v7") or {}).get("p_value"),
        "v7_S": (p.get("v7") or {}).get("S"),
        "v7_speed_ms": (p.get("v7") or {}).get("speed_ms"),
        "v7_tau_min": (p.get("v7") or {}).get("tau_min"),
        "v7_links": (p.get("v7") or {}).get("n_links"),
        "v7_links_on_front": (p.get("v7") or {}).get("links_on_front"),
        "v7_reason": (p.get("v7") or {}).get("reason"),
        "v6_detected": (p.get("v6") or {}).get("detected"),
        "v6_count": (p.get("v6") or {}).get("best_count"),
        "v6_p": (p.get("v6") or {}).get("p_value"),
        "v6_speed_ms": (p.get("v6") or {}).get("speed_ms"),
        "v6_reason": (p.get("v6") or {}).get("reason"),
        "v6_onset_post_h": (p.get("v6") or {}).get("onset_post_h"),
        "onsets_post_h": p.get("onsets_post_h"),
        "gauge_tsunami": s.get("gauge_tsunami"), "any_gauge_tsunami": s.get("any_gauge_tsunami"),
        "outcome": s.get("outcome"), "outcome_confidence": s.get("outcome_confidence"),
        "lead_time_min": s.get("lead_time_min"),
        "amplitude_predicted_m": s.get("amplitude_predicted_m"),
        "amplitude_actual_m": s.get("amplitude_actual_m"),
    }


def run(events_file: Path, shard: int, shards: int, out: Path) -> None:
    allev = json.loads(events_file.read_text(encoding="utf-8"))["events"]
    mine = [e for i, e in enumerate(allev) if i % shards == shard]
    work = Path(os.environ.get("STUDY_WORKDIR", f"/tmp/study_{shard}"))
    work.mkdir(parents=True, exist_ok=True)
    for f in PIPELINE_FILES:
        if (REPO / f).exists():
            shutil.copy2(REPO / f, work / f)
    import ast
    for f in ("detector_runner.py", "rinex_downloader.py", "scorer.py"):
        for node in ast.walk(ast.parse((REPO / f).read_text(encoding="utf-8"))):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                   [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
            for m in mods:
                if (REPO / f"{m}.py").exists() and not (work / f"{m}.py").exists():
                    shutil.copy2(REPO / f"{m}.py", work / f"{m}.py")
                    print(f"  (copied missing pipeline module {m}.py)")
    env = {**os.environ, "RINEX_CACHE_DAYS": "0", "PYTHONWARNINGS": "ignore"}
    results = []
    for n, ev in enumerate(mine, 1):
        t0 = time.time()
        (work / "event_queue.json").write_text(json.dumps({"events": [ev], "seen_ids": []}), encoding="utf-8")
        (work / "running_log.json").unlink(missing_ok=True)
        for cmd in (["rinex_downloader.py", "--event", ev["usgs_id"]],
                    ["detector_runner.py", "--event", ev["usgs_id"]],
                    ["scorer.py", "--event", ev["usgs_id"], "--force"]):
            subprocess.run([sys.executable, *cmd], cwd=work, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1800)
        done = json.loads((work / "event_queue.json").read_text(encoding="utf-8"))["events"][0]
        row = summarise(done)
        row["runtime_s"] = round(time.time() - t0)
        results.append(row)
        print(f"[{shard}] {n}/{len(mine)} {row['usgs_id']:28} st={row['n_stations']:2} "
              f"v5={row['tec_detected']} v6={row.get('v6_detected')} v7={row.get('v7_detected')} "
              f"conf={row['combined_confidence']} outcome={row['outcome']} ({row['runtime_s']} s)", flush=True)
        v7d = (done.get("prediction") or {}).get("v7") or {}
        print(f"[{shard}]   v7: " + json.dumps({k: v7d.get(k) for k in (
            "n_links", "n_stations", "links_in_window", "S", "speed_ms", "tau_min", "links_on_front",
            "stations_on_front", "p_value", "reason", "z_rms_all", "coverage")}), flush=True)
        shutil.rmtree(work / "rinex_live", ignore_errors=True)
        out.write_text(json.dumps(results, indent=2), encoding="utf-8")


# ── report ─────────────────────────────────────────────────────────────────

def _rate(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k / n:.0f}%)" if n else "0/0"


def report(inputs: list[Path], out_dir: Path) -> None:
    rows = []
    for p in inputs:
        rows += json.loads(p.read_text(encoding="utf-8"))
    rows.sort(key=lambda r: r["quake_utc"])
    bt = [r for r in rows if r["study"] == "backtest"]
    ct = [r for r in rows if r["study"] == "control"]
    usable = lambda r: (r["n_stations"] or 0) >= 2 and r["status"] not in ("rinex_failed", "queued")

    def tally(rs):
        c = {}
        for r in rs:
            c[r["outcome"] or "NOT_SCORED"] = c.get(r["outcome"] or "NOT_SCORED", 0) + 1
        return c

    ct_fresh = [r for r in rows if r["study"] == "control_fresh"]
    bt_u = [r for r in bt if usable(r)]
    tsu = [r for r in bt_u if r["gauge_tsunami"] or r["any_gauge_tsunami"]]
    non = [r for r in bt_u if not (r["gauge_tsunami"] or r["any_gauge_tsunami"])]
    hits = [r for r in tsu if r["tec_detected"]]
    fa_bt = [r for r in non if r["tec_detected"]]
    ct_u = [r for r in ct if usable(r)]
    fa_ct = [r for r in ct_u if r["tec_detected"]]
    conf_hits = [r for r in tsu if (r["combined_confidence"] or 0) >= 0.35]
    conf_fa = [r for r in non + ct_u if (r["combined_confidence"] or 0) >= 0.35]
    leads = sorted(r["lead_time_min"] for r in hits if r["lead_time_min"] is not None)

    ctf_u = [r for r in ct_fresh if usable(r)]

    def det_counts(key):
        return {
            "tsunamis_detected": sum(bool(r.get(key)) for r in tsu),
            "false_alarms_nontsunami": sum(bool(r.get(key)) for r in non),
            "false_alarms_control": sum(bool(r.get(key)) for r in ct_u),
            "false_alarms_fresh_control": sum(bool(r.get(key)) for r in ctf_u),
        }
    comparison = {"v5": det_counts("tec_detected"), "v6": det_counts("v6_detected"),
                  "v7": det_counts("v7_detected"),
                  "n": {"tsunamis": len(tsu), "nontsunami": len(non),
                        "control": len(ct_u), "fresh_control": len(ctf_u)}}

    summary = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "parameters_frozen": "2025-04-22",
        "backtest": {"events": len(bt), "usable": len(bt_u), "with_tsunami": len(tsu),
                     "detected": len(hits), "false_alarms": len(fa_bt), "outcomes": tally(bt_u)},
        "control_days": {"days": len(ct), "usable": len(ct_u), "false_alarms": len(fa_ct)},
        "confidence_layer": {"tsunamis_above_0.35": len(conf_hits), "false_alarms_above_0.35": len(conf_fa)},
        "lead_time_min": leads,
        "fresh_control_days": {"days": len(ct_fresh), "usable": len(ctf_u)},
        "v5_vs_v6": comparison,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps({"summary": summary, "events": rows}, indent=2), encoding="utf-8")

    L = ["# Validation study results", "",
         f"Generated {summary['generated_utc'][:16]} UTC by `studies/run_study.py`. "
         "Live pipeline code, detection parameters frozen 2025-04-22. "
         "Truth = the scorer's tide gauges (Hilo, Midway, Wake, Pago Pago).", "",
         "## Headline", "",
         "| | Result |", "|---|---|",
         f"| Backtest events (M≥7.0, 2016–Apr 2026, live filters) | {len(bt)} ({len(bt_u)} with ≥2 GPS stations) |",
         f"| Tsunamis detected (TEC) | {_rate(len(hits), len(tsu))} |",
         f"| False alarms on quakes without a tsunami | {_rate(len(fa_bt), len(non))} |",
         f"| False alarms on quiet control days | {_rate(len(fa_ct), len(ct_u))} |",
         f"| Confidence ≥ 0.35: tsunamis | {_rate(len(conf_hits), len(tsu))} |",
         f"| Confidence ≥ 0.35: false alarms (non-tsunami + control) | {_rate(len(conf_fa), len(non) + len(ct_u))} |",
         f"| Median lead time vs first gauge (detections) | "
         f"{(str(leads[len(leads) // 2]) + ' min') if leads else 'n/a'} |", "",
         "Lead time assumes the GPS data had been available as it was recorded; with daily files the "
         "pipeline only confirms the next day (see the hourly near-real-time mode).", "",
         "## Detectors: v5 (pair coincidence), v6 (station moveout), v7 (per-link pierce-point front stack)", "",
         "| | v5 | v6 | v7 |", "|---|---|---|---|",
         *[f"| {lab} | " + " | ".join(_rate(comparison[v][key], nn) for v in ("v5", "v6", "v7")) + " |"
           for lab, key, nn in (("Tsunamis detected", "tsunamis_detected", len(tsu)),
                                ("False alarms, quakes without tsunami", "false_alarms_nontsunami", len(non)),
                                ("False alarms, control days", "false_alarms_control", len(ct_u)),
                                ("False alarms, fresh control days (unseen)", "false_alarms_fresh_control", len(ctf_u)))],
         "",
         "## Backtest events", "",
         "| Date | Event | Mw | Stations | Gauge tsunami | v5 | v6 (stations, p) | v7 (links, p, v) | Confidence | Outcome |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in bt:
        L.append(f"| {r['quake_utc'][:10]} | {(r['place'] or '')[:40]} | {r['magnitude']} | {r['n_stations']} | "
                 f"{'yes' if (r['gauge_tsunami'] or r['any_gauge_tsunami']) else 'no'} | "
                 f"{'yes' if r['tec_detected'] else 'no'} | "
                 f"{('**yes**' if r.get('v6_detected') else 'no')} ({r.get('v6_count') or 0}, {r.get('v6_p') if r.get('v6_p') is not None else '–'}) | "
                 f"{('**yes**' if r.get('v7_detected') else 'no')} ({r.get('v7_links_on_front') or 0}, "
                 f"{r.get('v7_p') if r.get('v7_p') is not None else '–'}, {r.get('v7_speed_ms') or '–'}) | "
                 f"{r['combined_confidence'] if r['combined_confidence'] is not None else ''} | {r['outcome'] or r['status']} |")
    L += ["", "## Control days (no earthquake ≥ M6.0 within ±2 days; any detection is a false alarm)", "",
          "| Date | Set | Geometry of | Stations | v5 | v6 | v7 | Confidence |", "|---|---|---|---|---|---|---|---|"]
    for r in ct + ct_fresh:
        L.append(f"| {r['quake_utc'][:10]} | {'fresh' if r['study'] == 'control_fresh' else 'first'} | "
                 f"{r['control_of']} | {r['n_stations']} | "
                 f"{'**yes**' if r['tec_detected'] else 'no'} | {'**yes**' if r.get('v6_detected') else 'no'} | "
                 f"{'**yes**' if r.get('v7_detected') else 'no'} | "
                 f"{r['combined_confidence'] if r['combined_confidence'] is not None else ''} |")
    (out_dir / "RESULTS.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--out", type=Path, required=True)
    r = sub.add_parser("run"); r.add_argument("--events", type=Path, required=True)
    r.add_argument("--shard", type=int, default=0); r.add_argument("--shards", type=int, default=1)
    r.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("report"); p.add_argument("--inputs", type=Path, nargs="+", required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.out)
    elif a.cmd == "run":
        run(a.events, a.shard, a.shards, a.out)
    else:
        report(a.inputs, a.out_dir)
