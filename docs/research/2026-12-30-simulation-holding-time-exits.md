# D5.2 — elapsed holding-time exit in the existing quote simulator

Prerequisite D4.16 exact 5d0af06f1f7ae86c3078658cf8f104da00ef4cc9:
all required hosted CI passed (research 52818450669, APEX 52818450690,
installer 52818450920). The original fixed [hybrid profile](2026-12-30-scalp-swing-hybrid-plan.md)
remains recorded; this is its time-settlement implementation step.

The simulator accepts an optional, bounded whole-second holding cap
(1 second to 31 days, absent by default). Invalid, fractional, boolean,
nonfinite, oversized or unrepresentable values are rejected before
reserving. The deadline begins at the **hypothetical fill**, separate
from entry expiration. Existing SL/TP protection is evaluated first,
including adverse gaps; otherwise the first observed chronological
quote at or after the deadline settles at bid for long / ask for short.
A time exit cannot be synthesized from a clock, missing quote, OHLC
interpolation or nominal stop price. Wide spread and independent risk
halt cannot suppress an existing protective/time exit. A stop ratchet
does not reset the deadline. New risk remains governed by the original
account risk book, loss ceiling and day-boundary rules.

Versioned scalp–swing profile v2 now binds 30-minute and 48-hour caps
to its respective existing simulator intents. No new position, account
exposure, scale-in, broker call, live order or strategy promotion.
Uncapped/default behavior is unchanged. The same cap can be passed
through UnifiedRuntime; it is bound into policy/configuration and
coverage receipts only when present. Capped outcome receipts carry
fill-based holding deadline, observed duration and late-exit delay.
Verification rejects an uncapped or early time exit and tampered
delay; old uncapped receipts preserve their shape. The existing
SQLite scorecard now counts stop/target/time exits separately,
capped closed outcomes and observed delayed exits, maximum realized
holding duration and delay. No closed evidence => no inferred duration.
These metrics are local simulation evidence, not actual broker fills.

Fixture evidence: a fill 2 seconds after submission with cap 2s
cannot exit on submission+2s or +3s. At +4s, long bid 99.6 or short
ask 100.4 yields hypothetical net -4.1 after fixed .1 cost on 10 units.
Delayed quote at +10s exits on observed quote despite kill switch and
wide spread; no previous quote means open/unknown, not a made-up
deadline fill. The actual 30-minute/48-hour profile fixtures settle
at their fill-relative deadlines. A 48-hour exit crossing a day
boundary does not authorize a new-day risk reserve. The persistent
outcome test observes a two-second late quote, validates exact
deadline/duration, and prevents duplicate settlement evidence after
DB reopen. No carry, calibrated slippage, missed intragap protection,
restart-safe open position reconstruction or historical profitability
claim is implied by these tests. Those remain separate acceptance
work before any strategy activation. Risk/governor and actual broker
interfaces are unchanged.

APEX Portfolio production API and typed projection/UI now expose the
verified stop/target/time exit counts, capped closed/late count, max
observed holding period and max deadline delay. Old backends without
the optional fields remain supported; inconsistent counts, negative
or impossible delay fail closed. No raw receipt or order authority
crosses the UI boundary. Actual production loopback fixture test
(backend plus Next) returned five decisions/five exact scopes and
nine coverage evaluations; the timed fixture showed one time exit,
four seconds held, two seconds late, closed/capped count one.
Four corrupted timing projections rejected, old omitted fields accepted.
Hosted browser smoke assertions exercise the same fixture, normal and
malformed response. No actual broker involved.

Verification v0.3.35: 15 initial failing time-exit tests reproduced
before implementation; 114 focused checks passed, including three
additional lifecycle boundaries. 1,150 full regressions passed, five
skipped (four optional, one Windows-only). Compile, pip check and
offline wheel build passed, wheel SHA-256
`f980bf15682c22a6e52312be275a685d11ff9c5c873367e2af6f9fecb382bf17`.
Locked npm ci, production build/type check and npm audit (zero
reported vulnerabilities) passed; actual backend/Next HTTP projection
passed. New exact hosted CI/browser checks pending. Do not claim
historical profit or completed actual broker deployment.
