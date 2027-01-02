# R2 preregistration: matched London M15 opening-range control study

Development diagnostic only; no final holdout or prospective observations.
The two EURUSD and two XAUUSD January/July 2024 HistData bid/ask archives
are prior-viewed, previously clock-reviewed data. Use their whole local
London calendar months (2024-01-01 to 2024-02-01 exclusive and
2024-07-01 to 2024-08-01 exclusive), weekday sessions only; count all
missing weekdays rather than declaring trading holidays. Do not tune
after seeing results. No broker order, fill, or profit guarantee.

- Primary arm: existing `crt_orb.scan_orb`, 08:00 Europe/London, first
  two closed M15 bid candles, first close outside the range in the next
  four completed bars. Time-shift controls: identical logic at 07:00
  and 09:00 local; no session optimized.
- Volatility-only control: same 08:00 clock and candidate window,
  first positive M15 true range >= median of preceding four true ranges,
  independent fixed direction from SHA-256("72619|instrument|date"), low
  bit of first byte (1 buy, 0 sell). No range-break direction input.
- Common eligible days: continuous quote coverage 06:00–11:32 London
  with no gap >60s including edges; all four arms on the same days.
  Warm-up and opportunities known only from completed bars. Missing or
  invalid episode in any arm removes the entire day, logged separately,
  no-signal is zero per-day return and is NOT counted as a trade.
- Every arm uses same causal 4-bar mean true range through signal
  close, existing `quote_exit_replay.replay_episode` fixed protection
  (1.5 ATR stop, 2R target, liquidation bid/ask, stop on first executable
  quote, target at target proxy). Requested entry 1 second after signal
  candle close; time exit at requested entry+60 minutes. First quotes
  at or after each request within 60 seconds. Same candidate selected at
  observed and stressed cost; stress reruns protection with widened spread.
- Base: actual bid/ask spread plus 2 bps additional round-trip friction.
  Stress: 2x observed spread around unchanged mid plus 4 bps additional
  friction. No fees or execution/slippage receipts claimed.
- Primary unit: net bps per eligible session, equal notional opportunity,
  including no signals as zero. Secondary n, executed win rate, conditional
  mean bps, profit factor with undefined denominator. Not account equity.
- Paired ISO calendar week block bootstrap of aligned complete-session
  vectors, 5,000 replicates, fixed seed 72619; sample observed weeks with
  replacement, preserve all aligned arms/costs within each sampled week,
  weighted by number of sessions. No artificial contiguous bridge across
  separated months. One-sided lower quantile alpha=.05/16 for 2 assets,
  2 costs, 4 contrasts per asset-cost (ORB vs zero and vs three controls).
  Descriptive only below 20 calendar weeks or 100 matched sessions,
  fewer than 30 trades per arm, or coverage below 80%; under four
  weeks interval and power unavailable. Approximate 80%-power minimum
  detectable effect = (normal adjusted critical + 80%-power z) times
  bootstrap standard error; descriptive approximation, not exact finite
  sample or proof of statistical power. Minimum economic effect 1
  bps/session for every contrast and MDE <=1. Lower bound must exceed
  zero for every contrast at both cost settings. No promotions, even
  if all thresholds clear on this prior-viewed data.
