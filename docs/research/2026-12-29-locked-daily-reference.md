# Conservative daily reference replay (WP7)

Independently implement two predeclared research controls using the owner's
reference archive, without executing its code or importing the private raw
data into the repository. This tests whether the archival positive trend and
momentum findings survive conservative costs; it does not replicate its
exact crossover-only entry strategy. The control uses persistent EMA50/200
direction or prior 252-session return direction and permits a new entry on
a later day after a stop. Next-session open only after the causal close,
3× prior ATR14 initial stop, conservative gap stop at adverse opening price,
12 or 20bp round-trip costs, adverse hypothetical 1bp per calendar day held.
Fixed 0.5% nominal risk budget with a 1x notional cap **solely for comparable
unlevered research**, not a reinstatement of that cap in adaptive native
broker sizing. No recovery sizing or model tuning.

97,159 raw bars across eleven series; 94,564 used after excluding 2,595
pre-1999 EURUSD proxy rows. 3,661 closed simulated episodes per cost scenario,
across two eras and two controls. They are not independent samples across
friction cases or instruments. Each era starts flat and is liquidated at the
final boundary open. Pre-2016 versus 2016 onward are retrospective reference
splits, not untouched holdouts. Source venue, adjustments, timestamp and
market data provenance remain unverified; the GCUSD, IXIC, USO and UUP labels
are proxies, not executable equivalent instruments. No BTC in the archive.

At 20bp round-trip, 2016 onward:

| Series / control | Closed episodes | Return | Close-mark drawdown | Sharpe |
|---|---:|---:|---:|---:|
| Gold proxy EMA | 34 | +4.89% | 9.15% | 0.15 |
| Gold proxy momentum | 94 | +6.46% | 10.13% | 0.17 |
| Nasdaq proxy EMA | 25 | +5.77% | 6.00% | 0.21 |
| Nasdaq proxy momentum | 58 | +1.67% | 7.20% | 0.08 |

Both controls lose on all seven major FX pairs in this era under either
cost scenario. USO and UUP also lose. No asset/rule combination meets the
screen in both eras (at least 30 trades per era, positive net return,
PF ≥1.15, Sharpe ≥0.5 and close-mark DD ≤8%). **0/22 qualify.** No parameter
selection, no model promotion, no strategy deployment. Drawdown from daily
marks is not an intraday risk bound, and the constant cost/carry stress
is not measured historical spread, funding, or commissions. Kelly is a
diagnostic only, never a sizing authorization. Report includes per-era
net return, win rate, PF, Sharpe, Sortino, Calmar, Kelly and drawdown.
Gaps of 65–77 calendar days occur in some input series; don't fabricate
market data around those missing periods.

Reproduce locally:
```
python scripts/locked_daily_reference.py path/to/forex-intelligence-bot.zip output.json
```
The attached aggregate JSON is reproducible byte-for-byte with the original
independent run before compact serialization.
