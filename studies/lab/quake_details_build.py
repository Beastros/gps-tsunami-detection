"""USGS details for each replay's earthquake; printed for merging into replays/*.json."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import quake_details as Q  # noqa: E402

out = {}
for e in json.loads((ROOT / "replays" / "index.json").read_text())["events"]:
    ev = json.loads((ROOT / "replays" / f"{e['key']}.json").read_text())["event"]
    try:
        out[e["key"]] = Q.quake_details(ev["usgs_id"])
    except Exception as ex:
        print("failed", e["key"], ex)
    print(e["key"], out.get(e["key"]))
Path("lab_out").mkdir(exist_ok=True)
Path("lab_out/quake_details.json").write_text(json.dumps(out))
