# GPS Ionospheric Tsunami Detection

An **8-channel** real-time sensor fusion pipeline for Pacific tsunami early warning using GPS Total Electron Content (TEC) perturbations fused with ocean pressure buoys, ionosonde measurements (seven GIRO stations in the checker), constellation cross-validation, DYFI felt reports, and seismic focal mechanism scoring (plus a dedicated space-weather quality gate on TEC).

**Independent research project.** All data sourced from free public APIs and open-source tools. Zero cost to run.

🌊 **Live Dashboard**: [beastros.github.io/gps-tsunami-detection](https://beastros.github.io/gps-tsunami-detection/)

---

## What This Does

When a tsunami crosses the open ocean it generates an Atmospheric Gravity Wave (AGW) that rises to the ionosphere (~300 km) and disturbs electron density. GPS signals passing through this region show the disturbance as a TEC (Total Electron Content) perturbation.

The pipeline identifies tsunami signals by requiring that the perturbation propagates **coherently between two or more GPS stations** separated by ≥1,000 km, at a speed consistent with open-ocean tsunami propagation (150–350 m/s), in the direction consistent with the known epicenter, beginning 1.5–22 hours post-earthquake.

This spatiotemporal consistency test eliminates 94–98% of single-station false alarms. The sensor stack (including the space-weather gate and DYFI) then fuses evidence into a single `combined_confidence` score (0–1).

---

## 8-Channel Sensor Stack

| Channel | Source | Max Contribution |
|---|---|---|
| GPS TEC coherence | NASA CDDIS RINEX L1/L2 | 0.55 × space weather reliability |
| Space weather gate | 4-channel NOAA SWPC | Penalty multiplier on TEC weight |
| GLONASS + Galileo | Same RINEX, R/E satellites | ±0.10 constellation agreement bonus |
| dTEC/dt | Derived from GPS TEC | +0.05 corroboration bonus |
| DART ocean pressure | NOAA NDBC — 34 Pacific Ring-of-Fire buoys (configured) | +0.45 |
| GIRO ionosonde foF2 | GIRO DIDBase — 7 stations | +0.12 |
| DYFI felt reports | USGS event detail API | +0.02 / +0.04 |
| ShakeMap focal mechanism | USGS moment tensor API | Hard gate + tsunamigenic prior weight |

**combined_confidence formula:**
```
tec_reliability = max(1.0 - sw_score * 0.6, 0.2)
tec_contrib     = 0.55 * tec_reliability * tsunamigenic_weight  (0 if not detected)
dart_contrib    = dart_score * 0.45       (-0.08 if negative)
const_contrib   = +0.10 agreement / -0.10 disagreement / +0.03 partial
dtec_contrib    = +0.05 if dTEC/dt corroborates
iono_contrib    = +0.12 if ionosonde confirmed
combined        = min(sum, 1.0)
```

DYFI (+0.02 / +0.04 from `dyfi_checker.py`) is recorded at **score time** in `running_log.json` (`scorer.py`); it is **not** part of the detector `combined` sum above. Map pings use `dyfi_poller.py` → `dyfi_pings.json`.

Strike-slip events (tsunamigenic index < 0.25 from USGS ShakeMap moment tensor) are hard-gated before any RINEX processing.

---

## Station Network

| Station | Location | Lat | Lon | Zone Constraint |
|---|---|---|---|---|
| MKEA | Mauna Kea, HI | 19.801 | −155.456 | None |
| KOKB | Kokee, Kauai, HI | 22.127 | −159.665 | None |
| HNLC | Honolulu, HI | 21.297 | −157.816 | None |
| GUAM | Guam | 13.489 | 144.868 | None |
| CHAT | Chatham Islands, NZ | −43.956 | −176.566 | None |
| THTI/THTG | Tahiti | −17.577 | −149.606 | None |
| AUCK | Auckland, NZ | −36.602 | 174.834 | None |
| NOUM | Noumea, New Caledonia | −22.270 | 166.413 | None |
| KWJ1 | Kwajalein, Marshall Islands | 8.722 | 167.730 | None |
| HOLB | Holberg, BC, Canada | 50.640 | −128.133 | Cascadia only (lat 40–52, lon −135 to −120) |

HOLB is restricted to Cascadia-geometry epicenters to prevent cross-basin spurious pair detections on Japan/Kermadec events.

---

## Detection Parameters (frozen 2025-04-22)

| Parameter | Value |
|---|---|
| Magnitude threshold | Mw ≥ 6.5 |
| Depth limit | ≤ 100 km |
| AGW propagation speed | 150–350 m/s |
| TEC detection window | +1.5 to +22h post-quake |
| SNR threshold | 2.0σ, minimum duration 3 min |
| Long baseline minimum | 1,000 km between station pairs |
| Calibration model | wave_m = 2283.839 × TEC × 10^(0.771 × Mw) / dist_km^2.614 |

---

## Validated Results (V5 Backtest)

**TPR = 1.00, FPR = 0.00 (TP=4, TN=5, FP=0, FN=0)**

| Event | Mw | Result | Conf | Notes |
|---|---|---|---|---|
| Tohoku 2011 | 9.1 | TRUE_POSITIVE | 0.52 | KOKB–GUAM +9.7h 153 m/s |
| Chile 2010 | 8.8 | TRUE_POSITIVE | 0.52 | HNLC–GUAM +2.7h 322 m/s |
| Kuril 2006 | 8.3 | TRUE_POSITIVE | 0.52 | KOKB–NOUM +8.0h 238 m/s |
| Haida Gwaii 2012 | 7.7 | TRUE_POSITIVE | 0.62 | HNLC–GUAM +1.5h 303 m/s |
| Samoa 2009 | 8.1 | CORRECT_ABSTENTION | 0.00 | No anchor geometry |
| Sumatra 2012 strike-slip | 8.6 | TRUE_NEGATIVE | 0.00 | ShakeMap gate (tsunamigenic_weight=0) |
| Okhotsk 2013 deep | 8.3 | TRUE_NEGATIVE | 0.29 | tsunamigenic_weight=0.4; depth gate fires first in live pipeline |
| Kermadec 2011 | 7.4 | TRUE_NEGATIVE | 0.00 | HOLB zone constraint blocked cross-basin pairs |
| Tohoku foreshock 2011 | 7.2 | TRUE_NEGATIVE | 0.00 | HOLB zone constraint blocked cross-basin pairs |

Backtest confidence scores are TEC-only (DART and ionosonde historical data not available via public API for 2006–2013 events). Live events receive full 8-channel fusion.

### Independent validation, 2026-12-01 (important)

A larger study ([`studies/RESULTS.md`](studies/RESULTS.md)) ran the live pipeline, parameters unchanged, on every M≥7 quake from 2016 to April 2026 that the live filters would queue (42), plus 41 quiet control days with no M≥6 quake within ±2 days:

| | Result |
|---|---|
| Tsunamis detected (TEC) | 14/22 (64%) |
| False alarms on quakes without a tsunami | 10/20 (50%) |
| False alarms on quiet control days | 25/41 (61%) |

The single-pair coherence test fires on most quiet days as well, so at present it does not separate tsunamis from ordinary ionospheric variability. The nine-event V5 backtest above did not include quiet days at today's station density. Likely cause: any onset at one station is matched against any onset at another across a 20-hour window, and with 10+ stations and dozens of 2σ triggers per station, some pair almost always falls inside the 150–350 m/s window (control-day "speeds" span that whole range). A next detector version should tie each onset to the epicentre (arrival ≈ distance / speed from the quake time) and require consistent moveout across several stations; it must then be tested on fresh control days.

**Follow-up, same day.** (1) The detector had only ever read the quake's own UTC day although its window runs to +22 h; on average half the window was never analysed (none of it for late-UTC quakes such as the 2025 Mw8.8 Kamchatka event). Fixed. (2) v6 was added: each station's 3 strongest onsets must fit one epicentral moveout across ≥3 stations spanning ≥1000 km, judged by a permutation test (p ≤ 0.01). On complete data:

| | v5 (pair test) | v6 (moveout + permutation) |
|---|---|---|
| Tsunamis detected | 17/22 | 0/22 |
| False alarms, quakes without tsunami | 18/20 | 0/20 |
| False alarms, quiet days | 38/41 | 3/41 |
| False alarms, unseen quiet days | 37/43 | 0/43 |

v5 fires on almost everything; v6 controls false alarms but finds no tsunami. Conclusion: the current TEC processing (one median-stacked series per station, 2σ onset triggers) does not carry a detectable tsunami signature. Systems that do detect tsunamis in TEC (e.g. NASA JPL GUARDIAN) analyse each satellite–receiver link at its ionospheric pierce point. That processing change is the next research step. Phone alerts report only the v6 result.

---

## Live Pipeline

The operational pipeline monitors USGS in real time, downloads GPS RINEX data, runs the **8-channel** detector (space weather is applied inside the detector path), scores predictions against NOAA tide gauges, updates the DYFI ping file for the dashboard, and repeats on a **15-minute** cadence via Windows Task Scheduler or GitHub Actions. On GitHub, one job loops a cycle every 15 minutes for ~5¾ h and then starts its successor (GitHub's own scheduler dropped most 15-minute runs); an hourly schedule restarts the chain if it ever breaks (with optional **2-minute fast poll** when `fast_poll.json` is active after a large near-threshold event).

### Pipeline Stages

```
[1] USGS listener       — polls Mw6.5+ shallow Pacific events every 15 min;
                          filters strike-slip via USGS ShakeMap moment tensor
[2] RINEX downloader    — fetches GPS/GLONASS/Galileo obs from NASA CDDIS
                          (RINEX 2 short names and RINEX 3 long-name Hatanaka files).
                          Near-real-time: until the daily file exists, the quake day is
                          assembled from CDDIS hourly files; results are marked
                          provisional, re-run every 2 h, and finalised on daily files
[3] Detector runner     — 8-channel fusion: TEC coherence, SWPC space-weather gate,
                          GLONASS/Galileo, dTEC/dt, DART, ionosonde, ShakeMap prior
[4] Scorer              — scores vs 4-station NOAA tide gauge network at T+24h
[5] DYFI poller         — writes dyfi_pings.json for the GitHub Pages dashboard map
[6] Alerting            — email + Discord on new candidates, detections, Pacific near-misses, and pipeline errors
```

### Scoring — Tide Gauge Network

| Station | ID | Location |
|---|---|---|
| Hilo, HI | 1617760 | 19.73°N 155.09°W |
| Midway Atoll | 1619910 | 28.21°N 177.36°W |
| Wake Island | 1890000 | 19.29°N 166.62°E |
| Pago Pago, AS | 1770000 | 14.28°S 170.69°W |

### Running the Pipeline

```powershell
# Run one cycle manually:
python pipeline.py --once

# Run the full health check (23 sections — see list below):
python health_check.py
```

### Environment Setup

Requires a `.env` file in the pipeline directory (never committed to git):

```
EARTHDATA_USER=your_nasa_earthdata_username
EARTHDATA_PASS=your_nasa_earthdata_password
NOTIFY_EMAIL=your_email@gmail.com
NOTIFY_APP_PASSWORD=xxxx xxxx xxxx xxxx
DISCORD_WEBHOOK_URL=your_discord_webhook_url

# Optional — override path for dyfi_pings.json (default: same folder as dyfi_poller.py)
# DYFI_PINGS_OUTPUT=/path/to/dyfi_pings.json
```

- `EARTHDATA_*`: free NASA Earthdata account at urs.earthdata.nasa.gov
- `NOTIFY_APP_PASSWORD`: Gmail App Password from myaccount.google.com/apppasswords
- `DISCORD_WEBHOOK_URL`: Discord channel webhook URL — used for detector predictions, **Pacific near-miss seismic** (same channel as your phone notifications), and pipeline errors. Regenerate if ever exposed in chat logs
- `DYFI_PINGS_OUTPUT`: only if `dyfi_pings.json` should be written somewhere other than the pipeline directory

---

## Repository Structure

```
# Live operational pipeline
pipeline.py               # Master orchestrator — runs all stages every 15 min
usgs_listener.py          # Polls USGS, filters focal mechanism via ShakeMap
rinex_downloader.py       # Downloads RINEX from NASA CDDIS (Earthdata session auth)
detector_runner.py        # 8-channel fusion detector + zone constraints
scorer.py                 # Scores predictions vs 4-station tide gauge network
space_weather.py          # 4-channel NOAA SWPC space weather quality score
dart_checker.py           # DART check: nearest 10 of 34 buoys, NOAA NDBC water column height; tide (M2,S2,N2,K1,O1)
                          #   interpolated across the arrival window; >= 2 samples above max(5 sigma, 1.5x background, 1.5 cm)
ionosonde_checker.py      # GIRO DIDBase foF2 anomaly detection (7 stations configured)
notify.py                 # Gmail email alerts
notify_discord.py         # Discord webhook — predictions, near-misses, pipeline errors
backtest.py               # Historical backtester
health_check.py           # 23-section verification — uses this folder by default; env overrides in script header
adaptive_thresholds.py    # Bayesian threshold recommender (advisory)
dyfi_checker.py           # DYFI contribution helper (USGS event API)
dyfi_poller.py            # DYFI shake ping map — Mw5.0+ Pacific → dyfi_pings.json (dashboard)
run_and_push.bat          # Task Scheduler target (or push_logs.bat in-repo) — runs pipeline + git push
CLAUDE_CODE_RULES.md      # Environment reference — Windows/deployment pitfalls

# Live data (auto-updated every 15 min by pipeline)
running_log.json          # Scored event log — read by dashboard (Events / metrics)
poll_log.json             # USGS poll history — includes total_queued, pending, scored per poll
event_queue.json          # Internal event state — drives alert banner when events are in-flight
dyfi_pings.json           # DYFI ping list — read by dashboard for map overlays

# Dashboard
index.html                # GitHub Pages UI: NOAA SWPC (client) + repo JSON; dynamic poll refresh
dart_stations_pacific.json # Canonical 34-station Pacific DART catalog for map + ops consistency

# Historical validation and research scripts
scripts/
  detector_params.py        # FROZEN parameters — do not modify
  coherence_kpgated.py      # Primary detector (historical)
  blind_validation.py       # Blind validation: Kuril 2006, Samoa 2009
  cascading_demo.py         # End-to-end prediction demo: Chile 2010
  calibration_updated.py    # Calibration model fit and evaluation
  control_day_batch.py, peru_twoday.py, sumatra_tonga.py,
  pierce_point_weighted.py, van_allen_backtest.py, new_events.py   # case studies and experiments

The live pipeline runs from the repository root; `scripts/` holds research code only.

figures/
  blind_validation.png
  cascading_demo.png
  calibration_updated.png
```

---

## Data Sources (all free)

| Source | Data | URL |
|---|---|---|
| NASA CDDIS | RINEX GPS/GLONASS/Galileo observations | cddis.nasa.gov/archive/gps/data/daily/ |
| NOAA CO-OPS | Tide gauge water level | api.tidesandcurrents.noaa.gov |
| NOAA SWPC | Space weather (e.g. Kp, IMF Bz, solar wind speed, GOES X-ray; feeds used by pipeline + dashboard) | services.swpc.noaa.gov |
| NOAA NDBC | DART ocean pressure buoys (34 configured Pacific Ring-of-Fire stations; catalog in dart_stations_pacific.json) | ndbc.noaa.gov |
| USGS | Real-time earthquake feed + ShakeMap moment tensors | earthquake.usgs.gov |
| GIRO DIDBase | Ionosonde foF2 measurements (7 stations in ionosonde_checker) | giro.uml.edu/didbase |

---

## Requirements

```
python >= 3.9
numpy scipy pandas matplotlib georinex ncompress hatanaka requests
```

```
pip install -r requirements.txt requests
```

---

## Health Check (23 Sections)

`health_check.py` verifies the full system in one pass. It resolves **`PIPELINE_DIR`** to the directory containing `health_check.py` (your clone or copied pipeline folder). If that file is the copy under **`scripts/`**, the default is the **parent** directory (repo root). Optional: set **`GPS_TSUNAMI_PIPELINE_DIR`** and **`GPS_TSUNAMI_REPO_DIR`** if your Task Scheduler working directory and git clone differ. **`dart_checker`** is included in the repository. Windows-only sections (Task Scheduler) warn on non-Windows hosts. Sections:

```
[ 1] Required files          [11] NOAA tide gauge (CO-OPS)
[ 2] Credentials (.env)     [12] Gmail SMTP
[ 3] Python imports          [13] Discord webhook
[ 4] Pipeline module integrity [14] GitHub repo & dashboard (raw JSON on main)
[ 5] Pipeline dedup         [15] Git push health
[ 6] USGS feed               [16] GPS station network (V4)
[ 7] NASA CDDIS auth         [17] Log file freshness (poll_log, task_runner)
[ 8] NOAA SWPC feeds         [18] Event queue status
[ 9] NOAA NDBC / DART        [19] Adaptive thresholds file
[10] GIRO Digisonde          [20] Windows Task Scheduler ("GPS Tsunami Master")
        + Section 22: DYFI checker (import + API smoke test)
        + Section 23: DYFI poller / dyfi_pings.json freshness
```

---

## Tsunami tracking and phone alerts

Every pipeline cycle (15 min) `event_tracker.py` follows each quake from the last 30 h through four steps. Each step sends **one** phone alert (`alerts.py`; de-duplicated in `alert_state.json`):

| Step | What happens | Alert |
|---|---|---|
| 1 · Quake | M≥7.0 Pacific subduction quake (`ALERT_QUAKE_MIN_MAG`). `tsunami_travel.py` computes first-wave arrival times for 29 US/Pacific places from real ocean depth (ETOPO1, fast marching). | "Tsunami POSSIBLE", with arrival times for Hawaii, West Coast, Alaska |
| 2 · Ocean buoys | `dart_live.py` watches each DART buoy in its predicted arrival window. **Confirmed** only when the buoy's own tsunami trigger fired (rapid event-mode data). | "TSUNAMI CONFIRMED" (wave size, arrival times) or "Stand down: no significant tsunami" |
| 3 · Coast gauges | `gauge_live.py` watches NOAA tide gauges (water level minus predicted tide) around each forecast arrival. Counts only after buoy confirmation. | "Waves at Hilo: 1.3 m …" (first per region) |
| 4 · Ionosphere | GPS detectors (research). | none: dashboard only |

**Validation:**
- **Travel times:** median error ~18 min against 806 observed far-field arrivals in the NOAA NCEI database (`studies/travel_validation.py`).
- **Buoy stage, 2006–2025 backtest:** 11/13 large tsunamis confirmed, 0/26 quiet days falsely confirmed (`studies/lab/dart_backtest.py`).
- **Kamchatka M8.8, 2025:** confirmed 20 min after the quake, about 6 h before waves reached Hawaii.
- **Replay:** `studies/lab/alert_dryrun.py` replays past events and prints every text that would have been sent.

Also sent: an M≥7.5 Pacific quake that is not a tsunami type (deep or strike-slip; `ALERT_NEAR_MISS_MIN_MAG`). Times are shown in `ALERT_TZ` (default America/New_York). This is a research system: official alerts are at [tsunami.gov](https://www.tsunami.gov).

Configure any of these as GitHub repository secrets (or in `.env` locally):

| Channel | Secrets | Notes |
|---|---|---|
| ntfy push (recommended, free) | `NTFY_TOPIC` | Install the ntfy app, subscribe to the same hard-to-guess topic name |
| Email (Gmail) | `NOTIFY_EMAIL`, `NOTIFY_APP_PASSWORD`, optional `NOTIFY_TO` | Gmail app password, not your normal password |
| Real SMS (Twilio, paid) | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM`, `SMS_TO` | US numbers need A2P 10DLC registration |
| Discord | `DISCORD_WEBHOOK_URL` | Posts with @everyone so the phone app notifies |

US carriers have shut down email-to-text gateways (`@vtext.com`, `@tmomail.net`, `@txt.att.net`), so emailing a phone number no longer produces a text. After adding secrets, run **Actions → Send test alert → Run workflow**.

## Maintenance log

**2026-12-01 — data path fixes (detection parameters unchanged)**
- *RINEX 3 support.* Most IGS stations (MKEA, GUAM, AUCK, THTI, the Japanese sites, PIMO, POHN…) now publish only RINEX 3 long-name Hatanaka files. The downloader only recognised RINEX 2 names, so every live event since May reached the detector with 1–2 stations. It now converts RINEX 3 files to the names the detector expects and uses the IGS merged broadcast file for elevation masks. Re-running the 19 Jun 2026 Kamchatka Mw6.6 event: 2 → 11 stations, TEC detection on HNLC–GUAM, 3/3 constellation agreement, combined confidence 0.00 → 0.875, true positive.
- *DART channel.* `dart_checker.py` had never been committed, so DART fusion was skipped in every GitHub run. It is now included (a new implementation). On the six 2026 events it confirms the two gauge-confirmed tsunamis (Ōfunato, Kamchatka) and is negative on the other four. Its thresholds were set while looking at these same six events, so treat that as a sanity check, not an independent validation.
- *Western Aleutians.* The Alaska/Aleutian zone now spans 165°E–145°W; 165°E–180° was outside every zone.
- *Phase selection.* With RINEX 3, the detector uses the L1/L2 signal with the most data, and Galileo uses E5b (L7) to match its frequency constant.
- The six live events from 2026 were reprocessed with the fixed data path.
- Removed the hantavirus outbreak dashboard copy, its workflows, and outdated duplicate modules in `scripts/`; fixed text-encoding damage in log messages.

**2026-12-01 — upgrades**
- *Near-real-time mode.* The pipeline no longer waits a day for daily RINEX: it assembles the quake day from CDDIS hourly files (posted minutes after each hour), runs the detector a few hours after the quake, marks the result provisional, re-runs every 2 h, and scores only the final run on daily files. Discord re-alerts only when a re-run newly detects.
- *Reliable 15-minute cadence* on GitHub Actions (self-continuing loop; see `.github/workflows/pipeline-push.yml`).
- *Space-weather gate wired in.* `get_space_weather_quality()` was imported but never called, so the SWPC gate never ran. It now runs for events up to 30 h old (the SWPC feeds are real-time only).
- *Kp time check.* The Kp lookup only accepts a reading within 3 h of the quake; older events previously took the nearest reading from the last 7 days.
- *Tide gauges.* Johnston Atoll (1619543) no longer returns data; Wake Island (1890000) replaces it.
- *DART thresholds frozen* on 2026-12-01 (`DART_PARAMS_FROZEN` in `dart_checker.py`).
- *Validation studies* (`studies/`): backtest of every M≥7 2016–Apr 2026 quake the live filters would queue, plus quiet control days. Results: [`studies/RESULTS.md`](studies/RESULTS.md).

## Key Findings

1. **Long-baseline coherence eliminates 94–98% of false alarms.** Single-station processing produces 29–131 false triggers per day; the coherence requirement reduces this to zero across all tested control days.
2. **Network geometry is the primary detection variable.** Each Pacific source zone requires a specific upstream station. Station placement matters more than signal processing sophistication.
3. **Focal mechanism filtering is essential at lower magnitudes.** The tsunamigenic_weight prior (from USGS ShakeMap moment tensors) correctly gates strike-slip and deep-focus events that would otherwise score false positives.
4. **Station zone constraints prevent cross-basin spurious pairs.** HOLB (Holberg BC) produced false positives on Japan/Kermadec events until geographic zone constraints were applied, restoring FPR to 0.00.
5. **DART buoys provide the largest single non-TEC confidence contribution (+0.45).** In live events with DART confirmation, combined_confidence is expected to significantly exceed the TEC-only backtest baseline of 0.52.
6. **Detection range limit ~10,000–11,000 km at 2.0sigma.** Sumatra 2004 (Mw 9.1) geometry exceeded the maximum useful baseline at Hawaii.

---

## Status

**Live pipeline:** Operational on `main` — USGS listener, RINEX pull, detector, scorer, DYFI poller, JSON to GitHub, GitHub Pages dashboard (15-min cadence; fast poll when `fast_poll.json` is active).

- [x] Core GPS TEC coherence detector validated (TPR=1.00, FPR=0.00, 9-event backtest)
- [x] 8-channel sensor fusion (TEC, DART, ionosonde, GLONASS+Galileo, dTEC/dt, ShakeMap, space weather)
- [x] Calibration model (wave_m formula, r²=0.988)
- [x] Live operational pipeline (15-min poll cycle; fast poll via `fast_poll.json` when triggered)
- [x] HOLB geographic zone constraint (FPR=0.00 restored after V4 station expansion)
- [x] Adaptive threshold recommender (Bayesian, advisory)
- [x] Public dashboard — 4 tabs (Dashboard, Events, Poll Log, About)
- [x] Discord + email alerting
- [x] Discord alerts on Pacific near-miss seismic (`notify_discord.send_near_miss_alerts`)
- [x] 23-section health check
- [x] Historical backtester
- [ ] First live scored event (awaiting qualifying Pacific event)
- [ ] ML classifier (blocked until ~30 scored live events)
- [ ] NHESS Technical Note submission (blocked until ~10 scored live events)

---

*Parameters frozen 2025-04-22. All results reproducible from publicly available data. Independent research project; **live software stack is operational** — not a government-certified or public tsunami **warning** system.*
