# Quant-course knowledge crosswalk (2026-12-30)

Owner supplied an image listing twenty courses and a biological/artificial
neuron illustration. This is an original engineering knowledge map, not
a copy of course content, a certificate, a claim of having completed all
lectures, or evidence of profitable trading. Reviewed official public
course pages, lecture indexes and selected public material descriptions
as of this date. Quantra advertises free basic courses; registration or
individual learning activities can have separate access conditions. Use
publicly available material only; do not purchase, enroll, share
credentials, scrape restricted lessons, or execute third-party code.

## Twenty-source coverage

| # | Official course/reference | Transferable concept / current system destination | Unfinished acceptance test |
|---|---|---|---|
| 1 | [Quantra Python for Trading: Basic](https://quantra.quantinsti.com/course/python-trading-basic) | Data transformations and repeatable analysis; `ingestion.py`, `data_pipeline.py`, `storage.py` | Schema/cost parity, restart reproducibility and UTC fixtures. |
| 2 | [MIT 15.450 Analytics of Finance](https://ocw.mit.edu/courses/15-450-analytics-of-finance-fall-2010/pages/lecture-notes/) | Small-sample inference, simulation, conditional volatility, sequential portfolio decisions; `risk_advanced.py`, `drawdown_stress.py` | Regime-aware block bootstrap and independent tail-risk coverage. |
| 3 | [Quantra Market Microstructure: Order Book Basics](https://quantra.quantinsti.com/course/market-microstructure-order-book-basics) | Separate executable bid/ask, liquidity, spread, slippage and size-dependent fills; `tick_data.py`, `quote_exit_replay.py`, `execution_engine.py` | Quote-side stop/target parity, commission and fill-cost attribution; do not infer centralized FX depth. |
| 4 | [Yale ECON 251 Financial Theory](https://oyc.yale.edu/economics/econ-251) | Equilibrium, intertemporal choice, leverage and financial fragility; `market_theory.py`, `adaptive_exposure.py` | Cross-currency funding and collateral stress against verified broker account. |
| 5 | [Quantra ML for Trading](https://quantra.quantinsti.com/course/introduction-to-machine-learning-for-trading) | Train/test separation and explicit prediction targets; `nested_stage1.py`, `labeling.py` | Frozen causal calibrator versus prior and raw predictions on new outer folds. |
| 6 | [Harvard Statistics 110](https://stat110.hsites.harvard.edu/about) | Conditional probability, dependence, expected payoff, ruin; `validation.py`, `risk_metrics.py` | Conditional coverage, calibration, correlated-loss stress; not IID coin-flip assumptions. |
| 7 | [MIT 14.384 Time Series Analysis](https://ocw.mit.edu/courses/14-384-time-series-analysis-fall-2013/pages/lecture-notes/) | Stationarity, HAC, structural breaks, cointegration, state-space estimation; `ccdc.py`, `feature_drift.py`, `continuous_learning.py` | Fit beta only before decision; formal residual cointegration and break controls, independently cost-stressed. |
| 8 | [Quantra Options Trading Strategies in Python: Basic](https://quantra.quantinsti.com/course/options-trading-strategies-python-basic) | Payoff and hedge diagrams; `market_theory.py` | Option-chain-only Greeks and skew; not a spot-FX entry signal. |
| 9 | [MIT 18.657 Mathematics of Machine Learning](https://ocw.mit.edu/courses/18-657-mathematics-of-machine-learning-fall-2015/pages/calendar/) | Statistical complexity, regularization, mirror descent, experts, regret, bandits; `mirror_descent.py`, `neural_ecosystem.py` | Compare frozen and prequential weights after costs, count independent outcomes; no randomized real order exploration. |
| 10 | [MIT 15.401 Finance Theory I](https://ocw.mit.edu/courses/15-401-finance-theory-i-fall-2008/) | Diversification, risk premiums and market efficiency; `portfolio_metrics.py`, `validation.py` | Aligned actual return/currency covariance; distinguish it from model-error breadth. |
| 11 | [Quantra Forex Trading using Python: Basics](https://quantra.quantinsti.com/course/forex-trading-python-basics) | Momentum reference and intraday risk; `weekday_strategy.py`, `session_matrix.py`, `currency.py` | Bid/ask-aware comparison by exact pair/session, no equity-market convention carried into MT5. |
| 12 | [MIT 6.079 Introduction to Convex Optimization](https://ocw.mit.edu/courses/6-079-introduction-to-convex-optimization-fall-2009/pages/lecture-notes/) | Convex constraints, robust fitting, duality and stochastic/chance constraints; `risk_boundary.py`, `mirror_descent.py`, `capital_preservation.py` | Frozen bounded optimization of net edge subject to CDaR and exposure, feasibility tests before any allocation. |
| 13 | [MIT 18.445 Introduction to Stochastic Processes](https://ocw.mit.edu/courses/18-445-introduction-to-stochastic-processes-spring-2015/) | Markov states and random-walk controls; `regime_shocks.py`, `forecast.py` | Out-of-sample transition and state stability, compare to no-skill control. |
| 14 | [MIT 15.433 Investments](https://ocw.mit.edu/courses/15-433-investments-spring-2003/pages/syllabus/) | Factor exposures, volatility and empirical return evidence; `portfolio_metrics.py`, `signal_metrics.py` | Exposure and factor-decay review by version/asset; no double count correlated streams. |
| 15 | [Quantra Automated Trading with IBridgePy](https://quantra.quantinsti.com/course/Automated-Trading-IBridgePY-Interactive-Brokers-Platform) | Order acknowledgement and account state; `demo_ledger.py`, `durable_risk.py`, `mt5_episode_reconciliation.py` | Restart idempotence, actual-versus-simulator mismatch; no unreviewed IB adapter installation. |
| 16 | [MIT 18.335J Numerical Methods](https://ocw.mit.edu/courses/18-335j-introduction-to-numerical-methods-spring-2019/pages/syllabus/) | Stable arithmetic, conditioned matrices and convergence diagnostics; `mathematical_diagnostics.py`, `validation.py` | Overflow/underflow, singular covariance, correct numerical root/optimizer stopping. |
| 17 | [MIT 15.097 Prediction: ML and Statistics](https://ocw.mit.edu/courses/15-097-prediction-machine-learning-and-statistics-spring-2012/pages/syllabus/) | Generalization and regularized loss; `stacked_learning.py`, `nested_stage1.py`, `combinatorial_validation.py` | Match priors and out-of-sample log-loss/Brier; no selection on final lockbox. |
| 18 | [MIT 15.070J Advanced Stochastic Processes](https://ocw.mit.edu/courses/15-070j-advanced-stochastic-processes-fall-2013/pages/lecture-notes/) | Filtration, stopping times, rare events and diffusion as benchmarks; `protection_plan.py`, `risk_advanced.py` | First-touch/gap adverse replay and rare tail stress, not normal-return guarantees. |
| 19 | [MIT 18.S096 Mathematics with Applications in Finance](https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/pages/lecture-notes/) | Econometric inference, volatility/factor/risk models and FX execution; `ccdc.py`, `market_theory.py`, `execution_diagnostic.py` | Cost-aware stationarity and factor challengers with quote coverage. |
| 20 | [Quantra Quant Interview Preparation](https://quantra.quantinsti.com/course/quant-interview-questions-preparation) | Probability, numerical reasoning, portfolio and implementation assessments; `system_trainer.py`, tests | Original deterministic/adversarial unit tests; no copied question bank or fake credential. |

## Knowledge to turn into approved engineering in order

1. **Microstructure and executable evidence (D3/D5).** A signal that
   predicts direction is not a fill. Use same-venue synchronized bid/ask
   series; round stops/limits to tick size, process entry and exit sides,
   apply gaps and realistic commission/slippage. MT5 tick volume is not
   exchange-traded aggressor flow. Evaluate actual implementation
   shortfall only with matched execution evidence. Quantra's public
   microstructure outline supports the separate spread/impact costs.
2. **Econometrics and mean reversion (D4).** MIT 14.384 identifies
   unit-root, structural-break, cointegration and state-space analysis.
   Strengthen CCDC's currently approximate residual test with appropriate
   critical values/p-values, multiple testing, past-only beta, rolling
   structural break and reversion half-life; compare with no-trade and
   simple momentum controls. Do not assume correlated assets cointegrate.
   ADF or a visually attractive z-score alone is not a tradable edge.
3. **Statistical calibration and model uncertainty (D4).** Preserve
   existing D4.9 reliability, entropy, Brier and log-loss; next fit a
   fixed sigmoid calibrator on prior purged inner-fold predictions and
   compare on the untouched outer development fold. Raw and calibrated
   candidates remain distinct. No outer-label fitting, final holdout
   loading, or automatic selection/promotion.
4. **Robust portfolio and stochastic controls (D4/D5).** The finance,
   probability and convex optimization references motivate an explicit
   feasibility and tail-risk budget, not larger lots. D4.5–D4.8 already
   diagnose model redundancy, CVaR, covariance stress and fragile Kelly.
   Extend on eligible aligned net account-proxy inputs; constrain risk
   before sizing, test joint stress scenarios, serial dependence and
   10,000-path drawdown distributions. No martingale.
5. **Adaptive model learning (D4).** MIT 18.657's online-expert and
   mirror-descent topics directly relate to our existing model-pool
   framework. Restrict updates to resolved cost-complete outcomes,
   compare error drift and frozen weights without reusing holdout
   observations, and abstain on insufficient evidence.
6. **Numerical correctness and reproducibility (D0–D5).** Track units
   and sample coverage, deterministic seeds, finite inputs and residual
   checks, fail on failed optimizer convergence and avoid extrapolated
   annualization. Tests must prove exact code and data lineage.

## Biological neuron illustration

The weighted sum z = w·x+b and sigmoid p = 1/(1+exp(-z)) describe a
simple artificial unit. At z=3.15, p is about 0.9589, with derivative
p(1-p) about 0.0394; this illustrates saturation, not trading skill
or an actual biological firing rate. A sigmoid output is not by itself
a calibrated probability. Biological Hodgkin–Huxley conductance dynamics
are different from the artificial unit; no justification exists for
adding a simulated biological neuron or spiking network solely from this
image. Existing `sequence_intelligence.py`, `sequence_backend.py`,
`ml_catalogue.py`, `neural_ecosystem.py`, `nested_stage1.py` already
cover neural and numerical building blocks. Standardize and validate
features using training data only, measure saturation, compare simple
regularized baselines, independently test probabilities, and use
measurable improvement as the criterion for wider architectures.

All proposed items are a backlog, not new verified integrations. The
source review and concept mapping are complete for this first pass;
individual lecture/problem-set study, original implementations and
independent market testing continue within D3–D5. D6 remains held.
