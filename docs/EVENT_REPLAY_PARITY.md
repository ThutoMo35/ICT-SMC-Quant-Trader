# Event Replay and Execution-Parity Foundation

## What is implemented

- Immutable event envelopes for closed market bars and scanner setup candidates.
- Stable SHA-256 hashing of the complete SetupCandidate contract.
- SQLite chronological replay for an isolated research replay table.
- Incremental replay invokes the existing `scan_bars` implementation as each bar arrives. Batch research invokes the same scanner implementation; no second scanner implementation is maintained.
- A seven-day, 5-minute SQLite fixture parity test asserts exact candidate hash equality.

## Deliberate boundaries

This is a deterministic research replay/parity harness, not a complete live event bus. It does not implement MT5 tick ingestion, demo order routing, fills, a broker state reconciliation loop, or any live execution path. It cannot submit orders.

The SQLite table is an isolated test/replay schema, not a migration to the repository's canonical persistent database. Bid/ask quote history, news-calendar spread shocks, swap schedules, partial fills, NTP/heartbeat monitoring, stage-by-stage latency telemetry, and broker reconciliation still require verified broker-specific inputs and a reviewed production storage integration.

Hybrid shadow champion/challenger training and promotion are not enabled. Model promotion requires a sufficiently large chronological out-of-sample sample, calibration and risk gates; the proposed 200-setup threshold is a minimum evaluation sample, not proof of statistical significance. A 98% parity threshold is a monitoring target, not a reason to waive any mismatch.

No neural network is trained or hot-swapped here. No broker connection, order API, deployment or live trading is enabled. The independent deterministic risk governor remains a prerequisite for any future order authorization.
