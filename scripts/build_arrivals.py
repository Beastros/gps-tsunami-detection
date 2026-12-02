"""Observed tsunami arrival times for validating tsunami_travel.py.

Source: NOAA NCEI / WDS Global Historical Tsunami Database (HazEL REST API),
runup records that carry an observed travel time (hours + minutes after the
earthquake). Writes data/observed_arrivals.json.
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "observed_arrivals.json"
API = "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis"
EVENTS = [  # (year, month, day, label)
    (2006, 11, 15, "Kuril Islands M8.3"), (2007, 1, 13, "Kuril Islands M8.1"),
    (2009, 9, 29, "Samoa M8.1"), (2010, 2, 27, "Maule, Chile M8.8"),
    (2011, 3, 11, "Tohoku, Japan M9.1"), (2012, 10, 28, "Haida Gwaii M7.8"),
    (2014, 4, 1, "Iquique, Chile M8.2"), (2015, 9, 16, "Illapel, Chile M8.3"),
    (2018, 1, 23, "Gulf of Alaska M7.9"), (2020, 7, 22, "Simeonof, Alaska M7.8"),
    (2021, 3, 4, "Kermadec M8.1"), (2021, 7, 29, "Chignik, Alaska M8.2"),
    (2025, 7, 29, "Kamchatka M8.8"), (2025, 7, 30, "Kamchatka M8.8 (local date)"),
]


def get(path, **params):
    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            return json.loads(urllib.request.urlopen(url, timeout=120).read())
        except Exception as e:
            print("  retry", url, e)
            time.sleep(5)
    return None


def items(resp):
    if resp is None:
        return []
    if isinstance(resp, list):
        return resp
    return resp.get("items") or resp.get("data") or []


def main():
    out = []
    for y, m, d, label in EVENTS:
        ev = items(get("events", minYear=y, maxYear=y))
        ev = [e for e in ev if e.get("month") == m and e.get("day") == d]
        if not ev:
            print(f"{label}: no NCEI event found")
            continue
        e0 = max(ev, key=lambda e: e.get("eqMagnitude") or 0)
        eid = e0.get("id")
        ru = items(get("runups", tsunamiEventId=eid, itemsPerPage=2000))
        if not ru:
            ru = items(get(f"events/{eid}/runups"))
        if out == [] and ru:
            print("runup fields:", sorted(ru[0].keys()))
        n = 0
        for r in ru:
            th, tm = r.get("travHours"), r.get("travMins")
            if th is None and tm is None:
                continue
            out.append({
                "event": label, "ncei_event_id": eid,
                "eq_lat": e0.get("latitude"), "eq_lon": e0.get("longitude"),
                "location": r.get("locationName"), "country": r.get("country"),
                "lat": r.get("latitude"), "lon": r.get("longitude"),
                "travel_min": (th or 0) * 60 + (tm or 0),
                "max_height_m": r.get("runupHt") or r.get("maxWaterHeight"),
                "type": r.get("typeMeasurementId"),
            })
            n += 1
        print(f"{label}: NCEI event {eid} M{e0.get('eqMagnitude')}, {len(ru)} runups, {n} with travel time")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"source": "NOAA NCEI/WDS Global Historical Tsunami Database (HazEL API)",
                               "arrivals": out}, indent=1))
    print("wrote", len(out), "arrivals")


if __name__ == "__main__":
    main()
