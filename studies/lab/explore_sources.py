"""Probe public data sources (tsunami.gov message archive) from CI. Exploration only."""
import re
import requests

UA = {"User-Agent": "gps-tsunami-detection research (github.com/Beastros/gps-tsunami-detection)"}


def show(url, params=None, n=3000):
    try:
        r = requests.get(url, params=params, headers=UA, timeout=60)
        t = r.text
        print(f"\n=== GET {r.url} -> {r.status_code} {r.headers.get('content-type')} {len(t)} chars")
        print(t[:n])
        return t
    except Exception as e:
        print(f"\n=== {url} FAILED {e}")
        return ""


show("https://www.tsunami.gov/events/js/PAAQ.js", n=3000)
show("https://www.tsunami.gov/events/js/PHEB.js", n=1500)
show("https://www.tsunami.gov/events/js/previous.js", n=1500)
t = show("https://www.tsunami.gov/php/previousEvents.php", n=0)
for m in re.finditer(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', t):
    print("OPTION:", m.group(1), "|", m.group(2).strip())
t = show("https://www.tsunami.gov/php/prevEventresults.php",
         params={"twc": "Any", "start_date": "2026-11-29", "end_date": "2026-12-01", "bulletin_count": "60",
                 "Submit": "Submit"}, n=0)
body = re.sub(r"(?s)<head.*?</head>", "", t)
i = body.find("<table")
print(re.sub(r"\s+", " ", body[i:i + 8000]))
for m in sorted(set(re.findall(r'href="([^"]+)"', body)))[:200]:
    if "events/" in m:
        print("  ev:", m)
