# Broker-aware trading intelligence and risk controls

## Scope
This module set is research and decision support. It does not submit, amend or cancel orders. Existing ICT/SMC baseline, CRT and ORB scanners remain independent versioned strategies. A future orchestration layer may rank their closed-bar candidates, but must preserve strategy identity and evidence provenance.

## Broker profile and terms
A profile is scoped to the exact contracting legal entity, regulator, jurisdiction, account type, platform/server and effective terms version. Record:
- execution model (agency/STP/ECN, principal/dealing desk, hybrid; only where evidenced);
- spread type and observed distribution, commissions, swaps/financing, funding, conversion, inactivity and other charges;
- leverage/margin tiers, stop-out and margin-call rules, negative-balance protections;
- stop/freeze levels, minimum distance, lot/contract/tick sizes, min/max size, order expiry and fill policy;
- hedging/netting, FIFO/close-by, scalping, news, latency, copy trading, EAs, hedging across accounts and arbitrage rules;
- slippage/requotes, price error, market disruption, execution discretion, withdrawal and dispute clauses;
- source URL, document title, retrieval/check date, effective date, page/section, jurisdiction, account type and reviewer.

Do not infer permission from marketing copy, platform capability, affiliate pages or another legal entity's agreement. A broker brand can operate multiple entities with different rules. Keep source snapshots and hashes in a future evidence store. Re-check at account onboarding and periodically; stale/missing terms fail closed.

## Arbitrage
Separate latency/feed arbitrage, triangular arbitrage, cross-venue cash-and-carry, statistical pairs, hedged exposure and ordinary market making. Each needs its own broker rule and venue/market-structure review. Even when not expressly prohibited, require affirmative written permission or clear contractual allowance, lawful venue access, realistic latency/fees/borrow/funding, no stale-price exploitation, no manipulation, and robust kill switches. Unknown/restricted/prohibited = no strategy approval.

## Entry/exit and stop planning
Use existing closed-bar scanner candidates only. A future planner should combine:
- structural invalidation (swing, sweep extreme, FVG/OB boundary) with volatility buffer;
- spread, commission, swap/funding and slippage estimates;
- instrument tick/lot constraints and broker stop/freeze levels;
- cost-aware reward/risk and break-even trigger;
- trailing-stop candidates (ATR, swing structure, chandelier) compared in walk-forward replay.

Do not move stops farther away to avoid a loss. Break-even is not guaranteed risk-free after fees, slippage, gaps or swap. TSL must never loosen the approved initial risk. Evaluate stop-out frequency, MAE/MFE, expectancy, net profit factor and drawdown out of sample.

## P&L, risk and probability of ruin
Keep gross and net P&L separately. Attribute costs individually. Compute metrics by account, instrument, strategy version, session, regime and broker. Unknown/manual trades remain unattributed. Drawdown must be computed from a chronological equity curve in production (including deposits/withdrawals adjustments), not just a list of closed-trade P&L.

The included bootstrap probability-of-ruin estimator resamples historical net trade P&L and estimates crossing a user-defined equity barrier over a chosen horizon. It assumes the observed sample is informative; it ignores serial correlation and regime shifts. Report simulation count, seed, horizon, barrier, sample size and confidence interval in production. Do not call it a true probability without sufficient representative data. Add block bootstrap / Monte Carlo with variable risk sizing and clustered losses before relying on it.

## Hard gates
1. No current verified broker terms -> no approval for restricted strategy types.
2. Broker/account identity mismatch or stale market data -> no candidate promotion.
3. No risk approval -> no order intent.
4. No live order placement in this release. Existing read-only broker integration remains read-only.
5. A candidate score is not a win probability. Calibrate probability separately on out-of-sample data.
