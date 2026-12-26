# Bid/Ask tick parser

`src/ict_smc_quant/tick_data.py` streams normalized `TickQuote` records from
Dukascopy BI5 archives and CSV/CSV.GZ files.

## BI5
`parse_bi5_ticks(...)` decompresses LZMA and decodes 20-byte big-endian
records: millisecond offset within the hour, integer Ask, integer Bid, Ask
volume and Bid volume. Supply the UTC hour start and an explicit
instrument-specific `price_scale`; the parser never guesses scaling for FX,
metals, indices or crypto.

## CSV / CSV.GZ
`parse_bid_ask_csv(...)` accepts timestamp/time/datetime, bid/T_BID/bid_price
and ask/T_ASK/ask_price columns. Timestamps must be ISO-8601 with an explicit
offset (or Z), or Unix milliseconds. Optional volume columns default to zero.
Rows must be chronological.

## Provenance and safety
Every tick retains instrument, source identifier, UTC timestamp, Bid, Ask,
source sequence and source-file SHA-256. Invalid records, non-finite values,
crossed quotes, out-of-hour BI5 offsets and out-of-order CSV rows are rejected.
The parser streams records; callers should batch them into partitioned Parquet
or another large-file store rather than loading tens of gigabytes into memory.

No network downloader, MT5 connection, account access or order API is included.
Dukascopy and broker data remain separate sources and are never silently merged.
