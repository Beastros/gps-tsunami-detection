# Validation study results

Generated 2026-12-01T21:29 UTC by `studies/run_study.py`. Live pipeline code, detection parameters frozen 2025-04-22. Truth = the scorer's tide gauges (Hilo, Midway, Wake, Pago Pago).

## Headline

| | Result |
|---|---|
| Backtest events (M≥7.0, 2016–Apr 2026, live filters) | 42 (42 with ≥2 GPS stations) |
| Tsunamis detected (TEC) | 17/22 (77%) |
| False alarms on quakes without a tsunami | 18/20 (90%) |
| False alarms on quiet control days | 36/41 (88%) |
| Confidence ≥ 0.35: tsunamis | 16/22 (73%) |
| Confidence ≥ 0.35: false alarms (non-tsunami + control) | 46/61 (75%) |
| Median lead time vs first gauge (detections) | -74 min |

Lead time assumes the GPS data had been available as it was recorded; with daily files the pipeline only confirms the next day (see the hourly near-real-time mode).

## Detectors: v5 (pair coincidence), v6 (station moveout), v7 (per-link pierce-point front stack)

| | v5 | v6 | v7 |
|---|---|---|---|
| Tsunamis detected | 17/22 (77%) | 1/22 (5%) | 5/22 (23%) |
| False alarms, quakes without tsunami | 18/20 (90%) | 0/20 (0%) | 1/20 (5%) |
| False alarms, control days | 36/41 (88%) | 2/41 (5%) | 4/41 (10%) |
| False alarms, fresh control days (unseen) | 36/43 (84%) | 0/43 (0%) | 5/43 (12%) |

## Backtest events

| Date | Event | Mw | Stations | Gauge tsunami | v5 | v6 (stations, p) | v7 (links, p, v) | Confidence | Outcome |
|---|---|---|---|---|---|---|---|---|---|
| 2016-04-28 | 3 km NW of Norsup, Vanuatu | 7 | 13 | no | yes | no (3, 0.0597) | no (60, 0.5373, 180.0) | 0.62 | FALSE_POSITIVE |
| 2016-12-08 | 69 km WSW of Kirakira, Solomon Islands | 7.8 | 12 | no | yes | no (0, –) | no (15, 0.0448, 260.0) | 0.43 | FALSE_POSITIVE |
| 2016-12-25 | 41 km SW of Quellón, Chile | 7.6 | 4 | no | yes | no (0, –) | no (9, 0.0796, 260.0) | 0.454 | FALSE_POSITIVE |
| 2017-09-19 | 1 km S of Matzaco, Mexico | 7.1 | 4 | no | yes | no (3, 0.0746) | no (13, 0.2388, 190.0) | 0.222 | FALSE_POSITIVE |
| 2017-11-19 | 85 km ENE of Tadine, New Caledonia | 7 | 12 | no | yes | no (2, –) | no (45, 0.3731, 160.0) | 0.282 | FALSE_POSITIVE |
| 2018-01-14 | 37 km W of Atiquipa, Peru | 7.1 | 4 | yes | no | no (0, –) | no (7, 0.199, 180.0) | 0.0 | FALSE_NEGATIVE |
| 2018-02-16 | 4 km S of Pinotepa de Don Luis, Mexico | 7.2 | 4 | no | yes | no (0, –) | no (13, 0.9303, 220.0) | 0.62 | FALSE_POSITIVE |
| 2018-08-29 | 238 km ESE of Tadine, New Caledonia | 7.1 | 13 | yes | yes | no (0, –) | no (49, 0.0647, 190.0) | 0.948 | TRUE_POSITIVE |
| 2018-11-30 | 1 km SE of Point MacKenzie, Alaska | 7.1 | 11 | yes | no | no (0, –) | **yes** (23, 0.005, 160.0) | 0.0 | FALSE_NEGATIVE |
| 2018-12-05 | 166 km ESE of Tadine, New Caledonia | 7.5 | 12 | yes | yes | no (0, –) | no (27, 0.1095, 170.0) | 0.275 | TRUE_POSITIVE |
| 2019-06-15 | Kermadec Islands, New Zealand | 7.3 | 5 | no | yes | no (2, –) | **yes** (24, 0.005, 150.0) | 0.454 | FALSE_POSITIVE |
| 2020-03-25 | 221 km SSE of Severo-Kuril’sk, Russia | 7.5 | 10 | yes | no | no (0, –) | **yes** (45, 0.01, 180.0) | 0.248 | FALSE_NEGATIVE |
| 2020-06-23 | 9 km SE of Santa María Xadani, Mexico | 7.4 | 3 | no | yes | no (0, –) | no (16, 0.5572, 150.0) | 0.586 | FALSE_POSITIVE |
| 2020-07-22 | 2020 Perryville, Alaska Earthquake | 7.8 | 9 | yes | yes | no (0, –) | no (36, 0.0249, 240.0) | 0.596 | TRUE_POSITIVE |
| 2021-02-10 | southeast of the Loyalty Islands | 7.7 | 11 | no | yes | no (0, –) | no (58, 0.7015, 240.0) | 0.569 | FALSE_POSITIVE |
| 2021-02-13 | 73 km ENE of Namie, Japan | 7.1 | 10 | no | yes | no (2, –) | no (36, 0.0697, 170.0) | 0.437 | FALSE_POSITIVE |
| 2021-03-04 | Kermadec Islands, New Zealand | 7.4 | 5 | yes | yes | no (0, –) | no (13, 0.1244, 150.0) | 0.451 | TRUE_POSITIVE |
| 2021-03-04 | 2021 Kermadec Islands, New Zealand Earth | 8.1 | 5 | yes | yes | **yes** (4, 0.005) | **yes** (9, 0.005, 230.0) | 0.615 | TRUE_POSITIVE |
| 2021-03-20 | 30 km E of Ishinomaki, Japan | 7 | 8 | no | yes | no (0, –) | no (41, 0.1343, 300.0) | 0.778 | FALSE_POSITIVE |
| 2021-07-29 | 2021 Chignik, Alaska Earthquake | 8.2 | 10 | yes | no | no (0, –) | no (49, 0.0149, 190.0) | 0.45 | FALSE_NEGATIVE |
| 2021-09-08 | Acapulco, Mexico | 7 | 4 | no | no | no (0, –) | no (21, 0.4527, 180.0) | 0.0 | TRUE_NEGATIVE |
| 2022-03-16 | 57 km ENE of Namie, Japan | 7.3 | 9 | no | yes | no (0, –) | no (33, 0.6965, 190.0) | 0.449 | FALSE_POSITIVE |
| 2022-03-31 | southeast of the Loyalty Islands | 7 | 10 | yes | yes | no (2, –) | no (55, 0.9254, 190.0) | 0.607 | TRUE_POSITIVE |
| 2022-11-11 | 205 km ESE of Neiafu, Tonga | 7.3 | 5 | yes | yes | no (0, –) | no (27, 0.0249, 160.0) | 0.424 | TRUE_POSITIVE |
| 2023-01-08 | 23 km WNW of Port-Olry, Vanuatu | 7 | 11 | yes | yes | no (0, –) | no (45, 0.9701, 160.0) | 0.604 | TRUE_POSITIVE |
| 2023-04-24 | Kermadec Islands, New Zealand | 7.1 | 5 | no | yes | no (3, 0.0796) | no (22, 0.0896, 170.0) | 0.435 | FALSE_POSITIVE |
| 2023-04-24 | 171 km SSE of Teluk Dalam, Indonesia | 7.1 | 5 | no | no | no (0, –) | no (21, 0.2139, 190.0) | 0.248 | CORRECT_ABSTENTION_NO_ANCHOR |
| 2023-05-19 | southeast of the Loyalty Islands | 7.7 | 11 | yes | yes | no (2, –) | no (64, 0.8706, 150.0) | 0.29 | TRUE_POSITIVE |
| 2023-05-20 | southeast of the Loyalty Islands | 7.1 | 11 | no | yes | no (3, 0.0348) | no (68, 0.0597, 190.0) | 0.29 | FALSE_POSITIVE |
| 2023-07-16 | 2023 Sand Point, Alaska Earthquake | 7.2 | 10 | yes | no | no (0, –) | no (49, 0.1592, 270.0) | 0.248 | TRUE_NEGATIVE |
| 2023-12-07 | 118 km S of Isangel, Vanuatu | 7.1 | 10 | no | yes | no (0, –) | no (56, 0.1045, 240.0) | 0.455 | FALSE_POSITIVE |
| 2024-01-01 | 2024 Noto Peninsula, Japan Earthquake | 7.5 | 9 | yes | yes | no (2, –) | **yes** (34, 0.005, 180.0) | 0.607 | TRUE_POSITIVE |
| 2024-06-28 | 10 km WSW of Atiquipa, Peru | 7.2 | 4 | yes | yes | no (0, –) | no (21, 0.0249, 280.0) | 1.0 | TRUE_POSITIVE |
| 2024-08-08 | 2024 Hyuganada Sea, Japan Earthquake | 7.1 | 10 | no | yes | no (2, –) | no (47, 0.1244, 230.0) | 0.603 | FALSE_POSITIVE |
| 2024-08-17 | 102 km E of Petropavlovsk-Kamchatsky, Ru | 7 | 10 | no | yes | no (0, –) | no (52, 0.2935, 220.0) | 0.619 | FALSE_POSITIVE |
| 2025-03-30 | 61 km SSE of Pangai, Tonga | 7 | 4 | no | yes | no (0, –) | no (20, 0.4776, 180.0) | 0.527 | FALSE_POSITIVE |
| 2025-07-20 | 2025 Eastern Kamchatka, Russia Earthquak | 7.4 | 10 | yes | yes | no (0, –) | no (48, 0.0846, 220.0) | 0.454 | TRUE_POSITIVE |
| 2025-07-29 | 2025 Kamchatka Peninsula, Russia Earthqu | 8.8 | 10 | yes | yes | no (0, –) | no (66, 0.0697, 230.0) | 0.901 | TRUE_POSITIVE |
| 2025-09-13 | 105 km E of Petropavlovsk-Kamchatsky, Ru | 7.4 | 10 | yes | yes | no (0, –) | no (48, 0.0597, 210.0) | 0.455 | TRUE_POSITIVE |
| 2025-09-18 | 140 km E of Petropavlovsk-Kamchatsky, Ru | 7.8 | 10 | yes | yes | no (0, –) | no (46, 0.2488, 160.0) | 1.0 | TRUE_POSITIVE |
| 2025-12-08 | 2025 Aomori Prefecture, Japan Earthquake | 7.6 | 10 | yes | yes | no (0, –) | **yes** (46, 0.01, 160.0) | 0.434 | TRUE_POSITIVE |
| 2026-04-20 | 102 km ENE of Miyako, Japan | 7.4 | 10 | yes | yes | no (2, –) | no (59, 0.796, 180.0) | 0.62 | TRUE_POSITIVE |

## Control days (no earthquake ≥ M6.0 within ±2 days; any detection is a false alarm)

| Date | Set | Geometry of | Stations | v5 | v6 | v7 | Confidence |
|---|---|---|---|---|---|---|---|
| 2016-05-05 | first | us10005c88 | 13 | **yes** | no | no | 0.62 |
| 2016-11-17 | first | us20007z80 | 11 | **yes** | no | no | 0.43 |
| 2017-09-12 | first | us2000ar20 | 4 | **yes** | no | no | 0.222 |
| 2018-01-07 | first | us2000cjfy | 4 | **yes** | no | no | 0.454 |
| 2018-08-08 | first | us1000gjaz | 13 | **yes** | no | no | 0.62 |
| 2018-11-28 | first | us1000i2gt | 12 | **yes** | no | no | 0.602 |
| 2018-12-07 | first | ak018fcnsk91 | 11 | **yes** | no | no | 0.224 |
| 2019-06-08 | first | us6000417i | 5 | **yes** | **yes** | **yes** | 0.782 |
| 2020-03-11 | first | us70008fi4 | 10 | **yes** | no | no | 0.454 |
| 2020-06-30 | first | us6000ah9t | 3 | **yes** | no | no | 0.586 |
| 2020-07-01 | first | us7000asvb | 9 | **yes** | no | no | 0.596 |
| 2021-01-27 | first | us6000dg77 | 11 | no | no | **yes** | 0.0 |
| 2021-01-30 | first | us6000dher | 10 | **yes** | no | no | 0.437 |
| 2021-02-25 | first | us7000dfk3 | 5 | **yes** | **yes** | no | 0.779 |
| 2021-02-25 | first | us7000dflf | 5 | **yes** | no | no | 0.943 |
| 2021-02-27 | first | us7000dl6y | 9 | **yes** | no | no | 0.45 |
| 2021-07-15 | first | ak0219neiszm | 9 | no | no | no | 0.0 |
| 2022-03-09 | first | us6000h519 | 10 | **yes** | no | no | 0.449 |
| 2022-03-10 | first | us7000gymk | 11 | **yes** | no | no | 0.607 |
| 2022-10-28 | first | us7000ip0l | 5 | **yes** | no | no | 0.424 |
| 2023-01-01 | first | us7000j2yw | 11 | **yes** | no | no | 0.931 |
| 2023-04-10 | first | us6000k6mg | 4 | **yes** | no | **yes** | 0.435 |
| 2023-04-10 | first | us7000jvl3 | 5 | **yes** | no | no | 0.455 |
| 2023-05-13 | first | us6000kdce | 11 | **yes** | no | no | 0.29 |
| 2023-06-02 | first | us6000kd0n | 10 | **yes** | no | no | 0.29 |
| 2023-07-30 | first | us7000kg30 | 10 | **yes** | no | no | 0.601 |
| 2023-11-30 | first | us7000lgwp | 10 | **yes** | no | no | 0.455 |
| 2023-12-25 | first | us6000m0xl | 9 | **yes** | no | no | 0.607 |
| 2024-06-07 | first | us6000n8tq | 4 | no | no | no | 0.0 |
| 2024-07-25 | first | us6000nith | 10 | **yes** | no | no | 0.603 |
| 2025-03-16 | first | us7000pntq | 4 | **yes** | no | no | 0.855 |
| 2025-09-04 | first | us7000qx2g | 10 | **yes** | no | no | 0.619 |
| 2025-09-06 | first | us7000qvw5 | 10 | **yes** | no | no | 0.455 |
| 2025-12-01 | first | us6000rtdt | 10 | **yes** | no | no | 0.434 |
| 2026-04-13 | first | us6000sri7 | 10 | **yes** | no | **yes** | 0.62 |
| 2026-05-01 | first | us6000sxwq | 10 | **yes** | no | no | 0.448 |
| 2026-06-03 | first | us6000t7zq | 10 | **yes** | no | no | 0.438 |
| 2026-06-12 | first | us7000sui3 | 10 | **yes** | no | no | 0.345 |
| 2026-07-31 | first | us7000t1bu | 2 | no | no | no | 0.0 |
| 2026-10-02 | first | us6000txpi | 8 | no | no | no | 0.0 |
| 2026-10-03 | first | us6000u4j2 | 8 | **yes** | no | no | 0.425 |
| 2016-05-08 | fresh | us10005c88 | 13 | **yes** | no | no | 0.62 |
| 2016-11-28 | fresh | us20007z80 | 11 | **yes** | no | no | 0.43 |
| 2017-09-29 | fresh | us2000ar20 | 4 | **yes** | no | no | 0.222 |
| 2017-10-26 | fresh | us2000brlf | 13 | **yes** | no | no | 0.282 |
| 2018-01-04 | fresh | us2000cjfy | 4 | no | no | **yes** | 0.0 |
| 2018-03-12 | fresh | us2000d3km | 4 | **yes** | no | no | 0.62 |
| 2018-09-22 | fresh | us1000gjaz | 13 | **yes** | no | no | 0.62 |
| 2018-11-06 | fresh | ak018fcnsk91 | 11 | no | no | **yes** | 0.0 |
| 2020-03-01 | fresh | us70008fi4 | 9 | **yes** | no | no | 0.454 |
| 2020-06-06 | fresh | us6000ah9t | 3 | **yes** | no | no | 0.586 |
| 2020-07-12 | fresh | us7000asvb | 9 | **yes** | no | no | 0.596 |
| 2021-01-27 | fresh | us6000dher | 10 | **yes** | no | no | 0.437 |
| 2021-01-31 | fresh | us6000dg77 | 11 | **yes** | no | no | 0.569 |
| 2021-02-22 | fresh | us7000dfk3 | 5 | **yes** | no | no | 0.451 |
| 2021-02-22 | fresh | us7000dflf | 5 | **yes** | no | no | 0.615 |
| 2021-03-10 | fresh | us7000dl6y | 10 | **yes** | no | **yes** | 0.53 |
| 2021-07-12 | fresh | ak0219neiszm | 9 | no | no | no | 0.0 |
| 2021-08-29 | fresh | us7000f93v | 4 | **yes** | no | no | 0.603 |
| 2022-02-27 | fresh | us6000h519 | 9 | **yes** | no | no | 0.449 |
| 2022-04-24 | fresh | us7000gymk | 10 | **yes** | no | no | 0.607 |
| 2022-11-28 | fresh | us7000ip0l | 5 | **yes** | no | no | 0.424 |
| 2022-12-22 | fresh | us7000j2yw | 11 | **yes** | no | no | 0.604 |
| 2023-04-07 | fresh | us6000k6mg | 4 | **yes** | no | no | 0.763 |
| 2023-04-07 | fresh | us7000jvl3 | 5 | **yes** | no | no | 0.783 |
| 2023-05-02 | fresh | us6000kd0n | 11 | **yes** | no | no | 0.29 |
| 2023-05-03 | fresh | us6000kdce | 11 | **yes** | no | no | 0.29 |
| 2023-07-06 | fresh | us7000kg30 | 10 | **yes** | no | no | 0.601 |
| 2023-12-15 | fresh | us6000m0xl | 9 | **yes** | no | no | 0.607 |
| 2023-12-17 | fresh | us7000lgwp | 10 | **yes** | no | no | 0.455 |
| 2024-07-15 | fresh | us6000n8tq | 4 | **yes** | no | no | 0.613 |
| 2024-07-15 | fresh | us6000nith | 10 | **yes** | no | no | 0.603 |
| 2024-07-31 | fresh | us7000n7n8 | 10 | no | no | no | 0.0 |
| 2025-04-09 | fresh | us7000pntq | 4 | **yes** | no | no | 0.527 |
| 2025-07-10 | fresh | us7000qdyl | 10 | **yes** | no | no | 0.454 |
| 2025-08-18 | fresh | us7000qx2g | 10 | **yes** | no | **yes** | 0.619 |
| 2025-09-03 | fresh | us7000qvw5 | 10 | **yes** | no | **yes** | 0.455 |
| 2025-11-21 | fresh | us6000rtdt | 10 | **yes** | no | no | 0.434 |
| 2026-04-10 | fresh | us6000sri7 | 10 | **yes** | no | no | 0.62 |
| 2026-04-28 | fresh | us6000sxwq | 10 | **yes** | no | no | 0.897 |
| 2026-07-06 | fresh | us7000sui3 | 10 | no | no | no | 0.0 |
| 2026-07-07 | fresh | us7000t1bu | 3 | no | no | no | 0.0 |
| 2026-09-08 | fresh | us6000txpi | 8 | no | no | no | 0.0 |
| 2026-09-30 | fresh | us6000u4j2 | 8 | **yes** | no | no | 0.345 |
