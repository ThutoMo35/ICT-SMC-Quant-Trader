# Preregistered ETH fixed-model CPCV result (2026-12-30)

Executed v0.3.19 commit `fd7f7b0575110b504cc5038a5d7cc470cff73a66`.

- [Frozen plan](2026-12-30-cpcv-eth-plan.json): SHA-256 `f36727eb38d38ddca4942d5c5750a76771d6d13d66527b5e3cda597c5e17416e`.
- Full sealed development receipt: SHA-256 `b645b9ae22136d94829eb554899a3434ae4740f2fe654ca6709d1842c853c2e3`.
- Development observation SHA-256: `959eae0799a923dfb0121c07a39b453c907a7c6404d30350bebd1f7047701e2b`.
- Official [Binance public USD-M source](https://github.com/binance/binance-public-data): 6,552 H1 candles, 819 funding events, 18 verified monthly checksums, January–September 2022. October–December not downloaded or examined (92/365 days, 25.2%).
- Fixed depth-3 random forest; six predeclared groups with eligible counts 113, 156, 148, 148, 149, 150. Fifteen purged two-group splits, 24h post-test embargo, all converged, all five alternative paths complete.
- 864 unique model observations per path, 4,320 correlated predictions across paths. These are historical OHLC proxy labels after 20bps and adverse funding, not real fills, independent trials or additional distinct trades.
- Environment: numpy 2.3.5, scikit-learn 1.8.0, scipy 1.17.0, threadpoolctl 3.6.0.

## Results

| Path | Scored | Log loss | Matched prior | Brier | Matched prior |
|---:|---:|---:|---:|---:|---:|
| 0 | 864 | 0.688592 | 0.687197 | 0.247718 | 0.247028 |
| 1 | 864 | 0.693633 | 0.686780 | 0.250031 | 0.246820 |
| 2 | 864 | 0.691310 | 0.687017 | 0.248950 | 0.246935 |
| 3 | 864 | 0.688569 | 0.687576 | 0.247650 | 0.247211 |
| 4 | 864 | 0.692510 | 0.687275 | 0.249608 | 0.247064 |

Median log loss 0.691310, range 0.688569–0.693633; median paired difference from prior +0.004293 (worse). Median Brier 0.248950, median paired difference +0.002015 (worse).
**0/5 paths beat their matched training prior on either score.** The earlier small XRP development improvement did not generalize to this separate ETH diagnostic. This is not a matched cross-asset comparison or a causal prospective forecast; the model may train on later observations in CPCV. No model or strategy is promoted and no final parameters are selected. No Sharpe, PBO, profitability or order authority is inferred.

## All 15 splits

| Split | Test groups | Training | Test | Purged | Log loss / prior | Brier / prior |
|---:|---|---:|---:|---:|---|---|
| 0 | [0, 1] | 590 | 269 | 5 | 0.674155 / 0.680403 | 0.240617 / 0.243640 |
| 1 | [0, 2] | 594 | 261 | 9 | 0.685676 / 0.681576 | 0.246219 / 0.244230 |
| 2 | [0, 3] | 595 | 261 | 8 | 0.682512 / 0.685188 | 0.244784 / 0.246031 |
| 3 | [0, 4] | 595 | 262 | 7 | 0.685362 / 0.682140 | 0.246170 / 0.244510 |
| 4 | [0, 5] | 596 | 263 | 5 | 0.677633 / 0.680740 | 0.242309 / 0.243811 |
| 5 | [1, 2] | 555 | 304 | 5 | 0.695404 / 0.685346 | 0.250740 / 0.246109 |
| 6 | [1, 3] | 550 | 304 | 10 | 0.708112 / 0.689813 | 0.257195 / 0.248329 |
| 7 | [1, 4] | 550 | 305 | 9 | 0.696286 / 0.685783 | 0.251465 / 0.246327 |
| 8 | [1, 5] | 551 | 306 | 7 | 0.679918 / 0.684055 | 0.243458 / 0.245466 |
| 9 | [2, 3] | 564 | 296 | 4 | 0.703413 / 0.695238 | 0.254740 / 0.251017 |
| 10 | [2, 4] | 559 | 297 | 8 | 0.698418 / 0.689959 | 0.252348 / 0.248402 |
| 11 | [2, 5] | 560 | 298 | 6 | 0.692970 / 0.687598 | 0.249707 / 0.247229 |
| 12 | [3, 4] | 563 | 297 | 4 | 0.696848 / 0.695968 | 0.251763 / 0.251378 |
| 13 | [3, 5] | 561 | 298 | 5 | 0.692162 / 0.692947 | 0.249524 / 0.249882 |
| 14 | [4, 5] | 565 | 299 | 0 | 0.689279 / 0.688008 | 0.248080 / 0.247434 |

## Prediction fingerprints

- Path 0: `ae8f93123a3ff05bbff376221c3cb15f420acb86dc11b10c17cf5a4adc969512`
- Path 1: `2cbdfc9c5ead448fb5de6259a4a42afb8cf7b697a95e7b78039df6cdec1b9a42`
- Path 2: `9be8865c1a7397e21d07d6b3b413218eef1f599597baab40741a0d2d2631c4f3`
- Path 3: `a137d39bd0f7df76dfc56283edeefa95d6f357a7327515015d349c448ea88b41`
- Path 4: `5ae1304a88816f02edc638201aeffed41d21cd79f86b16c43ab269b759fd5760`

## Verified source archives

- [ETHUSDT-1h-2022-01.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-01.zip) — SHA-256 `6d96a19efda6917a3912377ef8e1a5eadc8f1a273f91afa069ae70bd679301bc`
- [ETHUSDT-fundingRate-2022-01.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-01.zip) — SHA-256 `9f5bd01450b05a8c5e48cdc99fa147e85c82ecf7ee7919fa543a4e6039a2b98d`
- [ETHUSDT-1h-2022-02.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-02.zip) — SHA-256 `14f8e42d6d7696d2f622301612a8f4ba6623658732cc5840ef0582b2ee05598e`
- [ETHUSDT-fundingRate-2022-02.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-02.zip) — SHA-256 `9c35e30327ac8915cc1333415b7d5018425781c81918e349d26b734525fcdfe5`
- [ETHUSDT-1h-2022-03.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-03.zip) — SHA-256 `1b9fcc8ead1a066017e8c40617a78d1b9ee7b7fdad5f9d5353b04a59883274ce`
- [ETHUSDT-fundingRate-2022-03.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-03.zip) — SHA-256 `3de0714a2b2582029b32147815298b6e67e972e776ca3f68a4208823b4109404`
- [ETHUSDT-1h-2022-04.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-04.zip) — SHA-256 `45bc22bd8603876174adfd1f6273021eeaf76084629030a53cca40f379b8fb0b`
- [ETHUSDT-fundingRate-2022-04.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-04.zip) — SHA-256 `7c306ac8b6275a857b064916080e0b6ec502b25a4501c84c3fd2c0b077425de3`
- [ETHUSDT-1h-2022-05.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-05.zip) — SHA-256 `7adea64d8d82d2017c1b7c3fcc6848f685370b524e0a1512bb443980a487f4b8`
- [ETHUSDT-fundingRate-2022-05.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-05.zip) — SHA-256 `c458330243c9d8e048ffc7168c9e3c077c01bb82b1644097a4893fee34069b78`
- [ETHUSDT-1h-2022-06.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-06.zip) — SHA-256 `582aa0b2c72641cb5e93318a92beee0bbc93e968ccd10b0d89ea755a60f9fb62`
- [ETHUSDT-fundingRate-2022-06.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-06.zip) — SHA-256 `f6f3a69b656b91500b41501a230e663ccc3c1a65f46273595b00682d8f6fabb1`
- [ETHUSDT-1h-2022-07.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-07.zip) — SHA-256 `07781d1411a4b793ca5c4daaee70c9e2c1a3200fe12c954c39b3ad6c37badd42`
- [ETHUSDT-fundingRate-2022-07.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-07.zip) — SHA-256 `17826e5591af8660a7fed74d60e24eee77c822cf0d901dd8af355a10a36699aa`
- [ETHUSDT-1h-2022-08.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-08.zip) — SHA-256 `4182681e2b2fc23bbb348411ca8bdb41894609be1f94a0d9939616bf91cc9f25`
- [ETHUSDT-fundingRate-2022-08.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-08.zip) — SHA-256 `a2680549de5e087566f4d323b3a812c2b9863528c6bc49b0e551cb42c381bb4d`
- [ETHUSDT-1h-2022-09.zip](https://data.binance.vision/data/futures/um/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-2022-09.zip) — SHA-256 `75aa0182242ac65110a1dd1737a2062ee9815032d746a57d3191c44c15eacff2`
- [ETHUSDT-fundingRate-2022-09.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2022-09.zip) — SHA-256 `816e4de946d9f854cc457c86ca396b9cb49b46e80cf44941b59b9ad2124f2ef8`

## Source lineage

- Model-validation fingerprint: `f2e00d59b47e7bcf43302182be9e224f1ba3efe3eaad7f7f6739c4e1e4ab3057`
- combinatorial_model_validation.py: `2ee59d3f8dc1ef983efa3339bc8f289f341ed1f1f18e3466f5602c4b375d0f15`
- protected_horizon_validation.py: `93159ad937d8360d71be43158cd8c2ca619d4962b09365f5074d20c8936ef928`
- protected_meta_validation.py: `aca4707c21becf5d169b1aec5c0319f97a45f93120233d91bfd54dadf1754e71`
- protected_horizon.py: `6ff81693f4c04047be87bf14e5b970f7d186a6177fd49c7dcc482240a12cd830`
- scanner.py: `59d873dadce4fce84df509e770e9e1a80ef55bbe740da2875cccf4cf772eee5c`
- contracts.py: `a4b365a7fd151bff697676d66aacff041c5683ca335e304eed8eb4d9c084cf05`
- data_pipeline.py: `dc2c572f115cef2c4cf23c2db8ad755dec488c0d0740d999836afd0384c9357e`
- historical_data.py: `c9025ef15881a7affc03d89b7da3978700c220000b24f8609a28d3bb848c42ef`
