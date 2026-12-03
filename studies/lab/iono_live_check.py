"""Check iono_live.py reproduces the frozen regional result: Kamchatka 2025 (study: detected
over Hawaii), one quiet day, and the live 2026 events whose wave reached Hawaii."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import iono_live as I  # noqa: E402

CASES = [
    {"usgs_id": "us6000qw60", "quake_utc": "2025-07-29T23:24:50+00:00", "lat": 52.512, "lon": 160.324, "place": "Kamchatka M8.8 (study: detected)"},
    {"usgs_id": "quiet_kamchatka_-35d", "quake_utc": "2025-06-24T23:24:50+00:00", "lat": 52.512, "lon": 160.324, "place": "quiet day -35 d"},
    {"usgs_id": "us6000uee5", "quake_utc": "2026-11-30T03:07:41+00:00", "lat": 51.6, "lon": 177.05, "place": "Rat Islands M7.4 (live 2026)"},
    {"usgs_id": "us7000srb1", "quake_utc": "2026-06-07T23:37:42+00:00", "lat": 6.9, "lon": 125.9, "place": "Mindanao M7.8 (live 2026)"},
]
q = json.loads((ROOT / "event_queue.json").read_text())
for e in q["events"]:
    if e["usgs_id"] in {c["usgs_id"] for c in CASES}:
        for c in CASES:
            if c["usgs_id"] == e["usgs_id"]:
                c.update({k: e[k] for k in ("quake_utc", "lat", "lon")})
out = {}
for c in CASES:
    t0 = time.time()
    try:
        r = I.run_event(c)
    except Exception as ex:
        import traceback; traceback.print_exc()
        r = {"status": "error", "reason": str(ex)}
    out[c["usgs_id"]] = r
    print(f"IONO {c['place']}: {json.dumps(r)} ({time.time()-t0:.0f}s)", flush=True)
Path("lab_out").mkdir(exist_ok=True)
Path("lab_out/iono_live_check.json").write_text(json.dumps(out))
