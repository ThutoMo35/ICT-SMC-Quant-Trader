# D4.16 — scalping entry / swing protection hybrid, fixed profile

Owner request 30 Dec 20:54 CAT. Reuse strict causal D1/H4/H1/M30/M15
and M1 precision skill, including directional opening range, instead
of adding another detector. Same submitted simulated entry, stop,
quantity, account and reserve for both arms. One full-fill position
per independent simulation, never submit both as one portfolio,
no scale-in, recovery sizing, or loosening protection.

Entry: existing `precision_entry_context` must return shadow_aligned
and the exact proposal side, instrument and venue. Use a hypothetical
limit entry reference within the confirming M1 candle; protective stop
strictly beyond its low/high, with broker-side spread/tick/buffer
validation still required before any real-world test. Require the
proposal's combined cost/gap reserve per unit no greater than half
initial price risk. Entry expires in one minute, no blind retry.
Existing simulation risk governor must independently accept every
intent. Context receipt all dependencies before trigger.

Compare the following frozen management policies:
* scalp control: entire original position TP +1R, same initial stop,
  30-minute maximum holding period;
* scalp-swing hybrid: same entry and risk, entire original position
  TP +3R, move stop to cost-aware breakeven at +1R via existing
  execution engine, activate one-way 1R trailing distance at +2R,
  minimum trailing step 0.1R, 48-hour maximum holding period.
  The swing bias is required at entry; this first fixed profile does
  not dynamically extend on an unverified future model prediction.
  Future regime-based continuation must be a separately tested
  hypothesis, not added silently.

First milestone exposes versioned non-authorizing plan and existing
simulation-only intent construction; deterministic quote lifecycle
test only. Time caps require a verified chronological settlement
path; until then **no complete performance replay, forward promotion,
or autonomous strategy activation**. No actual broker orders, no
deployment, no baseline scanner/governor change. Any overnight, weekend
or news exposure requires verified calendar, carry and gap handling.

Next milestone: before evaluation, bind exact development-only
instrument/month/source hashes and full D1/H4/H1/M30/M15/M1 data
availability, original quote-side spread and timed settlement. FX
requires native calendar-qualified histories rather than faking
continuous weekends. Use matched same-entry controls and independent
risk/settlement replay, realistic 2x spread/slippage/carry costs,
session matrices, MFE/MAE, net expectancy/PF/Sharpe/Sortino/Calmar/DD
and uncertainty. No lockbox access, no repeated tuning on seen samples.
No promotion from fixtures. Integrate positive independent evidence
only through the existing governor and prospective shadow loop.

The comparison's R values are price-risk distances relative to the
submitted limit reference; a different hypothetical fill changes
realized price risk. Engine still calculates fill risk and cost in
account terms. A positive quote-path fixture is a behavior test only.

Validation v0.3.34: missing profile API initially failed collection;
24 focused tests passed (including existing causal precision and
execution fixture tests), 1,131 full regressions passed, five skipped
(four optional, one Windows-only). Added mirrored bearish profile
case after full collection; separate profile suite 11 passed.
Single-position fixture: both arms submit identical risk; scalp exits
at 103 (+1R), hybrid ratchets at +2R and exits at observed 103.1 on
a retreat (not guaranteed stop fill). Oversize and kill switch
still deny under the unchanged governor. Compile, dependency check
and wheel build passed, SHA-256
`afbc81276f14f122c4b27a444a1c05cec07c357847e2f5f49c9f4d2042ed0298`.
Hosted checks pending. No historical efficacy or timed settlement claim.
