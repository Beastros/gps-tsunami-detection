# Validation study results

Generated 2026-12-01T05:58 UTC by `studies/run_study.py`. Live pipeline code, detection parameters frozen 2025-04-22. Truth = the scorer's tide gauges (Hilo, Midway, Wake, Pago Pago).

## Headline

| | Result |
|---|---|
| Backtest events (M≥7.0, 2016–Apr 2026, live filters) | 42 (42 with ≥2 GPS stations) |
| Tsunamis detected (TEC) | 14/22 (64%) |
| False alarms on quakes without a tsunami | 10/20 (50%) |
| False alarms on quiet control days | 25/41 (61%) |
| Confidence ≥ 0.35: tsunamis | 15/22 (68%) |
| Confidence ≥ 0.35: false alarms (non-tsunami + control) | 32/61 (52%) |
| Median lead time vs first gauge (detections) | -25 min |

Lead time assumes the GPS data had been available as it was recorded; with daily files the pipeline only confirms the next day (see the hourly near-real-time mode).

## Backtest events

| Date | Event | Mw | Stations | Gauge tsunami | TEC | Pair | Speed m/s | Confidence | Outcome |
|---|---|---|---|---|---|---|---|---|---|
| 2016-04-28 | 3 km NW of Norsup, Vanuatu | 7 | 13 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2016-12-08 | 69 km WSW of Kirakira, Solomon Islands | 7.8 | 12 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2016-12-25 | 41 km SW of Quellón, Chile | 7.6 | 4 | no | yes | kokb-auck | 238.0 | 0.454 | FALSE_POSITIVE |
| 2017-09-19 | 1 km S of Matzaco, Mexico | 7.1 | 4 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2017-11-19 | 85 km ENE of Tadine, New Caledonia | 7 | 12 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2018-01-14 | 37 km W of Atiquipa, Peru | 7.1 | 4 | yes | no |  |  | 0.0 | FALSE_NEGATIVE |
| 2018-02-16 | 4 km S of Pinotepa de Don Luis, Mexico | 7.2 | 4 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2018-08-29 | 238 km ESE of Tadine, New Caledonia | 7.1 | 13 | yes | yes | kokb-auck | 236.7 | 0.948 | TRUE_POSITIVE |
| 2018-11-30 | 1 km SE of Point MacKenzie, Alaska | 7.1 | 11 | yes | no |  |  | 0.0 | FALSE_NEGATIVE |
| 2018-12-05 | 166 km ESE of Tadine, New Caledonia | 7.5 | 12 | yes | yes | mkea-auck | 205.0 | 0.275 | TRUE_POSITIVE |
| 2019-06-15 | Kermadec Islands, New Zealand | 7.3 | 5 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2020-03-25 | 221 km SSE of Severo-Kuril’sk, Russia | 7.5 | 10 | yes | no |  |  | 0.248 | FALSE_NEGATIVE |
| 2020-06-23 | 9 km SE of Santa María Xadani, Mexico | 7.4 | 3 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2020-07-22 | 2020 Perryville, Alaska Earthquake | 7.8 | 9 | yes | yes | mkea-guam | 279.9 | 0.596 | TRUE_POSITIVE |
| 2021-02-10 | southeast of the Loyalty Islands | 7.7 | 11 | no | yes | guam-auck | 186.5 | 0.569 | FALSE_POSITIVE |
| 2021-02-13 | 73 km ENE of Namie, Japan | 7.1 | 10 | no | yes | hnlc-guam | 306.0 | 0.437 | FALSE_POSITIVE |
| 2021-03-04 | Kermadec Islands, New Zealand | 7.4 | 5 | yes | yes | auck-thti | 320.6 | 0.451 | TRUE_POSITIVE |
| 2021-03-04 | 2021 Kermadec Islands, New Zealand Earth | 8.1 | 5 | yes | yes | auck-thti | 308.5 | 0.615 | TRUE_POSITIVE |
| 2021-03-20 | 30 km E of Ishinomaki, Japan | 7 | 8 | no | yes | mkea-guam | 214.4 | 0.778 | FALSE_POSITIVE |
| 2021-07-29 | 2021 Chignik, Alaska Earthquake | 8.2 | 10 | yes | no |  |  | 0.45 | FALSE_NEGATIVE |
| 2021-09-08 | Acapulco, Mexico | 7 | 4 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2022-03-16 | 57 km ENE of Namie, Japan | 7.3 | 9 | no | yes | hnlc-guam | 242.3 | 0.399 | FALSE_POSITIVE |
| 2022-03-31 | southeast of the Loyalty Islands | 7 | 10 | yes | yes | guam-auck | 194.2 | 0.607 | TRUE_POSITIVE |
| 2022-11-11 | 205 km ESE of Neiafu, Tonga | 7.3 | 5 | yes | yes | kokb-thtg | 228.2 | 0.354 | TRUE_POSITIVE |
| 2023-01-08 | 23 km WNW of Port-Olry, Vanuatu | 7 | 11 | yes | yes | guam-auck | 238.0 | 0.604 | TRUE_POSITIVE |
| 2023-04-24 | Kermadec Islands, New Zealand | 7.1 | 5 | no | yes | auck-thtg | 151.6 | 0.435 | FALSE_POSITIVE |
| 2023-04-24 | 171 km SSE of Teluk Dalam, Indonesia | 7.1 | 5 | no | no |  |  | 0.248 | CORRECT_ABSTENTION_NO_ANCHOR |
| 2023-05-19 | southeast of the Loyalty Islands | 7.7 | 11 | yes | yes | kokb-guam | 254.3 | 0.29 | TRUE_POSITIVE |
| 2023-05-20 | southeast of the Loyalty Islands | 7.1 | 11 | no | yes | kokb-auck | 277.0 | 0.29 | FALSE_POSITIVE |
| 2023-07-16 | 2023 Sand Point, Alaska Earthquake | 7.2 | 10 | yes | no |  |  | 0.248 | TRUE_NEGATIVE |
| 2023-12-07 | 118 km S of Isangel, Vanuatu | 7.1 | 10 | no | yes | guam-auck | 286.2 | 0.455 | FALSE_POSITIVE |
| 2024-01-01 | 2024 Noto Peninsula, Japan Earthquake | 7.5 | 9 | yes | yes | guam-aira | 266.7 | 0.607 | TRUE_POSITIVE |
| 2024-06-28 | 10 km WSW of Atiquipa, Peru | 7.2 | 4 | yes | yes | mkea-auck | 225.0 | 1.0 | TRUE_POSITIVE |
| 2024-08-08 | 2024 Hyuganada Sea, Japan Earthquake | 7.1 | 10 | no | yes | guam-usud | 284.7 | 0.603 | FALSE_POSITIVE |
| 2024-08-17 | 102 km E of Petropavlovsk-Kamchatsky, Ru | 7 | 10 | no | yes | hnlc-guam | 180.5 | 0.499 | FALSE_POSITIVE |
| 2025-03-30 | 61 km SSE of Pangai, Tonga | 7 | 4 | no | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2025-07-20 | 2025 Eastern Kamchatka, Russia Earthquak | 7.4 | 10 | yes | yes | kokb-guam | 276.4 | 0.454 | TRUE_POSITIVE |
| 2025-07-29 | 2025 Kamchatka Peninsula, Russia Earthqu | 8.8 | 10 | yes | no |  |  | 0.45 | FALSE_NEGATIVE |
| 2025-09-13 | 105 km E of Petropavlovsk-Kamchatsky, Ru | 7.4 | 10 | yes | yes | kokb-guam | 239.0 | 0.455 | TRUE_POSITIVE |
| 2025-09-18 | 140 km E of Petropavlovsk-Kamchatsky, Ru | 7.8 | 10 | yes | no |  |  | 0.45 | FALSE_NEGATIVE |
| 2025-12-08 | 2025 Aomori Prefecture, Japan Earthquake | 7.6 | 10 | yes | no |  |  | 0.0 | TRUE_NEGATIVE |
| 2026-04-20 | 102 km ENE of Miyako, Japan | 7.4 | 10 | yes | yes | guam-aira | 312.7 | 0.62 | TRUE_POSITIVE |

## Control days (no earthquake ≥ M6.0 within ±2 days; any detection is a false alarm)

| Date | Geometry of | Stations | TEC | Pair | Confidence |
|---|---|---|---|---|---|
| 2016-05-05 | us10005c88 | 13 | no |  | 0.0 |
| 2016-11-17 | us20007z80 | 11 | no |  | 0.0 |
| 2017-09-12 | us2000ar20 | 4 | no |  | 0.0 |
| 2018-01-07 | us2000cjfy | 4 | **yes** | mkea-auck | 0.454 |
| 2018-08-08 | us1000gjaz | 13 | **yes** | hnlc-guam | 0.62 |
| 2018-11-28 | us1000i2gt | 12 | **yes** | guam-auck | 0.602 |
| 2018-12-07 | ak018fcnsk91 | 11 | no |  | 0.0 |
| 2019-06-08 | us6000417i | 5 | no |  | 0.248 |
| 2020-03-11 | us70008fi4 | 9 | **yes** | kokb-guam | 0.454 |
| 2020-06-30 | us6000ah9t | 3 | no |  | 0.0 |
| 2020-07-01 | us7000asvb | 9 | no |  | 0.0 |
| 2021-01-27 | us6000dg77 | 11 | **yes** | hnlc-auck | 0.569 |
| 2021-01-30 | us6000dher | 10 | **yes** | guam-usud | 0.437 |
| 2021-02-25 | us7000dfk3 | 5 | **yes** | auck-thtg | 0.779 |
| 2021-02-25 | us7000dflf | 5 | **yes** | mkea-thti | 0.943 |
| 2021-02-27 | us7000dl6y | 9 | **yes** | hnlc-guam | 0.4 |
| 2021-07-15 | ak0219neiszm | 9 | **yes** | kokb-guam | 0.454 |
| 2022-03-09 | us6000h519 | 10 | **yes** | hnlc-guam | 0.449 |
| 2022-03-10 | us7000gymk | 11 | **yes** | guam-auck | 0.607 |
| 2022-10-28 | us7000ip0l | 5 | **yes** | mkea-auck | 0.424 |
| 2023-01-01 | us7000j2yw | 11 | **yes** | kokb-auck | 0.931 |
| 2023-04-10 | us6000k6mg | 4 | **yes** | mkea-thtg | 0.435 |
| 2023-04-10 | us7000jvl3 | 5 | no |  | 0.0 |
| 2023-05-13 | us6000kdce | 11 | **yes** | kokb-guam | 0.29 |
| 2023-06-02 | us6000kd0n | 10 | no |  | 0.0 |
| 2023-07-30 | us7000kg30 | 10 | **yes** | mkea-guam | 0.601 |
| 2023-11-30 | us7000lgwp | 10 | **yes** | guam-auck | 0.455 |
| 2023-12-25 | us6000m0xl | 9 | **yes** | guam-aira | 0.607 |
| 2024-06-07 | us6000n8tq | 4 | no |  | 0.0 |
| 2024-07-25 | us6000nith | 10 | **yes** | guam-aira | 0.603 |
| 2025-03-16 | us7000pntq | 4 | no |  | 0.248 |
| 2025-09-04 | us7000qx2g | 10 | no |  | 0.0 |
| 2025-09-06 | us7000qvw5 | 10 | **yes** | mkea-guam | 0.455 |
| 2025-12-01 | us6000rtdt | 10 | no |  | 0.0 |
| 2026-04-13 | us6000sri7 | 10 | **yes** | guam-aira | 0.62 |
| 2026-05-01 | us6000sxwq | 10 | **yes** | guam-aira | 0.398 |
| 2026-06-03 | us6000t7zq | 10 | no |  | 0.0 |
| 2026-06-12 | us7000sui3 | 10 | **yes** | hnlc-guam | 0.345 |
| 2026-07-31 | us7000t1bu | 2 | no |  | 0.0 |
| 2026-10-02 | us6000txpi | 8 | no |  | 0.0 |
| 2026-10-03 | us6000u4j2 | 8 | **yes** | mkea-guam | 0.425 |
