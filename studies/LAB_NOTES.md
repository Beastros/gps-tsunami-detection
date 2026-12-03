# Detector lab notes

## 2026-12-01 — v7 refinement and what limits it

**Data.** Saved per-link TEC from study runs 46757972670 (2016–2026 backtest and quiet days) and 46769681522 (the "big" set: every M7.8+ Pacific quake 2000–2015 that the live filters queue, plus quiet days). The lab (`studies/v7_lab.py`, `.github/workflows/v7-lab.yml`) re-runs any variant in minutes.

**Honesty rule, fixed before any variant was run.**
- DEV is everything before 2023, and every variant was compared on DEV and on the big set.
- HOLDOUT is 2023 onwards. It was scored once, for the chosen variant only.

### Findings

1. **The 2016–2026 "tsunamis" were almost all tiny.** They measured 5–24 cm at the scoring gauges. Only one was above 0.3 m: the 2025 M8.8 Kamchatka, at 1.07 m.
2. **Geomagnetic storms do not explain v7's false alarms.** The correlation between quiet-day scores and Kp was −0.08 (`studies/space_weather_check.py`).
3. **A few broken satellite arcs blew up the old statistic**, giving S values up to 800,000. Capping each sample at z² ≤ 25 (`v7clip`) fixes this.
4. **The origin test on its own does not separate tsunamis.** It compares S at the true epicentre against about 100 rotated fake epicentres. Combined with the shift null and capping, it removes most false alarms.
5. **Profiles along the expected front** (`studies/lab/tohoku_profile.py`) show a tsunami ripple for Tohoku 2011 at aira (Japan) and at the Hawaii stations. Bumps of the same size appear on quiet days at the low-latitude stations (Hawaii, Guam), so the network is too sparse to separate signal from background.

### Chosen variant: v7clip, detected if p_shift ≤ 0.01 and p_origin ≤ 0.05

| Set | Tsunamis | Quakes without tsunami | Quiet days |
|---|---|---|---|
| DEV (before 2023) | 0/11 | 1/13 | 1/42 |
| BIG (M7.8+ 2000–2015) | 2/18 (Tohoku and its same-day M7.9 aftershock) | 0/5 | 0/30 |
| HOLDOUT (2023 on, scored once) | 2/11 (Noto 2024, Aomori 2025, both near Japanese stations) | 0/7 | 2/42 |

- **Missed among the large tsunamis:** M8.8 Kamchatka 2025, Chile 2010, Kuril 2006, Peru 2001, Samoa 2009, Illapel 2015.
- **What it detects:** mostly tsunamis passing close to a station (Japan), or Tohoku-scale events.

### Conclusion

The statistics are now well behaved, with about 1 false alarm in 20–40 quiet days. Detection is limited by station density: 10–13 IGS stations spread across the Pacific. The published far-field detections (e.g. Tohoku over Hawaii) used dense regional networks.

**Next step under consideration:** dense regional networks, for example NOAA CORS in Hawaii, Alaska, Guam and American Samoa.

## 2026-12-01 (evening): regional dense networks (NOAA CORS)

**Data.** Run 46782300708 (`studies/regional_study.py`).
- 13 large far-field tsunamis (2006–2025), each crossed with the coastal regions it reached: Hawaii, Pacific Northwest, California and southern Alaska.
- 2 quiet days per event, giving 49 tsunami case-regions and 98 quiet case-regions.
- Up to 40 NOAA CORS stations per region, spaced at least 40 km apart.

**Findings.**
- The per-link circular-shift null is miscalibrated on dense data: 47 of 98 quiet days came out at p ≤ 0.01. Dense regional ionospheric ripples are coherent across links, which the shuffle breaks.
- Judged against each region's own quiet-day distribution, the physical-speed variant (`v7physclip`: 190–250 m/s, z² capped at 25) puts these tsunamis above every quiet day of their region:
  - Hawaii: Kamchatka 2025, Tohoku 2011 and Kuril 2006 (10.8, 7.5 and 5.3 robust SDs above the quiet median).
  - Pacific NW: Tohoku 2011 and Kamchatka 2025.
  - California: Illapel 2015.
  - Alaska: none.
- Leave-one-out quiet-day false alarms were about 1 in 26 per region.
- This scoring rule was picked after seeing these numbers, so the result is exploratory.

### Frozen regional rule (2026-12-01, before any fresh data)

Detector `v7physclip` on one region's NOAA CORS links. **Alarm if S exceeds the region's threshold:**

| Region | Threshold S | Basis |
|---|---|---|
| hawaii | 6.09 | max of 26 quiet days |
| pnw_coast | 3.44 | max of 26 quiet days |
| california_s | 4.01 | max of 26 quiet days |
| alaska_south | 4.12 | max of 20 quiet days |

**Next test.** Run 6 fresh quiet days per event, at offsets never used before (±28 to ±63 days), and count false alarms against these frozen thresholds.

## 2026-12-01 (night): fresh quiet days and causal timing

**Fresh quiet days (run 46787129444).** These were never used to set anything. The frozen per-region thresholds fired on 6 of 217, about 3%:

| Region | False alarms |
|---|---|
| Hawaii | 2/61 |
| Pacific NW | 1/58 |
| California | 3/58 |
| Alaska | 0/40 |

That matches the roughly 1-in-27 rate the thresholds were set for, so false-alarm calibration holds out of sample.

**Causal timing (`studies/lab/causal_regional.py`).** The score uses only data recorded up to a cutoff around the estimated arrival. Thresholds are set from the original quiet days and tested on the fresh ones.

- **Hawaii, arrival estimate − 30 min:** Kamchatka (S 11.5), Kermadec and Tohoku clear the threshold, with 3/77 fresh-quiet false alarms. At the estimate itself, Kamchatka, Tohoku and Simeonof clear it.
- **The arrival estimate is late.** It uses distance / 200 m/s to the region's centroid. Observed first arrivals in Hawaii were about 1 h earlier: Tohoku about 7.4 h after the quake against an estimate of 8.5 h, and Kamchatka about 5.8 h against 7.1 h.
- **So Hawaii detections land around or after the wave reaches the islands.** That fits the physics: the pierce points of Hawaii's receivers lie within a few hundred km of the islands, and the ionospheric response lags the sea surface by 10–30 min.
- **West Coast and Alaska:** nothing is reliable before arrival.

### Conclusion

A dense Hawaii network confirms the largest far-field tsunamis (Kamchatka 2025, Tohoku 2011, Kuril 2006) with about 3–4% false alarms per event check. The confirmation arrives as the wave reaches Hawaii, not before.

Its warning value is downstream. A Hawaii confirmation comes about 2–3 h before the same wave reaches California and the Pacific Northwest (Tohoku and Kamchatka). For Hawaii itself it gives no lead time, and for a Cascadia event it cannot help: waves reach the coast in 15–30 min. For Cascadia the quake alert is the warning.

## 2026-12-02: travel times and the live DART stage

**Travel times (`tsunami_travel.py`).**
- **Method:** fast marching on ETOPO1 depth (0.1°, Mercator grid), wave speed sqrt(g·h).
- **Validation:** against 806 far-field (> 1000 km) observed arrivals in the NCEI database, from 12 events. The median error is 16–18 min, about 3% of travel time, and 80% fall within ±42 min (`studies/travel_validation.py`).
- **Correction:** one factor (×1.023, the physical slowdown that linear long-wave theory misses) removes the bias. This holds under leave-one-event-out.

**Live DART stage (`dart_live.py`), backtest in `studies/lab/dart_backtest.py`.**
- **Setup:** 13 large tsunamis (2006–2025) and 26 quiet days. Each case is evaluated as of quake + 16 h, using past-only detiding.
- **Without an event-mode requirement:** 11/13 tsunamis confirmed, but 14/26 quiet days had a false confirmation. All of those came from small (2–6 cm) excursions in 15-minute standard-mode data.
- **Requiring the buoy's own event-mode trigger:** 11/13 tsunamis and **0/26 quiet days**. The missed tsunamis are Simeonof 2020 and Kermadec 2021.
- **First confirmations:**

| Event | Time after quake | Amplitude at buoy | Warning before predicted Hilo arrival |
|---|---|---|---|
| Tohoku | 32 min | 1.9 m | 7.5 h |
| Kamchatka 2025 | 21 min | 0.85 m | 6.2 h |
| Chignik | 17 min | 1.6 m | 4.7 h |
| Iquique | 18 min | 0.25 m | — |
| Illapel | 40 min | 0.12 m | — |

The event-mode requirement was chosen after seeing this backtest, but it is a physical criterion (the buoy's independent trigger), not a tuned number. Frozen 2026-12-02.

## 2026-12-03: wave size from buoy amplitude, and a DART spike guard

**Question.** Once buoys confirm a tsunami, can their open-ocean amplitude predict the largest wave at a US tide gauge?

**Data.** `studies/lab/wave_size_data.py` (lab run 47039214360) → `data/wave_size_data.json`: every NCEI Pacific earthquake tsunami 2006–2025 (M ≥ 7.0) with a tide-gauge maximum at one of the 29 forecast places, and the frozen live DART stage run as of quake + 16 h. 28 events with far-field (> 1000 km) records, 361 place-event pairs, 272 with a usable buoy known at least 30 min before the forecast arrival.

**Rules fixed before any fit** (`studies/wave_size_study.py`, committed first): M0 magnitude only; M1 directional-buoy amplitude × geometric spreading × shrunk site term; leave one event out; M1 goes live only if it beats M0 on median factor error and has ≥ 50% within a factor of 2.

**Result (`studies/wave_size_results.json`):**

| Leave-one-event-out | Median factor error | Within ×2 | NOAA class correct |
|---|---|---|---|
| M0, magnitude only (same 272 pairs) | 1.62 | 65% | 81% |
| M1, buoy-scaled | 1.62 | 62% | 79% |

**Decision: M1 does not go live.** It did not beat magnitude alone.

**Noticed afterwards (exploratory, not a test):** most pairs are small far-field waves (under 0.3 m), where both models are equally rough. For the waves that matter, M1 was much better: waves ≥ 0.5 m (43 pairs, 7 events) median factor 1.61 vs 2.91 for M0; ≥ 0.3 m (75 pairs, 9 events) 1.61 vs 1.91. Magnitude alone badly underpredicts the biggest ones (Tohoku at Crescent City: 2.47 m measured, M0 0.43 m, M1 2.0 m). The fitted spreading exponent (−0.52) matches the physical R^−½, and the site terms put Crescent City, Kahului, Hilo and Port San Luis high, Astoria and Wake low, as expected.

**So M1 runs in shadow** (`wave_size.py`): computed for every confirmed tsunami, shown in the report as an untested estimate, never texted, and graded by the scoreboard on new events. **Prospective rule, frozen now:** it may go live once 5 new events have a measured wave ≥ 0.3 m at a forecast place, if on those its median factor error is ≤ 2 and ≥ 50% are within a factor of 2.

**DART spike guard (amendment to `dart_live.py`).** Building this data set showed "confirmed" buoys with 11.7, 20.0, 25.0 and 31.0 m amplitudes (Vanuatu 2009 at 21418, Santa Cruz 2013 at 52403 and 51407, Shumagin 2020 at 46413): data spikes, not tsunamis (the largest ever measured at a DART is ~1.9 m, Tohoku). A live spike like that would have sent a false "TSUNAMI CONFIRMED". Excursions above 5 m are now treated as bad data. This can only remove confirmations, so the 0/26 quiet-day result stands; the 11/13 tsunami result is unchanged (every affected event had other genuine confirmations).
