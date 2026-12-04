"""Fetch NCEI coastal heights for every replay and print them (merged into replays/*.json by hand,
so the replays don't have to be rebuilt behind the live loop's concurrency group)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import coast_obs as C  # noqa: E402

EVENTS = json.loads((ROOT / "replays" / "index.json").read_text())["events"]
FULL = {e["key"]: json.loads((ROOT / "replays" / f"{e['key']}.json").read_text())["event"] for e in EVENTS}
out = {}
for k, ev in FULL.items():
    out[k] = C.coast_obs({**ev, "key": k})
Path("lab_out").mkdir(exist_ok=True)
Path("lab_out/coast_obs.json").write_text(json.dumps(out, separators=(",", ":")))
