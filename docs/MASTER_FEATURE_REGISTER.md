# ICT-SMC Brain feature register

The table tracks evidence for the execution and security review. It does not certify production readiness.

| Capability | Evidence | Remaining gap |
|---|---|---|
| ICT/SMC baseline and HCIDM | Scanner and reasoning rules unchanged | Bind each order to a verified decision and immutable market observation |
| Simulation governor | test_risk_boundary.py and test_reservations.py | Independent source authentication, cross-process persistence and recovery |
| Account risk | test_execution_safety.py covers stale fills, halts, concurrent instrument clock ordering and gap-loss denial | Aggregate correlated risks and validate margin schedules |
| Open positions and renewal | test_account_marks.py covers bid/ask valuation, drawdown peaks, fee settlement, stale series and reconciliation | Independent replay source and durable restart state |
| Quote execution | Market repricing, limit improvement, expiry, manual cancellation and shared spread checks | Partial fills, latency, depth, margin recalculation and queue priority |
| Protective exits | Stop gaps, target, entry-price protection, trailing distance and net fee tests | Partial exits, swaps and funding |
| Broker manager | PR #25 adds operator authentication and MT5 identity revalidation | Separate change pending merge and actual terminal validation |
| Research data | Headerless calendar extract has unresolved duplicate and revision fields | Verify source, timezone, vintage and units before learning |
| CI | CLI smoke, compile, pytest and dependency consistency | Add dependency advisory scanning and isolated adapter benchmarks |

## Reproduced cases

- A 10-unit long from 100 with a stop at 99 exits at a gap bid of 80. Starting equity of 10,000 falls to 9,800 before fees. A 150 daily limit blocks the next order.
- A pending order meeting its limit six seconds after a snapshot with five seconds of validity cancels. Protective exits still run when the account is stale or halted.
- A 99.8/100 quote meets a 0.2 spread cap in both simulators. A 99.01/100 quote exceeds it.

Release gates remain closed for broker orders. All results describe deterministic simulations.
