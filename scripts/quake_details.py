"""USGS details for an earthquake (depth, magnitude type, focal mechanism, PAGER,
shaking, felt reports, links). Used by the replays' epicentre card."""
from __future__ import annotations

import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import usgs_listener as U  # noqa: E402

DETAIL = "https://earthquake.usgs.gov/fdsnws/event/1/query"


def quake_details(usgs_id: str) -> dict:
    js = requests.get(DETAIL, params={"eventid": usgs_id, "format": "geojson"}, timeout=60).json()
    p, g = js.get("properties", {}), js.get("geometry", {}).get("coordinates", [None, None, None])
    out = {"usgs_id": js.get("id") or usgs_id, "depth_km": g[2], "mag_type": p.get("magType"),
           "usgs_url": p.get("url"), "pager_alert": p.get("alert"), "max_mmi": p.get("mmi"),
           "felt_reports": p.get("felt"), "tsunami_flag": p.get("tsunami"), "significance": p.get("sig")}
    prods = p.get("products", {})
    for ptype in ("moment-tensor", "focal-mechanism"):
        pl = prods.get(ptype) or []
        if not pl:
            continue
        pr = pl[0].get("properties", {})
        try:
            strike, dip, rake = (float(pr[f"nodal-plane-1-{k}"]) for k in ("strike", "dip", "rake"))
        except (KeyError, TypeError, ValueError):
            continue
        ft, _ = U.classify_rake(rake)
        out.update({"strike_deg": round(strike), "dip_deg": round(dip), "rake_deg": round(rake), "fault_type": ft,
                    "moment_nm": pr.get("scalar-moment")})
        break
    fs = prods.get("finite-fault") or []
    out["finite_fault"] = bool(fs)
    return out


if __name__ == "__main__":
    import json
    for i in sys.argv[1:]:
        print(json.dumps(quake_details(i), indent=1))
