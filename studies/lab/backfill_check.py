"""List M7+ Pacific quakes since May 2026 that the live queue missed; save them to lab_out/."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import backfill_events as B  # noqa: E402

new = B.main(apply=False)
Path("lab_out").mkdir(exist_ok=True)
Path("lab_out/backfill_events.json").write_text(json.dumps(new, indent=2))
print(len(new), "missed")
