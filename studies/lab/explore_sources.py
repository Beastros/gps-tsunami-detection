"""Probe public data sources (tsunami.gov message archive, NCEI) from CI.

Prints the parts of each page that reveal how its data can be fetched
(form actions, script/feed URLs, table rows). Exploration only.
"""
import re
import requests

UA = {"User-Agent": "gps-tsunami-detection research (github.com/Beastros/gps-tsunami-detection)"}


def show(url, params=None, method="get", data=None, n=2500, grep=True):
    try:
        r = requests.request(method, url, params=params, data=data, headers=UA, timeout=60)
        t = r.text
        print(f"\n=== {method.upper()} {r.url} -> {r.status_code} {r.headers.get('content-type')} {len(t)} chars")
        if grep:
            for m in sorted(set(re.findall(r'(?:action|href|src)\s*=\s*["\']([^"\']+)["\']', t)))[:120]:
                print("  link:", m)
            for m in sorted(set(re.findall(r'["\']([^"\'\s]*\.(?:php|json|xml|txt)[^"\'\s]*)["\']', t)))[:80]:
                print("  ref:", m)
        print(t[:n])
        return t
    except Exception as e:
        print(f"\n=== {url} FAILED {e}")
        return ""


t = show("https://www.tsunami.gov/php/previousEvents.php", n=6000)
for m in re.finditer(r"<form[^>]*>", t):
    print("FORM:", m.group(0))
for m in re.finditer(r'<(?:input|select)[^>]*name="([^"]+)"[^>]*>', t):
    print("FIELD:", m.group(0)[:200])
show("https://www.tsunami.gov/", n=4000)
show("https://www.tsunami.gov/events/xml/PAAQAtom.xml", n=3000, grep=False)
show("https://www.tsunami.gov/events/xml/PHEBAtom.xml", n=1500, grep=False)
# Rat Islands M7.4, 30 Nov 2026 03:08 UTC: try a dated search on the archive form
for params in ({"startDate": "2026-11-29", "endDate": "2026-12-01", "limit": "50"},
               {"start": "2026-11-29", "end": "2026-12-01", "limit": "50"}):
    show("https://www.tsunami.gov/php/previousEvents.php", params=params, n=5000)
