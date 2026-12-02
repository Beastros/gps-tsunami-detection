"""Raw NOAA CO-OPS API responses, to diagnose gauge fetch failures."""
import requests
from datetime import datetime, timedelta, timezone
end = datetime.now(timezone.utc)
for prod, extra in [("water_level", {}), ("predictions", {"interval": "6"})]:
    p = {"product": prod, "station": "1617760", "datum": "MSL", "units": "metric", "time_zone": "gmt",
         "format": "json", "application": "gps-tsunami-detection",
         "begin_date": (end - timedelta(hours=3)).strftime("%Y%m%d %H:%M"), "end_date": end.strftime("%Y%m%d %H:%M"), **extra}
    r = requests.get("https://api.tidesandcurrents.noaa.gov/api/prod/datagetter", params=p, timeout=45)
    print(prod, r.status_code, r.url[:200]); print("  ", r.text[:400].replace("\n", " "))
p["begin_date"], p["end_date"] = "20250729 00:00", "20250730 12:00"
p["product"] = "water_level"; p.pop("interval", None)
r = requests.get("https://api.tidesandcurrents.noaa.gov/api/prod/datagetter", params=p, timeout=45)
print("historical", r.status_code, r.text[:300].replace("\n", " "))
