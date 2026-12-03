"""Run one full pipeline cycle on a throwaway checkout (no alert channels, nothing pushed) and time each step."""
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import os
os.chdir(ROOT)
t0 = time.time()


class Stamp(logging.Filter):
    def filter(self, rec):
        rec.msg = f"[+{time.time() - t0:6.0f}s] {rec.msg}"
        return True


logging.getLogger().addFilter(Stamp())
for h in logging.getLogger().handlers:
    h.addFilter(Stamp())
import pipeline  # noqa: E402
for h in logging.getLogger().handlers:
    h.addFilter(Stamp())
pipeline.run_pipeline()
print(f"CYCLE TOTAL {time.time() - t0:.0f}s")
