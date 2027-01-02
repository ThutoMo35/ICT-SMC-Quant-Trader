# Milestone four — evidence-bound broker risk decision
2026-12-28

## Prior milestone gate
Exact prior commit `f6d7b53156b42a4fe84aba6f50b71ae57a910b26` passed
research-engine, APEX Windows integration and Windows installer workflows.
Optional-media security audit still failed and is quarantined. No optional
media component is enabled by this change.

## Implemented
- The Risk governor now has an **Evaluate combined account risk (read-only)**
  action. It refreshes the paired demo-account inventory, whole-account risk
  valuation and hypothetical stop/target/margin under the same manager lock.
  It then re-observes holdings, policy-day deals, account identity, current
  quotes and contract metadata. No order check, order send, modification or
  close is performed.
- Immutable eligibility decision receipts bind exact account-risk receipt,
  hypothetical valuation receipt and same current inventory. The durable
  transaction confirms account scope, receipt hashes, latest inventory/risk,
  no invalidation, source/valuation freshness, policy-day, currency,
  current quote and contract equality, and current holdings/deal identity.
  Missing or stale evidence cannot yield a projected figure.
- New account-risk receipts store a separate digest of the augmented body;
  legacy receipts without the integrity record and tampered receipts cannot
  qualify. Prior unverified equity history cannot seed a daily opening/peak
  diagnostic. This is local integrity checking, not externally signed proof.
- The candidate is evaluated against the existing fixture policy ceilings:
  0.5% per trade, 1.5% daily loss, 5% drawdown, 1x gross leverage. Known
  account/candidate gross risk and notional are aggregated, lowest observed
  equity/free margin used, and known observed daily loss/drawdown projected.
  Unknown components remain unknown. These calculations are **gross-only
  lower-confidence diagnostics**, not broker-risk approval.
- Every decision is durably recorded as blocked, with independent reasons,
  `persistent_risk_reservation_created=false`, and
  `execution_authorized=false`. Concurrent identical evaluations
  produce the same stored decision. No broker-backed reservation is created;
  any future real reservation protocol must consume independently verified
  risk evidence, not bypass this boundary or the existing hard governor.

## Verification and next work
Unit tests reject cross-account and cross-origin attempts, stale/future evidence,
receipt tampering, unknown exposure, newer inventory, changed quotes/contracts,
account-risk history corruption, and breached diagnostic caps. Browser fixture
tests exercise the actual loopback backend and display the persisted blocked
decision, while the disconnected real-browser test confirms the action is
disabled. Fixture receipts are not actual broker fills or real-account approvals.

Actual Windows demo-terminal login, complete authoritative daily/peak equity
history, broker calendar, cash flow, verified costs/gaps and actual broker
reservation/settlement still need verification. No qualifying profitable
forward strategy has been demonstrated. Keep the existing protected scanner,
hard governor and permanent anti-martingale policy. The next concrete stage
is broker demo commissioning prerequisites with independently verified
contract/cost/risk inputs and restart-safe integration; do not place demo
orders without those prerequisites, and never route a real-funds order.

## Local verification
- Python compile and dependency consistency passed.
- Full local regression: **549 passed**, one unrelated pytest plugin deprecation.
- Production Next.js build and actual Chromium all-19-cockpit suite passed.
- Separate fake MT5 browser fixture passed the complete loopback chain:
  inventory → valuation → account risk → evidence-bound blocked decision.
- Production npm audit reported zero known vulnerabilities in its scope; no new
  runtime dependencies introduced. Optional media remains quarantined.
- New exact-head Windows CI must be verified after push.
