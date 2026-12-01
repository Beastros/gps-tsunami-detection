# Validation study results

Generated 2026-12-01T17:55 UTC by `studies/run_study.py`. Live pipeline code, detection parameters frozen 2025-04-22. Truth = the scorer's tide gauges (Hilo, Midway, Wake, Pago Pago).

## Headline

| | Result |
|---|---|
| Backtest events (M≥7.0, 2016–Apr 2026, live filters) | 42 (42 with ≥2 GPS stations) |
| Tsunamis detected (TEC) | 17/22 (77%) |
| False alarms on quakes without a tsunami | 18/20 (90%) |
| False alarms on quiet control days | 38/41 (93%) |
| Confidence ≥ 0.35: tsunamis | 16/22 (73%) |
| Confidence ≥ 0.35: false alarms (non-tsunami + control) | 48/61 (79%) |
| Median lead time vs first gauge (detections) | -340 min |

Lead time assumes the GPS data had been available as it was recorded; with daily files the pipeline only confirms the next day (see the hourly near-real-time mode).

## Detector v5 (pair coincidence) vs v6 (epicentre moveout + permutation test)

| | v5 | v6 |
|---|---|---|
| Tsunamis detected | 17/22 (77%) | 0/22 (0%) |
| False alarms, quakes without tsunami | 18/20 (90%) | 0/20 (0%) |
| False alarms, control days | 38/41 (93%) | 3/41 (7%) |
| False alarms, fresh control days (unseen) | 37/43 (86%) | 0/43 (0%) |

## Backtest events

| Date | Event | Mw | Stations | Gauge tsunami | v5 TEC | v6 (stations, p) | Pair | Speed m/s | Confidence | Outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| 2016-04-28 | 3 km NW of Norsup, Vanuatu | 7 | 13 | no | yes | no (3, 0.0547) | kokb-auck | 207.2 | 0.62 | FALSE_POSITIVE |
| 2016-12-08 | 69 km WSW of Kirakira, Solomon Islands | 7.8 | 12 | no | yes | no (0, –) | hnlc-guam | 239.9 | 0.43 | FALSE_POSITIVE |
| 2016-12-25 | 41 km SW of Quellón, Chile | 7.6 | 4 | no | yes | no (0, –) | kokb-auck | 238.0 | 0.454 | FALSE_POSITIVE |
| 2017-09-19 | 1 km S of Matzaco, Mexico | 7.1 | 4 | no | yes | no (3, 0.0746) | kokb-auck | 156.9 | 0.222 | FALSE_POSITIVE |
| 2017-11-19 | 85 km ENE of Tadine, New Caledonia | 7 | 12 | no | yes | no (2, –) | kokb-auck | 168.2 | 0.282 | FALSE_POSITIVE |
| 2018-01-14 | 37 km W of Atiquipa, Peru | 7.1 | 4 | yes | no | no (0, –) |  |  | 0.0 | FALSE_NEGATIVE |
| 2018-02-16 | 4 km S of Pinotepa de Don Luis, Mexico | 7.2 | 4 | no | yes | no (0, –) | kokb-auck | 192.9 | 0.62 | FALSE_POSITIVE |
| 2018-08-29 | 238 km ESE of Tadine, New Caledonia | 7.1 | 13 | yes | yes | no (0, –) | kokb-auck | 236.7 | 0.948 | TRUE_POSITIVE |
| 2018-11-30 | 1 km SE of Point MacKenzie, Alaska | 7.1 | 11 | yes | no | no (0, –) |  |  | 0.0 | FALSE_NEGATIVE |
| 2018-12-05 | 166 km ESE of Tadine, New Caledonia | 7.5 | 12 | yes | yes | no (0, –) | mkea-auck | 205.0 | 0.275 | TRUE_POSITIVE |
| 2019-06-15 | Kermadec Islands, New Zealand | 7.3 | 5 | no | yes | no (2, –) | auck-thti | 336.6 | 0.454 | FALSE_POSITIVE |
| 2020-03-25 | 221 km SSE of Severo-Kuril’sk, Russia | 7.5 | 10 | yes | no | no (0, –) |  |  | 0.248 | FALSE_NEGATIVE |
| 2020-06-23 | 9 km SE of Santa María Xadani, Mexico | 7.4 | 3 | no | yes | no (2, –) | mkea-auck | 217.1 | 0.586 | FALSE_POSITIVE |
| 2020-07-22 | 2020 Perryville, Alaska Earthquake | 7.8 | 9 | yes | yes | no (0, –) | mkea-guam | 279.9 | 0.596 | TRUE_POSITIVE |
| 2021-02-10 | southeast of the Loyalty Islands | 7.7 | 11 | no | yes | no (0, –) | guam-auck | 183.0 | 0.569 | FALSE_POSITIVE |
| 2021-02-13 | 73 km ENE of Namie, Japan | 7.1 | 10 | no | yes | no (0, –) | hnlc-guam | 171.9 | 0.437 | FALSE_POSITIVE |
| 2021-03-04 | Kermadec Islands, New Zealand | 7.4 | 5 | yes | yes | no (0, –) | auck-thtg | 273.8 | 0.451 | TRUE_POSITIVE |
| 2021-03-04 | 2021 Kermadec Islands, New Zealand Earth | 8.1 | 5 | yes | yes | no (3, 0.0299) | auck-thtg | 263.4 | 0.615 | TRUE_POSITIVE |
| 2021-03-20 | 30 km E of Ishinomaki, Japan | 7 | 8 | no | yes | no (0, –) | mkea-guam | 254.8 | 0.778 | FALSE_POSITIVE |
| 2021-07-29 | 2021 Chignik, Alaska Earthquake | 8.2 | 10 | yes | no | no (0, –) |  |  | 0.45 | FALSE_NEGATIVE |
| 2021-09-08 | Acapulco, Mexico | 7 | 4 | no | no | no (0, –) |  |  | 0.0 | TRUE_NEGATIVE |
| 2022-03-16 | 57 km ENE of Namie, Japan | 7.3 | 9 | no | yes | no (0, –) | hnlc-aira | 229.7 | 0.449 | FALSE_POSITIVE |
| 2022-03-31 | southeast of the Loyalty Islands | 7 | 10 | yes | yes | no (2, –) | hnlc-guam | 182.5 | 0.607 | TRUE_POSITIVE |
| 2022-11-11 | 205 km ESE of Neiafu, Tonga | 7.3 | 5 | yes | yes | no (0, –) | kokb-thtg | 251.0 | 0.424 | TRUE_POSITIVE |
| 2023-01-08 | 23 km WNW of Port-Olry, Vanuatu | 7 | 11 | yes | yes | no (0, –) | guam-auck | 163.8 | 0.604 | TRUE_POSITIVE |
| 2023-04-24 | Kermadec Islands, New Zealand | 7.1 | 5 | no | yes | no (3, 0.0796) | auck-thtg | 151.6 | 0.435 | FALSE_POSITIVE |
| 2023-04-24 | 171 km SSE of Teluk Dalam, Indonesia | 7.1 | 5 | no | no | no (0, –) |  |  | 0.248 | CORRECT_ABSTENTION_NO_ANCHOR |
| 2023-05-19 | southeast of the Loyalty Islands | 7.7 | 11 | yes | yes | no (0, –) | kokb-guam | 254.3 | 0.29 | TRUE_POSITIVE |
| 2023-05-20 | southeast of the Loyalty Islands | 7.1 | 11 | no | yes | no (3, 0.0398) | kokb-auck | 277.0 | 0.29 | FALSE_POSITIVE |
| 2023-07-16 | 2023 Sand Point, Alaska Earthquake | 7.2 | 10 | yes | no | no (0, –) |  |  | 0.248 | TRUE_NEGATIVE |
| 2023-12-07 | 118 km S of Isangel, Vanuatu | 7.1 | 10 | no | yes | no (0, –) | mkea-auck | 161.3 | 0.455 | FALSE_POSITIVE |
| 2024-01-01 | 2024 Noto Peninsula, Japan Earthquake | 7.5 | 9 | yes | yes | no (2, –) | guam-aira | 266.7 | 0.607 | TRUE_POSITIVE |
| 2024-06-28 | 10 km WSW of Atiquipa, Peru | 7.2 | 4 | yes | yes | no (2, –) | mkea-auck | 225.0 | 1.0 | TRUE_POSITIVE |
| 2024-08-08 | 2024 Hyuganada Sea, Japan Earthquake | 7.1 | 10 | no | yes | no (2, –) | guam-usud | 284.7 | 0.603 | FALSE_POSITIVE |
| 2024-08-17 | 102 km E of Petropavlovsk-Kamchatsky, Ru | 7 | 10 | no | yes | no (0, –) | hnlc-guam | 252.8 | 0.619 | FALSE_POSITIVE |
| 2025-03-30 | 61 km SSE of Pangai, Tonga | 7 | 4 | no | yes | no (0, –) | kokb-thtg | 203.1 | 0.527 | FALSE_POSITIVE |
| 2025-07-20 | 2025 Eastern Kamchatka, Russia Earthquak | 7.4 | 10 | yes | yes | no (0, –) | hnlc-guam | 227.3 | 0.454 | TRUE_POSITIVE |
| 2025-07-29 | 2025 Kamchatka Peninsula, Russia Earthqu | 8.8 | 10 | yes | yes | no (0, –) | kokb-guam | 214.4 | 0.901 | TRUE_POSITIVE |
| 2025-09-13 | 105 km E of Petropavlovsk-Kamchatsky, Ru | 7.4 | 10 | yes | yes | no (0, –) | kokb-guam | 239.0 | 0.455 | TRUE_POSITIVE |
| 2025-09-18 | 140 km E of Petropavlovsk-Kamchatsky, Ru | 7.8 | 10 | yes | yes | no (0, –) | hnlc-guam | 156.4 | 1.0 | TRUE_POSITIVE |
| 2025-12-08 | 2025 Aomori Prefecture, Japan Earthquake | 7.6 | 10 | yes | yes | no (0, –) | guam-usud | 265.3 | 0.434 | TRUE_POSITIVE |
| 2026-04-20 | 102 km ENE of Miyako, Japan | 7.4 | 10 | yes | yes | no (2, –) | guam-aira | 312.7 | 0.62 | TRUE_POSITIVE |

## Control days (no earthquake ≥ M6.0 within ±2 days; any detection is a false alarm)

| Date | Set | Geometry of | Stations | v5 TEC | v6 | Pair | Confidence |
|---|---|---|---|---|---|---|---|
| 2016-05-05 | first | us10005c88 | 13 | **yes** | **yes** | hnlc-auck | 0.62 |
| 2016-11-17 | first | us20007z80 | 11 | **yes** | no | guam-auck | 0.43 |
| 2017-09-12 | first | us2000ar20 | 4 | **yes** | no | mkea-auck | 0.222 |
| 2018-01-07 | first | us2000cjfy | 4 | **yes** | no | mkea-auck | 0.454 |
| 2018-08-08 | first | us1000gjaz | 13 | **yes** | no | hnlc-guam | 0.62 |
| 2018-11-28 | first | us1000i2gt | 12 | **yes** | no | guam-auck | 0.602 |
| 2018-12-07 | first | ak018fcnsk91 | 11 | **yes** | no | hnlc-guam | 0.224 |
| 2019-06-08 | first | us6000417i | 5 | **yes** | **yes** | kokb-thtg | 0.782 |
| 2020-03-11 | first | us70008fi4 | 10 | **yes** | no | kokb-guam | 0.454 |
| 2020-06-30 | first | us6000ah9t | 3 | **yes** | no | mkea-auck | 0.586 |
| 2020-07-01 | first | us7000asvb | 9 | **yes** | no | kokb-guam | 0.596 |
| 2021-01-27 | first | us6000dg77 | 11 | **yes** | no | hnlc-auck | 0.569 |
| 2021-01-30 | first | us6000dher | 10 | **yes** | no | kokb-tskb | 0.437 |
| 2021-02-25 | first | us7000dfk3 | 5 | **yes** | **yes** | mkea-thtg | 0.779 |
| 2021-02-25 | first | us7000dflf | 5 | **yes** | no | mkea-thtg | 0.943 |
| 2021-02-27 | first | us7000dl6y | 9 | **yes** | no | guam-usud | 0.45 |
| 2021-07-15 | first | ak0219neiszm | 9 | **yes** | no | kokb-guam | 0.454 |
| 2022-03-09 | first | us6000h519 | 10 | **yes** | no | guam-aira | 0.449 |
| 2022-03-10 | first | us7000gymk | 11 | **yes** | no | guam-auck | 0.607 |
| 2022-10-28 | first | us7000ip0l | 5 | **yes** | no | mkea-auck | 0.424 |
| 2023-01-01 | first | us7000j2yw | 11 | **yes** | no | kokb-auck | 0.931 |
| 2023-04-10 | first | us6000k6mg | 4 | **yes** | no | mkea-thtg | 0.435 |
| 2023-04-10 | first | us7000jvl3 | 5 | **yes** | no | guam-pimo | 0.455 |
| 2023-05-13 | first | us6000kdce | 11 | **yes** | no | kokb-guam | 0.29 |
| 2023-06-02 | first | us6000kd0n | 10 | **yes** | no | kokb-auck | 0.24 |
| 2023-07-30 | first | us7000kg30 | 10 | **yes** | no | mkea-guam | 0.601 |
| 2023-11-30 | first | us7000lgwp | 10 | **yes** | no | mkea-auck | 0.455 |
| 2023-12-25 | first | us6000m0xl | 9 | **yes** | no | guam-aira | 0.607 |
| 2024-06-07 | first | us6000n8tq | 4 | no | no |  | 0.0 |
| 2024-07-25 | first | us6000nith | 10 | **yes** | no | guam-aira | 0.603 |
| 2025-03-16 | first | us7000pntq | 4 | **yes** | no | kokb-thtg | 0.855 |
| 2025-09-04 | first | us7000qx2g | 10 | **yes** | no | hnlc-guam | 0.619 |
| 2025-09-06 | first | us7000qvw5 | 10 | **yes** | no | mkea-guam | 0.455 |
| 2025-12-01 | first | us6000rtdt | 10 | **yes** | no | mkea-tskb | 0.434 |
| 2026-04-13 | first | us6000sri7 | 10 | **yes** | no | guam-aira | 0.62 |
| 2026-05-01 | first | us6000sxwq | 10 | **yes** | no | guam-aira | 0.448 |
| 2026-06-03 | first | us6000t7zq | 10 | **yes** | no | mkea-guam | 0.438 |
| 2026-06-12 | first | us7000sui3 | 10 | **yes** | no | hnlc-guam | 0.345 |
| 2026-07-31 | first | us7000t1bu | 2 | no | no |  | 0.0 |
| 2026-10-02 | first | us6000txpi | 8 | no | no |  | 0.0 |
| 2026-10-03 | first | us6000u4j2 | 8 | **yes** | no | mkea-guam | 0.425 |
| 2016-05-08 | fresh | us10005c88 | 13 | **yes** | no | hnlc-auck | 0.62 |
| 2016-11-28 | fresh | us20007z80 | 11 | **yes** | no | kokb-guam | 0.43 |
| 2017-09-29 | fresh | us2000ar20 | 4 | **yes** | no | kokb-auck | 0.222 |
| 2017-10-26 | fresh | us2000brlf | 13 | **yes** | no | guam-auck | 0.282 |
| 2018-01-04 | fresh | us2000cjfy | 4 | no | no |  | 0.0 |
| 2018-03-12 | fresh | us2000d3km | 4 | **yes** | no | mkea-auck | 0.62 |
| 2018-09-22 | fresh | us1000gjaz | 13 | **yes** | no | guam-auck | 0.62 |
| 2018-11-06 | fresh | ak018fcnsk91 | 11 | no | no |  | 0.0 |
| 2020-03-01 | fresh | us70008fi4 | 9 | **yes** | no | mkea-guam | 0.454 |
| 2020-06-06 | fresh | us6000ah9t | 3 | **yes** | no | mkea-auck | 0.586 |
| 2020-07-12 | fresh | us7000asvb | 9 | **yes** | no | kokb-guam | 0.596 |
| 2021-01-27 | fresh | us6000dher | 10 | **yes** | no | hnlc-tskb | 0.437 |
| 2021-01-31 | fresh | us6000dg77 | 11 | **yes** | no | guam-auck | 0.569 |
| 2021-02-22 | fresh | us7000dfk3 | 5 | **yes** | no | kokb-thtg | 0.451 |
| 2021-02-22 | fresh | us7000dflf | 5 | **yes** | no | kokb-thtg | 0.615 |
| 2021-03-10 | fresh | us7000dl6y | 10 | **yes** | no | mkea-usud | 0.53 |
| 2021-07-12 | fresh | ak0219neiszm | 9 | no | no |  | 0.0 |
| 2021-08-29 | fresh | us7000f93v | 4 | **yes** | no | mkea-auck | 0.603 |
| 2022-02-27 | fresh | us6000h519 | 9 | **yes** | no | guam-aira | 0.449 |
| 2022-04-24 | fresh | us7000gymk | 10 | **yes** | no | hnlc-guam | 0.607 |
| 2022-11-28 | fresh | us7000ip0l | 5 | **yes** | no | kokb-auck | 0.424 |
| 2022-12-22 | fresh | us7000j2yw | 11 | **yes** | no | guam-auck | 0.604 |
| 2023-04-07 | fresh | us6000k6mg | 4 | **yes** | no | mkea-thtg | 0.763 |
| 2023-04-07 | fresh | us7000jvl3 | 5 | **yes** | no | guam-pimo | 0.783 |
| 2023-05-02 | fresh | us6000kd0n | 11 | **yes** | no | mkea-guam | 0.29 |
| 2023-05-03 | fresh | us6000kdce | 11 | **yes** | no | mkea-guam | 0.29 |
| 2023-07-06 | fresh | us7000kg30 | 10 | **yes** | no | mkea-guam | 0.601 |
| 2023-12-15 | fresh | us6000m0xl | 9 | **yes** | no | guam-usud | 0.607 |
| 2023-12-17 | fresh | us7000lgwp | 10 | **yes** | no | mkea-auck | 0.455 |
| 2024-07-15 | fresh | us6000n8tq | 4 | **yes** | no | kokb-auck | 0.613 |
| 2024-07-15 | fresh | us6000nith | 10 | **yes** | no | mkea-usud | 0.603 |
| 2024-07-31 | fresh | us7000n7n8 | 10 | **yes** | no | hnlc-guam | 0.619 |
| 2025-04-09 | fresh | us7000pntq | 4 | **yes** | no | kokb-thti | 0.527 |
| 2025-07-10 | fresh | us7000qdyl | 10 | **yes** | no | kokb-guam | 0.454 |
| 2025-08-18 | fresh | us7000qx2g | 10 | **yes** | no | kokb-guam | 0.619 |
| 2025-09-03 | fresh | us7000qvw5 | 10 | **yes** | no | hnlc-guam | 0.455 |
| 2025-11-21 | fresh | us6000rtdt | 10 | **yes** | no | kokb-usud | 0.434 |
| 2026-04-10 | fresh | us6000sri7 | 10 | **yes** | no | guam-aira | 0.62 |
| 2026-04-28 | fresh | us6000sxwq | 10 | **yes** | no | guam-aira | 0.897 |
| 2026-07-06 | fresh | us7000sui3 | 10 | no | no |  | 0.0 |
| 2026-07-07 | fresh | us7000t1bu | 3 | no | no |  | 0.0 |
| 2026-09-08 | fresh | us6000txpi | 8 | no | no |  | 0.0 |
| 2026-09-30 | fresh | us6000u4j2 | 8 | **yes** | no | mkea-guam | 0.345 |
