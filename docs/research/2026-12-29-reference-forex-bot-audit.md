# Independent reference bot review

An owner-supplied Forex decision-layer archive was inspected statically. No
external code, setup commands, credentials, broker adapters or models were
executed or installed from it. The archived trade table describes 6,074
scored historical trades across 11 daily markets. Independently aggregating
its recorded net R values gives the following baseline (all trades, not
a fresh backtest or independently verified market data):

| Strategy | Trades | Mean R | Profit factor | Additive P/L (percentage points) |
|---|---:|---:|---:|---:|
| ICT/SMC | 472 | -0.0559 | 0.896 | -13.19 |
| EMA trend | 365 | 0.3953 | 1.585 | 72.15 |
| Donchian breakout | 1,216 | 0.1371 | 1.223 | 83.37 |
| RSI2 mean reversion | 3,282 | 0.0247 | 1.111 | 40.60 |
| 12-month momentum | 739 | 0.2576 | 1.396 | 95.18 |

For each strategy, R is the archived outcome, PF is sum positive R divided
by absolute sum negative R, additive P/L is 0.5 percentage points times the
sum of R, not compounded account return. The ML gate (predicted R >0.05)
produces ICT/SMC 234 trades, mean -0.1367R, PF 0.755; EMA trend 284 trades,
mean 0.5092R, PF 1.774. The full multi-strategy portfolio's declared
0.25%-of-initial-capital additive curve has 37.42 percentage points of
peak-to-trough loss (not actual mark-to-market equity drawdown). The
ML-gated variant reduces the proxy drawdown to 22.48 points at lower additive
P/L; the ML-sized variant has weighted PF 1.353, not its unweighted printed
PF 1.28. The archive's online learner variants averaged negative R over five
runs on the long daily-market set. H1 ICT/SMC evidence is just 23 archived
out-of-sample trades, with negative mean R and a wide interval around zero.

Static code review found:
- classic strategies enter at next open but assume every stop fills exactly
  at the stop even in an adverse gap; close-derived discretionary exit
  fills occur on that same closing price;
- the final incomplete position is marked as a trade outcome; shared sizing
  doesn't reserve correlated multi-strategy exposure, and the paper equity
  proxy omits unrealized drawdown;
- the contextual learner's offline replay credits realized equity at
  decision time, not actual exit time, despite correctly delaying training
  until counterfactual outcomes become known;
- flat friction, absent funding/swap and unverified raw data provenance
  prevent treating historical results as forward evidence.

The existing canonical strategy catalogue already contains related trend,
breakout, mean-reversion and momentum families, and the existing causal
shadow learner requires resolved, context-scoped observations. Do not
duplicate these or promote the archive's sizing/policy. Treat the stronger
trend and momentum results as hypotheses for predeclared, genuinely unseen,
friction-stressed comparison. Maintain the independent hard-risk governor
and no-martingale constraint.

Implemented lesson: extend the existing quote-driven simulator's shared
executable liquidation-side predicates with a local historical exit audit
for an actual reported broker close. Regression cases distinguish the
display-chart touch from an executable threshold, preserve same-time
sequence, reject invalid/mixed data, identify incomplete quote coverage and
respect the timing of stop changes. The audit is non-routing and does not
certify actual broker execution. See ../BROKER_EXIT_AUDIT.md.
