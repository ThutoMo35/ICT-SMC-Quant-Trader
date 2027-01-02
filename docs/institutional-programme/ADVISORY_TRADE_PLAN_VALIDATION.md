# F29 — finite advisory trade-plan construction (v0.3.46)

The public `build_trade_plan` helper previously accepted malformed inputs
such as NaN entry, infinite equity, a negative trailing activation and a
zero trailing multiple. Its `break_even_at_r` parameter was ignored, and its
`break_even_trigger` field instead returned the estimated cost-aware stop.
Repository search found only tests calling this advisory helper, not a
production broker/routing path or the independent hard risk governor.

The existing helper now requires finite real numbers (not strings or
booleans), strictly positive prices, ATR, equity, fractions, target and
activation multipliers, nonnegative cost/buffer, and risk fraction below
one. The invalidation itself must be on the protective side of entry;
an ATR buffer cannot disguise a wrong-side invalidation. Result prices,
positive net reward, initial risk, units and trailing distance must be
positive and finite; invalid/collapsed price geometry and overflow or
underflow to zero fail with ValueError, rather than produce a dud plan.
It is a positive-price helper, not a negative-price futures model.

The existing gross target price-distance convention is retained:
- R = absolute initial stop distance + estimated round-trip cost per unit.
- Take-profit distance = target_r × R; net reward = distance minus cost.
- `break_even_trigger` now correctly means entry ± break_even_at_r × R.
- New `break_even_stop` is entry ± estimated round-trip cost.
- Break-even trigger must be strictly beyond the estimated stop on the
  favorable side; trailing activation is independent of that trigger.
- A trigger beyond take profit remains a threshold that cannot be reached
  before the target closes the trade; the helper does not activate it.

The corrected semantics of the existing `break_even_trigger` field are
a public API behavior change; callers previously treating it as a stop
must use `break_even_stop` instead. There are no other in-repo callers.
Existing target-R and cost arithmetic is preserved. This is an estimated,
continuous-unit plan, not broker volume/tick rounding or a claim about
actual break-even execution. Gaps, spread, contract details, margin,
account risk and hard governor checks are separate; no new authority,
position modification, strategy promotion, live/demo order or activation.
