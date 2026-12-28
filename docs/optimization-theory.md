# Constrained strategy optimisation
Status: research specification, not implemented algorithms or promotion approval.
Extend scripts/optimization_protocol.py and existing adaptive challenger; do not duplicate scanners or change protected baseline. HCIDM ranks evidence; independent governor retains sole execution authority.

## Search and allocation
- Bayesian/TPE search, successive halving, differential evolution and CMA-ES: bounded parameters, equal compute budgets, seeded reproducibility.
- NSGA-II/III and Pareto dominance: maximise net expectancy and minimise drawdown, CVaR and complexity; compare against unchanged baseline.
- KKT/Lagrangian conditions for differentiable constrained allocation (sufficiency only under appropriate convexity assumptions); Markowitz covariance shrinkage; fractional Kelly capped by existing risk limits, never use estimated Kelly as permission to increase limits.
- Bellman dynamic programming, optimal stopping, Pontryagin optimal control and Almgren-Chriss execution: research entry/exit and impact policies; require executable quotes and calibrated cost models.
- Robust/minimax and stochastic optimisation; Rockafellar-Uryasev CVaR: stress costs, gaps and uncertain parameters.
- Contextual bandits and Markov decision processes: shadow regime selection only; no live exploration.
- Elastic Net, AdamW, ensemble stacking, fractional differentiation and controlled online learning: fit only on training partitions; no automatic promotion.

## Objective
Maximise mean net return minus nonnegative penalties for CVaR95 loss, maximum drawdown, return volatility and model complexity. Use consistent return units, portfolio accounting and predeclared weights. Hard governor limits are constraints, not penalties. Reject missing or nonfinite evidence.

## Strategy search space
CRT H4/M15 wick/body reclaim, AMD/PO3, MSS/FVG, Unicorn, Silver Bullet, Turtle Soup, SMT, ORB, OTE and existing baseline. Reuse shared event identities; no duplicate orders or double-counted confluence. Test fixed 3R versus liquidity targets and adaptive exits. Tune expiry, ATR buffers, FVG depth and session windows only in training. Record parameter bounds, costs, data hashes, rule version, seed and all trials.

## Validation
Nested chronological walk-forward with purge/embargo based on label horizon; untouched final holdout; block bootstrap, Monte Carlo stress, sensitivity/ablation, deflated Sharpe and probability of backtest overfitting where sample design supports them. Compare matched dates and costs, including abstentions. Report net expectancy, PF, Sharpe, Sortino, Calmar, drawdown, tail loss, turnover, fills, latency and uncertainty. Distinguish candle proxies from executable tick replay. No claims of profitability from synthetic data or reused holdouts. No automatic promotion or live execution.

## Existing protocol defects to address before interpreting optimisation
Current scripts/optimization_protocol.py selects tied candidates alphabetically, including potentially conflicting directions; reject conflicting directions in a versioned challenger. Training labels can overlap; purge or account for dependence. Fixed exits and unit-notional closed-trade equity are not actual risk-governed portfolio replay. Cost scenarios are proxies, not observed fills. Preserve original protocol as historical reference.
