# Canonical SQLite Store

## Scope
`CanonicalStore` is the first durable local persistence layer for immutable
market bars and research-event metadata. It uses Python's standard-library
SQLite driver and applies schema migrations automatically. It does not store
broker credentials, accounts, positions, orders or fills.

## Schema and guarantees
- Migration 1 creates normalized OHLCV bars keyed by instrument, venue,
  timeframe and UTC event timestamp, with receipt timestamp, volume semantics,
  optional source ID and SHA-256 content digest.
- Migration 2 creates research-event records keyed by deterministic event ID,
  with event time, source digest, pipeline version and payload digest.
- Exact duplicate bar/event inserts are idempotent. A reused natural key or
  event ID with different content is rejected instead of silently overwritten.
- Research events have database triggers that reject UPDATE and DELETE.
- SQLite transactions protect each batch. File-backed databases use WAL,
  foreign keys and a bounded busy timeout.

## Example
```python
from ict_smc_quant.storage import CanonicalStore
from ict_smc_quant.research_pipeline import run_research_cycle

cycle = run_research_cycle(bars, issued_at=issued_at)
with CanonicalStore("research.sqlite3") as store:
    inserted_bars = store.append_bars(bars)
    inserted_events = store.append_events(cycle.events)
```

## Boundaries and next work
This is a single-process SQLite persistence foundation, not a distributed
event graph or production database service. It does not yet implement source
connector ingestion, gap/late-data quarantine, retention, backup/restore,
multi-tenant access controls, account/order/fill attribution or HCIDM links.
The `register_decoded_file` and `register_research_event` helpers connect source files and decoded artifacts, and market-data snapshots and research events, using typed provenance edges. The SHA-256 values detect content conflicts; they do not authenticate a feed.
The store has no broker or order API and cannot authorize execution.
