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
