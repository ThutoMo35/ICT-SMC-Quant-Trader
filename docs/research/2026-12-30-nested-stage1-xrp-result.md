# Preregistered XRP nested model diagnostic (2026-12-30)

Executed against v0.3.15 commit `39229beff884aa45d3cfbb2257f8121b4a76315f`.

- Plan: [frozen XRP plan](2026-12-30-nested-stage1-xrp-plan.json). SHA-256: `f00a6304b7ef8184edf49086bcbd8801aad438cbbab104bd1535300b3e9eb8cf`.
- Receipt SHA-256: `7e04fe845757707c6f4b38e9fe00a5bf04c1bb729211f858adac8f31b02eeae8` (full receipt retained in the validation store).
- OOF prediction SHA-256: `cea45cdedaacdd52585b9e0dbf995cfd74185ce15ad422a0994c91a79928dc43`.
- Development observation SHA-256: `cb5a0d33892728e99ce9a72d8a72ae975f2582cddf8f5423195a8d00907b9ed8`.
- Official [Binance public USD-M archives](https://github.com/binance/binance-public-data), XRPUSDT H1, 2020-02-01 through 2020-10-31 UTC: 6,576 hourly candles, 822 funding events, 18 matching archive checksums.
- 24-hour purged chronological embargo; three inner and three outer windows; two fixed trials per family. Locked original thresholds; monthly holdout November–December (61/335 days, 18.21%) not downloaded or opened.
- Labels: historical protected scanner OHLC proxy, net-positive after 20bps cost and adverse funding. These are not actual broker fills. No P&L optimization or final model selection.
- Environment: numpy 2.3.5, scikit-learn 1.8.0, scipy 1.17.0, threadpoolctl 3.6.0.

## Matched outer predictions

| Family | Outer folds | Scored / eligible | Log loss | Matched prior | Brier | Matched prior | Diagnostic |
|---|---:|---:|---:|---:|---:|---:|---|
| logistic_regression | 1/3 | 109/301 | 0.675395 | 0.681161 | 0.241408 | 0.244029 | Not qualified |
| random_forest_classifier | 3/3 | 301/301 | 0.659556 | 0.663281 | 0.233326 | 0.235172 | Pass |
| neural_network | 0/3 | 0/301 | N/A | N/A | N/A | N/A | Not qualified |

## Per-fold selection and validation

| Outer month | Train | Eligible | Family | Selected parameter | Status | Log loss / prior | Brier / prior |
|---|---:|---:|---|---:|---|---|---|
| 2020-08 | 537 | 109 | logistic_regression | 0.1 | scored | 0.675395 / 0.681161 | 0.241408 / 0.244029 |
| 2020-08 | 537 | 109 | random_forest_classifier | 3 | scored | 0.679251 / 0.681161 | 0.243034 / 0.244029 |
| 2020-08 | 537 | 109 | neural_network | N/A | inner_selection_abstained | N/A / N/A | N/A / N/A |
| 2020-09 | 647 | 94 | logistic_regression | N/A | inner_selection_abstained | N/A / N/A | N/A / N/A |
| 2020-09 | 647 | 94 | random_forest_classifier | 3 | scored | 0.682027 / 0.685965 | 0.244249 / 0.246408 |
| 2020-09 | 647 | 94 | neural_network | N/A | inner_selection_abstained | N/A / N/A | N/A / N/A |
| 2020-10 | 741 | 98 | logistic_regression | N/A | inner_selection_abstained | N/A / N/A | N/A / N/A |
| 2020-10 | 741 | 98 | random_forest_classifier | 3 | scored | 0.616096 / 0.621637 | 0.212051 / 0.214543 |
| 2020-10 | 741 | 98 | neural_network | N/A | inner_selection_abstained | N/A / N/A | N/A / N/A |

Random forest depth 3 was independently selected in all three inner searches and beat the matched prior on both scores in all three outer folds. Pooled log loss improved by approximately 0.56%; Brier improved by 0.78%. The effect is small and does not establish statistical significance, profitability, or cross-asset generalization. Logistic regression scored only the first outer fold; the neural family abstained in all three. The 410 OOF predictions are model-specific, not 410 distinct simulated trades (301 unique eligible outer observations).

**Disposition:** one family passed a predictive development diagnostic, zero strategies qualified for promotion. No Kelly, Sharpe, Sortino, Calmar, win rate, or realized return is inferred from predictive scores. Preserve the lockbox; next use independently predeclared evidence without reselecting thresholds from these results. No execution authority or broker-account change.

## Verified archive sources

- [XRPUSDT-1h-2020-02.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-02.zip) — SHA-256 `530f7bac3e39ab3b5e82a78f961cd9b282d7fe579b9538caaf2a9ffbeb5d1dbb`
- [XRPUSDT-fundingRate-2020-02.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-02.zip) — SHA-256 `210345a99e6025f347927e9a91da41de76c006a17540a303c9d30e6f506bf628`
- [XRPUSDT-1h-2020-03.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-03.zip) — SHA-256 `7b6078802e433e531d9273faef0272572cb2d3688fff87737c3b114d5f242f36`
- [XRPUSDT-fundingRate-2020-03.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-03.zip) — SHA-256 `85306a96aeec94dc7cd6bb3f010d4552d980c85c076bc7b6856be8da6c9a3a18`
- [XRPUSDT-1h-2020-04.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-04.zip) — SHA-256 `0b5a8fade812f8d5563b4dbb8f15cb349efd1b6cf874bbc921f6b0f5a25ddf5d`
- [XRPUSDT-fundingRate-2020-04.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-04.zip) — SHA-256 `e3ba018810fb93e89f31baa67f5eaa4b11f7d8d876c1488df8deeb42d88cd170`
- [XRPUSDT-1h-2020-05.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-05.zip) — SHA-256 `b6257ecb5bd3c2c9d7588e9dac3d8d2d2da6fadbf9e86af16e30a16bc1c2dc41`
- [XRPUSDT-fundingRate-2020-05.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-05.zip) — SHA-256 `c4d8a6487c998d05f8c50c70b6ccdebda9fd0382c61ccde988b085bbf1ce43f9`
- [XRPUSDT-1h-2020-06.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-06.zip) — SHA-256 `0e3f4e423c51bf9b8f370b77056bf6c311317118a399e275fd7ba4d1433cbd3e`
- [XRPUSDT-fundingRate-2020-06.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-06.zip) — SHA-256 `cb9ee8ee7378d237dda9c1482e2ee4e785fb0adf3bda20ad642d8efae3b86718`
- [XRPUSDT-1h-2020-07.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-07.zip) — SHA-256 `1e371f83752b1171dc0f4a9765d0592db1f5c6abdd58607a96a3bdbbaf58f37e`
- [XRPUSDT-fundingRate-2020-07.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-07.zip) — SHA-256 `b002e4dfa1caf1ade67cbea895e62aa9a609888053013a188c8a3da39fcc84e2`
- [XRPUSDT-1h-2020-08.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-08.zip) — SHA-256 `665fad96054bd7d0b2f9a5d45d3f77687ba9cdaeae9f429e51b3418973741ce8`
- [XRPUSDT-fundingRate-2020-08.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-08.zip) — SHA-256 `0443afcd2e8c933f3c42df6fb22fdd329fd2ab122757ce90617515f864a80f8d`
- [XRPUSDT-1h-2020-09.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-09.zip) — SHA-256 `63ef8d524c5ed7226d33af3fe377b9f7ca1c593e50514e757716b14d3a1c3cd2`
- [XRPUSDT-fundingRate-2020-09.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-09.zip) — SHA-256 `54317593b240a23d9db9784ef2cf45fea38a85b366b400865742c472add57707`
- [XRPUSDT-1h-2020-10.zip](https://data.binance.vision/data/futures/um/monthly/klines/XRPUSDT/1h/XRPUSDT-1h-2020-10.zip) — SHA-256 `a2d2b3489c939c8ed23b92cbe4fae9cccf26110ec52f33d345cf069836a355dd`
- [XRPUSDT-fundingRate-2020-10.zip](https://data.binance.vision/data/futures/um/monthly/fundingRate/XRPUSDT/XRPUSDT-fundingRate-2020-10.zip) — SHA-256 `25f355a6ffa3fbe0df64b344cc07c520e13a86877fd6bd50a83b9af1b46bb24d`

## Source lineage

- Nested engine fingerprint: `901476a3ccb24224dc19b90a85a22494089a194bab0a39bd112983a17a618b36`
- nested_stage1_validation.py: `50e229615ad56dcce9da6d74a845fb420a8805c9d3322f3e0e8bdf10a97e6907`
- protected_horizon_validation.py: `93159ad937d8360d71be43158cd8c2ca619d4962b09365f5074d20c8936ef928`
- protected_meta_validation.py: `aca4707c21becf5d169b1aec5c0319f97a45f93120233d91bfd54dadf1754e71`
- protected_horizon.py: `6ff81693f4c04047be87bf14e5b970f7d186a6177fd49c7dcc482240a12cd830`
- scanner.py: `59d873dadce4fce84df509e770e9e1a80ef55bbe740da2875cccf4cf772eee5c`
- contracts.py: `a4b365a7fd151bff697676d66aacff041c5683ca335e304eed8eb4d9c084cf05`
- data_pipeline.py: `dc2c572f115cef2c4cf23c2db8ad755dec488c0d0740d999836afd0384c9357e`
- historical_data.py: `c9025ef15881a7affc03d89b7da3978700c220000b24f8609a28d3bb848c42ef`
