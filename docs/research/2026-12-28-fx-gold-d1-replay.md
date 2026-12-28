# FX and gold D1 exploratory replay
Source manifest data/research_sources/forex_gold_candidates_2026-12-27.json. All eight raw CSVs fetched from listed GitHub repositories; blob SHAs matched manifest. 24980 rows passed positive finite OHLC, bounds and increasing parseable date checks. No redistribution of raw data; manifest training_allowed=false remains unchanged. Exploratory parameter search only, not approved production training. Price scale/timezone and missing sessions not independently verified. 7 series end 2022-03-04, NZDUSD ends 2025-07-11. Windows anchored to each source end, not current date. 70/30 chronological split, boundary purge, 32-term causal fractional log close filter, alpha 0/.15/.4/1, lookback 4/12/24, trend/reversion, next open entry and fourth bar close exit, stride four, 6 bps round trip. 24 configurations per distinct window; 17 distinct windows (408 evaluations); repeated 100-year requests for seven series collapse to same available history and are not independent. ROI exp(sum net signed log returns)-1, exit-only drawdown, log-return profit factor. Independent challenger, not repository scanner.

| Asset | 1y ROI | 1y n | long ROI | long n | wins | PF | DD | alpha | lookback | mode | train net bps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| EURUSD |1.4737%|19|-15.3144%|179|87|.757|21.4135%|0|12|reversion|.2589|
| GBPUSD |-.8898%|19|-3.7599%|179|91|.952|13.9267%|.4|24|reversion|3.6200|
| USDJPY |-4.8087%|19|4.6920%|179|85|1.090|5.8174%|.15|4|reversion|-1.2077|
| USDCHF |-8.5585%|19|5.0722%|179|88|1.089|12.2858%|.15|24|reversion|9.9401|
| AUDUSD |4.6578%|19|-31.8711%|179|80|.633|34.6122%|0|12|reversion|6.0982|
| USDCAD |1.0116%|19|-16.0996%|179|79|.727|17.8391%|0|4|reversion|.0478|
| NZDUSD |13.8849%|19|-32.3764%|194|84|.666|36.0241%|1|4|trend|6.9580|
| XAUUSD |-.3372%|18|-42.0763%|179|84|.670|51.1739%|0|4|trend|14.5207|
Long windows ~9.25 years except NZDUSD 10 years. NZDUSD maximum history 1994-02-01 to 2025-07-11, 8180 rows, 612 test trades, 306 wins, ROI -21.6557%, DD 41.3330%, PF .9231, alpha .4 lookback 12 trend, train .5610 bps. No 100-year coverage. 151 short +1447 long +612 distinct extended =2210 held-out evaluations, overlapping windows not independent. No intraday or HFT executed. No raw data persistence, full scanner, dynamic exits, swap, bid/ask or actual sizing. Reject promotion; investigate cost-aware abstention, regime filters and independent validation. No live orders or changes to frozen protocol.
