# GPS Tsunami Detection

A free, open alert ladder for Pacific tsunamis, run entirely on public data and GitHub Actions. When a big Pacific earthquake happens it texts you, forecasts when the first waves reach 29 US and Pacific-island places, watches the deep-ocean buoys in the wave's path to confirm or stand down, and reports the waves as tide gauges measure them. Every event is then graded automatically against what the official warning centres said and what was actually measured.

It started as a GPS-ionosphere detector. That part is still here as research and is reported honestly below: on its own it is not yet a usable warning tool.

**Live dashboard:** [beastros.github.io/gps-tsunami-detection](https://beastros.github.io/gps-tsunami-detection/) · [Scoreboard](https://beastros.github.io/gps-tsunami-detection/scoreboard.html) · [Replays](https://beastros.github.io/gps-tsunami-detection/replay.html) · event reports at `report.html?id=<USGS id>`

> **Research system, not an official warning.** For official tsunami alerts use [tsunami.gov](https://www.tsunami.gov) and your local emergency officials.

---

## The alert ladder

Every 15 minutes (and every minute for new quakes) the pipeline follows each quake from the last 30 hours through these steps. Each step sends **one** phone alert, de-duplicated in `alert_state.json`.

| Step | What happens | Code | Alert |
|---|---|---|---|
| **1 · Quake** | USGS is checked every minute. Every shallow (≤100 km) M7.0+ quake anywhere on the Pacific rim is queued and texted, strike-slip ones too (worded "big tsunami unlikely"). Quakes from M6.5 are tracked on the dashboard. | `fast_quake.py`, `usgs_listener.py` | "M7.8 … tsunami possible", with first-wave times for Hawaii, the West Coast and Alaska |
| **Forecast** | First-wave arrival times for 29 places, by fast marching through real ocean depth (ETOPO1, 0.1°). | `tsunami_travel.py` | included in the texts |
| **2 · Ocean buoys** | Each DART buoy is watched in its predicted window. A tsunami counts as **confirmed** only when the buoy's own on-board trigger fired (rapid event-mode data) and the wave stands above the extrapolated tide. | `dart_live.py` | "TSUNAMI CONFIRMED" or "No significant tsunami" |
| **3 · Coast gauges** | NOAA tide gauges (water level minus predicted tide) around each forecast arrival. Counted only after a buoy confirmation, because harbours slosh by 10+ cm on their own. | `gauge_live.py` | "Waves at Hilo: 1.3 m …", first per region |
| **4 · Ionosphere** | GPS research detectors (below). The Hawaii dense-network rule runs automatically once the day's GPS files are complete. | `iono_live.py` | none: dashboard only |

`event_tracker.py` runs the forecast, buoy and gauge steps each cycle; `alerts.py` sends the texts (times in `ALERT_TZ`, default America/New_York). A deep M7.5+ quake that is not a tsunami type also gets a short "not a tsunami type" text.

### Official messages side by side

`bulletins.py` reads the public message archive of the two US Tsunami Warning Centers (NTWC, Palmer AK; PTWC, Honolulu) every cycle for events up to 3 days old. Each report lists every official message for that quake (time, centre, area, level, link to the text) and the wave heights the centres reported measuring. Nothing official feeds the alert ladder; it is there to compare.

### Scoreboard

`scoreboard.py` grades every event once its 30-hour window closes and writes `reports/scoreboard.json`, shown at [scoreboard.html](https://beastros.github.io/gps-tsunami-detection/scoreboard.html):

- **Speed:** our quake text vs the first official message, in minutes after the quake.
- **Verdict:** the buoy step's conclusion against the largest wave actually measured (from the warning centres' own observation tables, else our gauges after a buoy confirmation). *Hit*, *false alarm*, *correct all-clear*, *miss* (we stood down and a wave of 0.3 m or more, the NOAA advisory level, was measured), or *not graded*.
- **Forecast error:** observed minus forecast arrival at buoys and gauges.
- **Buoy lead time:** first buoy confirmation to the first forecast US arrival.

Grading rules were fixed on 2026-12-03, before any live event was graded.

---

## Validation (each rule frozen before the test it is scored on)

| Stage | Test | Result | Code |
|---|---|---|---|
| Arrival forecast | 806 observed far-field arrivals (> 1000 km), 12 tsunamis, NOAA NCEI | median error 16–18 min (about 3% of travel time); 80% within ±42 min | `studies/travel_validation.py` |
| Ocean buoys | 13 large tsunamis 2006–2025 and 26 quiet days, evaluated as of quake + 16 h | **11/13 confirmed, 0/26 false.** Missed: Simeonof 2020, Kermadec 2021 | `studies/lab/dart_backtest.py` |
| First confirmations | same backtest | Tohoku 2011 at 32 min (1.9 m at the buoy, 7.5 h before Hilo); Kamchatka 2025 at 21 min (6.2 h before Hilo); Chignik 2021 at 17 min | |
| Hawaii ionosphere (research) | 13 tsunamis × coastal regions; 217 fresh quiet days that set nothing | Kamchatka 2025, Tohoku 2011, Kuril 2006 detected; ~3% false alarms; the signal appears as the wave reaches Hawaii, not before | `studies/regional_study.py`, `iono_live.py` |
| Wave size from buoy amplitude (shadow) | 28 tsunamis 2006–2025, 272 place-event pairs, leave one event out | **Failed the pre-registered rule:** no better than magnitude alone overall (median factor error 1.62 vs 1.62). Better for waves ≥ 0.5 m (1.61 vs 2.91, 7 events), but that was noticed afterwards, so it runs in shadow and is graded on new events | `studies/wave_size_study.py`, `wave_size.py` |

Full notes, including what did not work: [`studies/LAB_NOTES.md`](studies/LAB_NOTES.md).

---

## The GPS-ionosphere research, honestly

A tsunami pushes the air above it, and the resulting wave disturbs the ionosphere ~300 km up, where GPS signals pick it up as a change in total electron content (TEC). This project set out to detect that automatically.

- **v5 (pair coincidence, 2025)** looked perfect on a 9-event backtest (4/4 tsunamis, 0/5 false), but a larger study (`studies/RESULTS.md`: every M≥7 Pacific quake 2016–April 2026 plus quiet days) showed it fires on most quiet days too (36/41). Those early numbers should not be quoted.
- **v6 (station moveout + permutation test)** controlled false alarms but found almost no tsunamis.
- **v7 (per-link pierce-point front stack, `v7_links.py`)** is well calibrated (about 1 false alarm in 20–40 quiet days) but with ~13 IGS stations spread across the Pacific it only detects tsunamis passing close to a station or Tohoku-scale events. Hold-out (2023 on, scored once): 2/11.
- **Dense regional networks (NOAA CORS).** With up to 40 receivers on one coast, the Hawaii network separates the three biggest far-field tsunamis since 2006 from 217 fresh quiet days (~3% false alarms). The detection comes as the wave reaches Hawaii, so it can confirm for coasts further downstream (2–3 h before California and the Pacific Northwest for Tohoku and Kamchatka) but cannot warn Hawaii itself. This is the rule `iono_live.py` now runs on every event; results appear in each report and on the scoreboard and are never texted.

The ionosphere results are kept separate from the alert ladder for that reason. The older 8-channel "combined confidence" fusion (TEC, GLONASS/Galileo agreement, dTEC/dt, ionosonde foF2, DART, ShakeMap prior, space weather, DYFI) still runs inside `detector_runner.py` for the research record; it does not drive any alert.

---

## How it runs

Everything runs on GitHub Actions from this repository; the dashboard is GitHub Pages reading the JSON the pipeline commits.

| Workflow | What it does |
|---|---|
| `pipeline-push.yml` | The live loop: one full cycle (`pipeline.py --once`) every 15 min and a USGS check (`fast_quake.py`) every minute in between, for ~5¾ h, then it starts its successor. An hourly cron restarts the chain if it breaks. |
| `health.yml` | Watchdog every 2 h: alerts if the loop stopped. `pipeline_health.py` also checks every source each cycle and alerts when a check goes red or recovers. |
| `test-alert.yml` | Sends a test alert through every configured channel. |
| `build-data.yml` | Rebuilds static data: bathymetry, observed arrivals, replays. |
| `lab-exec.yml`, `v7-lab.yml`, `regional-study.yml`, `studies.yml` | Research runs (backtests, detector variants, data pulls). |

A full cycle (`pipeline.py`): USGS → event tracker and alerts → GPS RINEX download (NASA CDDIS) → v7 detector → Hawaii ionosphere (`iono_live.py`) → tide-gauge scoring → DYFI map → official messages (`bulletins.py`) → event reports (`report_builder.py`) → scoreboard → health checks.

**After editing a workflow file,** restart the loop: cancel the running `pipeline-push.yml` run, then `gh workflow run pipeline-push.yml --ref main`. Python code and data are re-read every cycle.

### Alert channels

Set any of these as repository secrets (or in a local `.env`):

| Channel | Secrets | Notes |
|---|---|---|
| Discord | `DISCORD_WEBHOOK_URL` | Posts with @everyone so the phone app notifies |
| ntfy push (free) | `NTFY_TOPIC` | Install the ntfy app and subscribe to the same hard-to-guess topic |
| Email (Gmail) | `NOTIFY_EMAIL`, `NOTIFY_APP_PASSWORD`, optional `NOTIFY_TO` | Gmail app password |
| SMS (Twilio, paid) | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM`, `SMS_TO` | US numbers need A2P 10DLC registration |

GPS downloads need a free NASA Earthdata login: `EARTHDATA_USER`, `EARTHDATA_PASS`. Optional variables: `ALERT_QUAKE_MIN_MAG` (default 7.0), `ALERT_NEAR_MISS_MIN_MAG` (7.5), `ALERT_TZ`.

### Running locally

```bash
pip install -r requirements.txt requests
python pipeline.py --once        # one full cycle
python alerts.py --test          # test every configured alert channel
python scoreboard.py             # grade every event from reports/
python bulletins.py <usgs_id>    # official messages for one queued event
```

---

## Repository map

```
# Alert ladder
fast_quake.py         every-minute USGS check between cycles
usgs_listener.py      USGS feed, Pacific-rim zones, focal mechanism
tsunami_travel.py     arrival-time forecast (fast marching on ETOPO1 depth)
dart_live.py          live DART stage (event-mode confirmation)
gauge_live.py         live NOAA tide-gauge stage
event_tracker.py      runs forecast -> buoys -> gauges each cycle
alerts.py             phone alerts (Discord, ntfy, email, Twilio)
bulletins.py          official tsunami.gov messages per event
scoreboard.py         automatic grading -> reports/scoreboard.json
wave_size.py          wave-size estimate from buoy amplitude (shadow test, never texted)
pipeline.py           one full cycle; pipeline_health.py -> health.json

# GPS ionosphere (research)
rinex_downloader.py   RINEX 2/3 from NASA CDDIS (hourly and daily)
detector_runner.py    v5/v6/v7 detectors and the legacy fusion score
v7_links.py           per-link pierce-point TEC
iono_live.py          Hawaii NOAA CORS rule, run live
scorer.py             legacy tide-gauge scoring (Hilo, Midway, Wake, Pago Pago)

# Pages
index.html            dashboard
report.html           one page per event
scoreboard.html       graded events and frozen validation
replay.html           minute-by-minute replays of past tsunamis

# Data written by the pipeline
event_queue.json      every tracked event and its state
reports/              per-event reports, isochrones, index, scoreboard
alert_state.json      which alerts were sent (14-day memory)
health.json, poll_log.json, running_log.json, dyfi_pings.json

# Static data and research
data/                 ocean depth grid, forecast places, observed arrivals
studies/              validation studies, LAB_NOTES.md, lab scripts
scripts/              data builders (bathymetry, arrivals, replays), backfill, older experiments
```

---

## Data sources (all free and public)

| Source | Used for |
|---|---|
| USGS earthquake feeds and FDSN catalogue | quakes, magnitudes, focal mechanisms |
| NOAA NDBC DART | deep-ocean buoy pressure (realtime and archive) |
| NOAA CO-OPS | tide gauges (water level and tide predictions) |
| tsunami.gov | official NTWC/PTWC messages |
| NOAA NCEI / WDS tsunami database | observed arrivals and wave heights for validation |
| ETOPO1 (NOAA) | ocean depth for travel times |
| NASA CDDIS (IGS), NOAA CORS on AWS | GPS RINEX for the ionosphere research |
| NOAA SWPC | space weather |

## Changes

**2026-12-26**
- Java/Sunda zone (`usgs_listener.py`): shallow quakes on the Java Trench, Sunda Strait, and Bali west of 116E are tracked. The 1994 M7.8 and 2006 M7.7 Java tsunamis sat south of the Sumatra box and were dropped. The travel-time grid now starts at 90E so those western epicentres still get a forecast.

**2026-12-03**
- Scoreboard (`scoreboard.py`, `scoreboard.html`) and official tsunami.gov messages in every report (`bulletins.py`).
- Hawaii ionosphere rule now runs live as research step 4 (`iono_live.py`); it reproduces the study (Kamchatka 2025: S 11.85 against the 6.09 threshold; a quiet day 1.47).
- Wave-size forecast from buoy amplitude, tested with rules fixed in advance: it did not beat magnitude alone overall, so it runs in shadow (shown in reports, graded on the scoreboard, never texted) until 5 new events decide it.
- DART spike guard: excursions above 5 m are bad data (four such "confirmations" turned up in 2006–2025 archive data).
- Coverage audit (`scripts/backfill_events.py`) found three M7+ Pacific quakes since May 2026 that were never tracked: Mindanao M7.8 (June), Panama M7.7 (October) and Rat Islands M7.4 (30 Nov). The zones now cover the whole Pacific rim (Philippines/Taiwan/Ryukyu, Izu-Bonin/Marianas, New Guinea, New Zealand, Pacific Mexico, Panama), M7+ is tracked whatever the fault type, and the three were backfilled (marked as such, with no alert times).

**2026-12-02**
- Alert ladder: arrival forecast from real ocean depth, live DART stage with event-mode confirmation, live tide gauges, one text per step, every-minute quake check, health alerts and watchdog.

**2026-12-01**
- RINEX 3 support, DART checker committed, near-real-time hourly GPS mode, reliable 15-minute loop on GitHub Actions; v6/v7 detectors and the validation studies.

*Independent research project. All results reproducible from public data. Not a government warning system.*
