# CFTC futures positioning (R4 / F43)

This extends the existing data catalogue, daily market plan, and unified
runtime advisory context. It is **not** broker order flow, an entry filter,
a current price, or a source of order authority. Existing news, forecast,
risk and execution controls remain unchanged.

## Reviewed input

Official [financial futures-only dataset](https://publicreporting.cftc.gov/Commitments-of-Traders/TFF-Futures-Only/gpe5-46if)
and [disaggregated futures-only dataset](https://publicreporting.cftc.gov/Commitments-of-Traders/Disaggregated-Futures-Only/72hh-3qpy),
using a fixed HTTPS endpoint and bounded exact-contract queries. No API key,
subscription, order API, or automatic polling. An explicit local operator
invocation captures one response per requested symbol, at most 104 reports
each. The dataset raw body and receipt hashes are retained in an immutable
local archive and the canonical catalogue; the latest local snapshot is
replaced atomically. Receipt integrity is not independent attestation.

Supported reference mappings are the seven major FX pairs, XAUUSD,
USOIL (physical WTI futures), NAS100 (one E-mini code, not consolidated
plus mini), and BTCUSDT (CME USD-quoted BTC futures context, not the
crypto venue). DXY, crosses and unsupported broker aliases remain
unavailable. No summing overlapping markets or report types. Categories
remain separate: leveraged money and asset manager for financial futures,
managed money for disaggregated commodities. The signed net share is
(long minus short)/open interest, reversed for USDJPY, USDCAD and USDCHF
to match requested pair orientation. No trader intent is inferred.

## Causality

The [CFTC December 2026 announcement](https://www.cftc.gov/PressRoom/PressReleases/9336-26)
and [tentative official release calendar](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm?page=1)
describe the switch beginning December 16, 2026 to two weekly releases.
The code records only the reviewed ordinary date pairs (December 2026
and 2027, America/New_York DST-aware) and refuses to infer the observation
dates of delayed holiday Mondays. Unmapped schedules stay unknown.
Actual public release time is not reported in the API. Never back-date
data to its report date or scheduled release; the observed complete
retrieval timestamp is the earliest usable time for all rows in that
snapshot. Rows with future report dates, receipts preceding a reviewed
scheduled release, mismatched contracts, invalid positions, or conflicting
duplicates fail closed. Exact duplicate rows are collapsed. The latest
report older than ten calendar days is stale.

Earlier report dates in one retrieved archive are **not** historical
point-in-time vintages. A retrospective percentile rank uses at least
20 strictly earlier report dates, all available in this snapshot, with
ties mid-ranked. It is for current descriptive review, not historical
backtest labels or proven edge. No actual publication time, daily return
or contemporaneous signed trade volume is invented.

## Explicit local capture

```powershell
& $python -m ict_smc_quant.cftc_positioning --state-dir 'D:\ICT-SMC-Data' --symbols EURUSD USDJPY XAUUSD --metadata-only
```

Use the system's configured ICT_SMC_DATA_DIR as state directory if
different. The raw archive and canonical catalogue metadata persist even
with metadata-only mode; omit that switch with the optional Parquet
dependency installed. Daily plan reads only the named snapshots in its
configured data root and shows unavailable for unsupported/missing inputs.
An explicit snapshot passed to the unified runtime appears in the
advisory result and receipt context digest; it never changes an entry
decision, model score, news clearance, or independent risk authorization.
No actual local installation or broker access was performed.

## Verified public read

The [development evidence](../research/2026-12-31-cftc-positioning-development.json)
contains eleven successful bounded requests, 53 reports per mapping
(583 scoped rows), all latest report date 2026-12-28. All rows use the
actual 2026-12-31 observed response time, and a simulated decision one
microsecond before each receipt cannot see them. The raw archive and
catalogue were persisted; an additional canonical Parquet write of 53
EURUSD rows passed. These measurements confirm data integration and
timing guards, not predictive usefulness, execution or profitability.
