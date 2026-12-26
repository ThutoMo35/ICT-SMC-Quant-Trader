# M1 Bid OHLC CSV ingestion

The module \`ict_smc_quant.m1_data.load_m1_bid_csv\` ingests one-minute
**Bid-only** OHLC bars from CSV or CSV.GZ. Required columns are
\`timestamp,open,high,low,close\`; \`volume\` is optional. Timestamp values are
Unix epoch milliseconds and are converted to UTC.

Example:

\`\`\`python
from ict_smc_quant.m1_data import load_m1_bid_csv

dataset = load_m1_bid_csv(
    "download/eurusd-m1-bid-2023-01-01-2024-01-01.csv",
    instrument="EURUSD",
    source_id="dukascopy_m1_bid",
)
print(dataset.row_count, dataset.start, dataset.end)
print("Missing minutes:", len(dataset.missing_minutes))
\`\`\`

## Validation and semantics

- Preserves the source as M1 Bid; it is not a tick stream or Bid/Ask bar set.
- Requires Unix milliseconds and converts them to timezone-aware UTC.
- Rejects duplicate and out-of-order timestamps.
- Validates finite, positive OHLC values and high/low consistency.
- Retains source identifier, row sequence and SHA-256 file provenance.
- Reports missing minute timestamps without forward-filling or fabricating bars.
- Never synthesizes Ask prices or spreads. Execution research still requires
  genuine historical Bid/Ask data.
- Uses Python's standard library; pandas can be used downstream for analysis.

Keep raw market-data archives outside Git. Commit parser code, tests and small
synthetic fixtures only.
