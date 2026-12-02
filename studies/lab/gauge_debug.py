"""Run the gauge health check and gauge_live.fetch exactly as the pipeline does."""
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gauge_live, pipeline_health
print("health:", pipeline_health.check_tide_gauges())
end = datetime.now(timezone.utc)
rows = gauge_live._get("water_level", "1617760", end - timedelta(hours=3), end)
print("water_level rows", len(rows), rows[:1], rows[-1:])
print("pipeline_health._now()", pipeline_health._now(), type(pipeline_health._now()))
q = datetime(2026, 7, 17, 14, 48, tzinfo=timezone.utc)
res = gauge_live.fetch("9410170", q - timedelta(hours=26), q + timedelta(hours=10))
print("fetch San Diego Jul 2026:", len(res), res[:2])
obs = gauge_live._get("water_level", "9410170", q - timedelta(hours=26), q + timedelta(hours=10))
pred = gauge_live._get("predictions", "9410170", q - timedelta(hours=26), q + timedelta(hours=10), {"interval": "6"})
print("obs", len(obs), obs[:1], "pred", len(pred), pred[:1])
