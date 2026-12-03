"""Check bulletins.py on real messages: Rat Islands M7.4 (2026-11-30), Kamchatka M8.8
(2025-07-29) and every queued live event. Prints message texts so the parser can be checked."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bulletins as B  # noqa: E402

CASES = [
    {"usgs_id": "us6000uee5", "quake_utc": "2026-11-30T03:07:40Z", "lat": 51.7, "lon": 177.1, "place": "Rat Islands"},
    {"usgs_id": "us6000qw60", "quake_utc": "2025-07-29T23:24:50Z", "lat": 52.51, "lon": 160.32, "place": "Kamchatka"},
]
q = json.loads((ROOT / "event_queue.json").read_text())
CASES += [{k: e[k] for k in ("usgs_id", "quake_utc", "lat", "lon", "place")} for e in q["events"]]
out = {}
for ev in CASES:
    r = B.for_event(ev)
    out[ev["usgs_id"]] = r
    print(f"\n##### {ev['usgs_id']} {ev['place']}: {r['n_messages']} messages, highest {r['highest_level']}, "
          f"first +{r['first_issued_h']} h, observed {r['observed'][:6]}")
    for m in r["messages"]:
        print(f"  {m['issued_utc'][:16]} {m['centre']} #{m['number']} {m['wmo']:7s} {m['level']:12s} "
              f"final={m['final']} {m['label']} | {m['headline']}")
shown = 0
for p in sorted(Path("data/bulletins").glob("*.txt")):
    if shown < 14 and any(k in p.name for k in ("WEAK51", "WEPA40", "WEHW40", "WEHW42")):
        print(f"\n======== {p.name}\n{p.read_text()[:6000]}")
        shown += 1
Path("lab_out").mkdir(exist_ok=True)
Path("lab_out/bulletins_check.json").write_text(json.dumps(out, indent=1))
