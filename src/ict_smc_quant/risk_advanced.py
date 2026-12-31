"""Advanced risk analytics and statistical backtests.

All return inputs are periodic simple returns (e.g. 0.01 = +1%). Loss VaR
and Expected Shortfall are reported as positive loss magnitudes. These are
historical estimators, not guarantees; use representative, point-in-time data.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta
from collections import defaultdict
from math import erfc, exp, expm1, floor, fsum, isfinite, log, sqrt
from statistics import mean
from numbers import Real
from typing import Iterable


def _series(values: Iterable[float], name: str) -> list[float]:
    data = list(values)
    if not data or not all(isfinite(x) for x in data):
        raise ValueError(f"{name} must be a non-empty finite series")
    return data


def _chi2_sf_1(stat: float) -> float:
    return erfc(sqrt(max(0.0, stat) / 2.0))


def _chi2_sf_2(stat: float) -> float:
    # Survival function for chi-square with 2 degrees of freedom.
    return exp(-max(0.0, stat) / 2.0)


@dataclass(frozen=True, slots=True)
class TailRisk:
    confidence: float
    var_loss: float
    expected_shortfall: float
    observations: int
    method: str = "empirical inverse-CDF VaR; fractional worst-tail ES"
    empirical_tail_observation_mass: float = 0.0
    execution_authorized: bool = False


def historical_tail_risk(returns: Iterable[float], confidence: float = 0.95) -> TailRisk:
    """Empirical one-period loss VaR and ES, in simple-return fractions.

    VaR uses the empirical inverse CDF. ES averages exactly the worst
    (1-confidence)*n probability mass, fractionally weighting the boundary
    observation. Floor the final signed risk estimates at zero, not each
    individual loss. Small-sample estimates are descriptive, not qualified.
    """
    data = list(returns)
    if (not data or not all(_finite_real(x) and x >= -1 for x in data)
            or not _finite_real(confidence) or not .5 < confidence < 1):
        raise ValueError("finite simple returns >= -1 and confidence in (0.5, 1) required")
    confidence = float(confidence)
    losses = sorted((-float(x) for x in data), reverse=True)
    mass = (1.0 - confidence) * len(losses)
    # Avoid counting another sample because e.g. 20*(1-.95) is
    # represented as 1.0000000000000009. Never round positive mass to zero.
    rounded = round(mass)
    if rounded > 0 and abs(mass - rounded) < 1e-10:
        mass = float(rounded)
    whole = floor(mass)
    part = mass - whole
    var = max(0.0, losses[whole])
    terms = [loss / mass for loss in losses[:whole]]
    if part:
        terms.append(losses[whole] * (part / mass))
    try:
        es = max(0.0, fsum(terms))
    except OverflowError as exc:
        raise ValueError("unrepresentable tail loss") from exc
    if not isfinite(es):
        raise ValueError("nonfinite tail loss")
    return TailRisk(confidence, var, es, len(data),
                    empirical_tail_observation_mass=mass)


@dataclass(frozen=True, slots=True)
class RiskAdjustedMetrics:
    observations: int
    total_return: float
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: float
    max_drawdown_duration: int
    calmar_ratio: float | None
    ulcer_index: float


def risk_adjusted_metrics(returns: Iterable[float], periods_per_year: int = 252,
                          risk_free_per_period: float = 0.0,
                          minimum_acceptable_return: float = 0.0) -> RiskAdjustedMetrics:
    """Compute return, volatility and path-dependent drawdown diagnostics."""
    data = list(returns)
    if not data or not all(_finite_real(x) for x in data):
        raise ValueError("returns must be a non-empty finite real series")
    if (type(periods_per_year) is not int or periods_per_year < 1
            or not _finite_real(periods_per_year)
            or not _finite_real(risk_free_per_period)
            or not _finite_real(minimum_acceptable_return)):
        raise ValueError("invalid annualization or return threshold")
    if any(x <= -1 for x in data):
        raise ValueError("simple returns must be greater than -100%")
    try:
        result = _risk_path([float(x) for x in data], periods_per_year,
                            float(risk_free_per_period), float(minimum_acceptable_return))
        if not all(v is None or isfinite(v) for v in
                   (getattr(result, f.name) for f in fields(result))):
            raise ValueError("non-finite risk-adjusted performance")
        return result
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("unrepresentable risk-adjusted performance") from exc


def _finite_real(value):
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
    except (TypeError, OverflowError):
        return False


def _risk_path(data, periods_per_year, risk_free_per_period, minimum_acceptable_return):
    wealth = peak = 1.0
    max_dd = 0.0
    duration = current_duration = 0
    squared_drawdowns = []
    for ret in data:
        wealth *= 1 + ret
        if not isfinite(wealth) or wealth <= 0:
            raise ValueError("non-finite or non-positive compounded equity path")
        peak = max(peak, wealth)
        dd = (peak - wealth) / peak if peak else 0.0
        squared_drawdowns.append(dd * dd)
        if dd > 0:
            current_duration += 1
            duration = max(duration, current_duration)
        else:
            current_duration = 0
        max_dd = max(max_dd, dd)
    total = wealth - 1
    annualized_wealth = wealth ** (periods_per_year / len(data))
    if not isfinite(annualized_wealth) or annualized_wealth <= 0:
        raise ValueError("unrepresentable annualized equity")
    annualized = annualized_wealth - 1.0
    excess = [x - risk_free_per_period for x in data]
    avg = mean(data)
    vol = (sum((x - avg) ** 2 for x in data) / (len(data) - 1)) ** 0.5 if len(data) > 1 else 0.0
    downside = [min(0.0, x - minimum_acceptable_return) for x in data]
    downside_dev = sqrt(sum(x * x for x in downside) / len(data))
    sharpe = (mean(excess) / vol * sqrt(periods_per_year)) if vol > 0 else None
    sortino = ((avg - minimum_acceptable_return) / downside_dev * sqrt(periods_per_year)) if downside_dev > 0 else None
    calmar = annualized / max_dd if max_dd > 0 else None
    ulcer = sqrt(mean(squared_drawdowns))
    return RiskAdjustedMetrics(len(data), total, annualized, vol * sqrt(periods_per_year),
                               sharpe, sortino, max_dd, duration, calmar, ulcer)


@dataclass(frozen=True, slots=True)
class CoverageBacktest:
    observations: int
    breaches: int
    expected_breaches: float
    kupiec_lr: float
    kupiec_p_value: float
    independence_lr: float
    independence_p_value: float
    conditional_coverage_lr: float
    conditional_coverage_p_value: float


def var_coverage_backtest(realized_returns: Iterable[float], var_loss: Iterable[float],
                          confidence: float = 0.95) -> CoverageBacktest:
    """Kupiec unconditional + Christoffersen independence/conditional coverage tests.

    A breach occurs when realized return is below -VaR loss. Supply strictly
    aligned, genuinely out-of-sample VaR forecasts. Asymptotic chi-square tests
    can be unreliable with few observations or zero transition counts.
    """
    rets = _series(realized_returns, "realized_returns")
    vars_ = _series(var_loss, "var_loss")
    if len(rets) != len(vars_) or not 0.5 < confidence < 1:
        raise ValueError("series must align and confidence must be between 0.5 and 1")
    if any(v < 0 for v in vars_):
        raise ValueError("VaR loss magnitudes cannot be negative")
    hits = [int(r < -v) for r, v in zip(rets, vars_)]
    n, x = len(hits), sum(hits)
    p = 1 - confidence
    eps = 1e-12

    def bernoulli_ll(successes: int, total: int, prob: float) -> float:
        prob = min(1 - eps, max(eps, prob))
        failures = total - successes
        return successes * log(prob) + failures * log(1 - prob)

    phat = x / n
    lr_uc = max(0.0, -2 * (bernoulli_ll(x, n, p) - bernoulli_ll(x, n, phat)))
    n00 = n01 = n10 = n11 = 0
    for prev, curr in zip(hits, hits[1:]):
        if prev == 0 and curr == 0: n00 += 1
        elif prev == 0 and curr == 1: n01 += 1
        elif prev == 1 and curr == 0: n10 += 1
        else: n11 += 1
    total0, total1 = n00 + n01, n10 + n11
    transitions = n00 + n01 + n10 + n11
    p01 = n01 / total0 if total0 else 0.0
    p11 = n11 / total1 if total1 else 0.0
    pooled = (n01 + n11) / transitions if transitions else 0.0
    ll_ind = (bernoulli_ll(n01, total0, p01) if total0 else 0.0) + (bernoulli_ll(n11, total1, p11) if total1 else 0.0)
    ll_pool = bernoulli_ll(n01 + n11, transitions, pooled) if transitions else 0.0
    lr_ind = max(0.0, -2 * (ll_pool - ll_ind))
    lr_cc = lr_uc + lr_ind
    return CoverageBacktest(n, x, n * p, lr_uc, _chi2_sf_1(lr_uc),
                            lr_ind, _chi2_sf_1(lr_ind), lr_cc, _chi2_sf_2(lr_cc))


@dataclass(frozen=True, slots=True)
class KellySizing:
    win_probability: float
    win_loss_ratio: float
    raw_kelly_fraction: float
    applied_fraction: float
    risk_capped: bool


def fractional_kelly(win_probability: float, average_win: float, average_loss: float,
                     fraction: float = 0.25, max_fraction: float = 0.01) -> KellySizing:
    """Capped fractional Kelly estimate from win probability and payoff ratio.

    This is highly estimation-sensitive. It is a sizing diagnostic, not an
    execution permission. A zero/negative edge produces zero allocation.
    """
    if not all(_finite_real(x) for x in (win_probability, average_win, average_loss, fraction, max_fraction)) or not 0 <= win_probability <= 1 or average_win <= 0 or average_loss <= 0:
        raise ValueError("probability must be [0,1] and average win/loss positive")
    if not 0 < fraction <= 1 or not 0 <= max_fraction < 1:
        raise ValueError("fraction must be (0,1] and max_fraction [0,1)")
    b = float(average_win) / float(average_loss)
    if not isfinite(b) or b <= 0:
        raise ValueError("unrepresentable win/loss payoff ratio")
    raw = float(win_probability) - (1 - float(win_probability)) / b
    if not isfinite(raw):
        raise ValueError("unrepresentable Kelly estimate")
    applied = min(max_fraction, max(0.0, raw * fraction))
    return KellySizing(win_probability, b, raw, applied, applied < max(0.0, raw * fraction))


@dataclass(frozen=True, slots=True)
class StressResult:
    scenario: str
    portfolio_return: float
    loss_fraction: float


def weighted_stress_scenario(scenario: str, asset_returns: Iterable[float],
                             weights: Iterable[float]) -> StressResult:
    """Apply an explicit scenario shock to portfolio weights; no implicit leverage."""
    shocks, alloc = list(asset_returns), list(weights)
    if not scenario.strip() or not shocks or len(shocks) != len(alloc):
        raise ValueError("scenario and equally sized non-empty shocks/weights required")
    if not all(isfinite(x) for x in shocks + alloc) or any(w < 0 for w in alloc):
        raise ValueError("shocks must be finite and weights finite/nonnegative")
    if sum(alloc) > 1 + 1e-9:
        raise ValueError("long-only weights cannot sum above 1")
    result = sum(r * w for r, w in zip(shocks, alloc))
    return StressResult(scenario, result, max(0.0, -result))


def _weekly_kelly_sensitivity(weeks, *, n, minimum_trades, point, cap, ratio_ok):
    """Delete one active UTC calendar week at a time, with a dispersion penalty.

    This descriptive stress is not a calibrated confidence interval: the
    blocks may differ in sample count, depend on each other or share regimes.
    Use net simple closed-trade proxy returns; flat trades contribute to the
    expectancy denominator but not the binary payoff Kelly estimate.
    """
    result = dict(kelly_week_blocks=len(weeks) if n <= MAX_TRADES else None,
                  kelly_uncertainty_status="insufficient_weekly_blocks",
                  weekly_block_net_expectancy_lower=None,
                  weekly_block_raw_kelly_lower=None,
                  conservative_quarter_kelly_diagnostic=0.,
                  kelly_uncertainty_method="delete-one-active-UTC-week; min of full, deletions and full minus two jackknife dispersion units; not confidence bound")
    if n > MAX_TRADES:
        return dict(result, kelly_uncertainty_status="above_diagnostic_sample_limit")
    if len(weeks) < 8:
        return result
    if not ratio_ok or point is None:
        return dict(result, kelly_uncertainty_status="insufficient_sample_or_two_sided_outcomes")
    minimum = max(30, minimum_trades)
    stats = []
    for values in weeks.values():
        win = [x for x in values if x > 0]
        loss = [-x for x in values if x < 0]
        stats.append((len(values), len(win), len(loss), fsum(win), fsum(loss)))
    total = tuple(sum(row[i] for row in stats) if i < 3 else
                  fsum(row[i] for row in stats) for i in range(5))
    if total[1]+total[2] < minimum:
        return dict(result, kelly_uncertainty_status="insufficient_sample_or_two_sided_outcomes")
    means, fractions = [], []
    try:
        for row in stats:
            count, w, l, gross_win, gross_loss = (a-b for a,b in zip(total,row))
            if not w or not l or w+l < minimum:
                return dict(result, kelly_uncertainty_status="insufficient_two_sided_after_block_deletion")
            # If subtraction lost a tiny residual payoff, do not fabricate a
            # zero loss or an infinite reward-to-risk ratio.
            if gross_win <= 0 or gross_loss <= 0:
                return dict(result, kelly_uncertainty_status="unrepresentable_block_payoff")
            means.append((gross_win-gross_loss)/count)
            fractions.append(fractional_kelly(w/(w+l), gross_win/w, gross_loss/l,
                                             fraction=.25, max_fraction=cap).raw_kelly_fraction)
        def penalized(full, estimates):
            center = mean(estimates)
            dispersion = sqrt((len(estimates)-1)/len(estimates) *
                              fsum((v-center)**2 for v in estimates))
            return min(full, min(estimates), full-2*dispersion)
        edge = penalized((total[3]-total[4])/total[0], means)
        lower = penalized(point.raw_kelly_fraction, fractions)
        if not isfinite(edge) or not isfinite(lower):
            return dict(result, kelly_uncertainty_status="unrepresentable_block_payoff")
    except (ValueError, OverflowError, ZeroDivisionError):
        return dict(result, kelly_uncertainty_status="unrepresentable_block_payoff")
    positive = edge > 0 and lower > 0
    return dict(result, weekly_block_net_expectancy_lower=edge,
                weekly_block_raw_kelly_lower=lower,
                conservative_quarter_kelly_diagnostic=min(point.applied_fraction,
                    cap, .25*lower) if positive else 0.,
                kelly_uncertainty_status="positive_sensitivity_diagnostic_only" if positive else
                    "nonpositive_or_fragile_edge")


def closed_replay_metrics(outcomes, start_day: date, end_day: date, *, minimum_days=30,
                          minimum_trades=30, kelly_cap=0.005):
    """Research-only closed-trade log-return diagnostics on a calendar-day grid.

    Outcomes are ordered (UTC exit timestamp, net log return). No-trade calendar
    days are zero. Daily marks are realized-closure proxies, not account NAV.
    No annualized ratios are emitted for short windows; no sizing authority.
    """
    if (type(start_day) is not date or type(end_day) is not date or end_day < start_day
            or not 1 <= (end_day-start_day).days+1 <= 36600
            or type(minimum_days) is not int or minimum_days < 2
            or type(minimum_trades) is not int or minimum_trades < 2
            or not _finite_real(kelly_cap) or not 0 <= kelly_cap <= 0.005):
        raise ValueError("invalid replay metrics window or sizing cap")
    logs = defaultdict(float)
    simple=[]; last=None
    weeks=defaultdict(list)
    for stamp, value in outcomes:
        if (not isinstance(stamp, datetime) or stamp.utcoffset() != timedelta(0)
                or not start_day <= stamp.date() <= end_day
                or (last is not None and stamp < last) or not _finite_real(value)):
            raise ValueError("outcome is unavailable, out of range, invalid or out of order")
        logs[stamp.date()] += float(value)
        simple.append(_simple_from_log(value))
        if len(simple) <= MAX_TRADES:
            year, week, _ = stamp.isocalendar()
            weeks[(year,week)].append(simple[-1])
        elif len(simple) == MAX_TRADES+1:
            weeks.clear()
        last=stamp
    days=(end_day-start_day).days+1
    daily=[_simple_from_log(logs[start_day+timedelta(days=i)]) for i in range(days)]
    n=len(simple)
    ratio_ok=days>=minimum_days and n>=minimum_trades
    # Short windows cannot report annualized ratios; do not extrapolate them
    # internally just to discard the result.
    risk=risk_adjusted_metrics(daily, periods_per_year=365 if ratio_ok else 1)
    wins=[x for x in simple if x>0]; losses=[-x for x in simple if x<0]
    nonflat = len(wins)+len(losses)
    conditional_win_probability = len(wins)/nonflat if nonflat else None
    # Zero-return closures contribute zero log growth for every fraction.
    # The two-outcome average-payoff proxy must condition on nonflat results.
    kelly=fractional_kelly(conditional_win_probability, mean(wins), mean(losses),
                           fraction=.25,max_fraction=kelly_cap) if wins and losses else None
    kelly_ok = ratio_ok and nonflat >= minimum_trades and kelly is not None
    trade_path=risk_adjusted_metrics(simple,periods_per_year=1) if simple else None
    cdar, cdar_status = None, "insufficient_sample"
    tail = None
    if n > MAX_TRADES:
        cdar_status = "above_diagnostic_sample_limit"
    elif n >= 20:
        cdar = conditional_drawdown_at_risk(simple, return_unit="simple_fraction", confidence=.95)
        tail = historical_tail_risk(simple, confidence=.95)
        cdar_status = "computed_closed_trade_proxy"
    result = dict(calendar_days=days,trades=n,wins=len(wins),losses=len(losses),
                win_rate=len(wins)/n if n else None,
                mean_net_trade_return=mean(simple) if simple else None,
                profit_factor=sum(wins)/sum(losses) if losses else None,
                profit_factor_status="FINITE" if losses else ("NO_LOSSES" if wins else
                    ("NO_WINS_OR_LOSSES" if n else "NO_TRADES")),
                breakevens=n-len(wins)-len(losses),
                closed_trade_cdar_95=cdar.conditional_drawdown_at_risk if cdar else None,
                closed_trade_cdar_status=cdar_status,
                closed_trade_cdar_observations=n,
                closed_trade_var_95=tail.var_loss if tail else None,
                closed_trade_expected_shortfall_95=tail.expected_shortfall if tail else None,
                closed_trade_tail_observation_mass=tail.empirical_tail_observation_mass if tail else None,
                closed_trade_tail_status=cdar_status,
                closed_trade_tail_unit="positive simple-return fraction; closed-trade proxy",
                compounded_return=risk.total_return,
                daily_closed_mark_drawdown=risk.max_drawdown,
                daily_drawdown_duration_days=risk.max_drawdown_duration,
                daily_ulcer_index=risk.ulcer_index,
                max_closed_trade_drawdown=trade_path.max_drawdown if trade_path else 0.,
                sharpe_ratio=risk.sharpe_ratio if ratio_ok else None,
                sortino_ratio=risk.sortino_ratio if ratio_ok else None,
                calmar_ratio=risk.calmar_ratio if ratio_ok else None,
                annualized_return=risk.annualized_return if ratio_ok else None,
                annualized_volatility=risk.annualized_volatility if ratio_ok else None,
                ratio_status="calendar_day_extrapolation" if ratio_ok else "insufficient_sample",
                raw_kelly_fraction=kelly.raw_kelly_fraction if kelly else None,
                quarter_kelly_diagnostic=kelly.applied_fraction if kelly_ok else 0.,
                kelly_status="research_only" if kelly_ok else "insufficient_sample_or_two_sided_outcomes",
                kelly_nonflat_observations=nonflat,
                kelly_nonflat_win_probability=conditional_win_probability,
                kelly_basis="binary average-payoff proxy conditional on nonflat closures; research only",
                periods_per_year=365,risk_free_per_period=0.,minimum_acceptable_return=0.,
                equity_basis="closed-trade unit-notional proxy; no mark-to-market or actual account equity",
                execution_authorized=False)
    result.update(_weekly_kelly_sensitivity(weeks,n=n,minimum_trades=minimum_trades,
                                           point=kelly,cap=kelly_cap,ratio_ok=ratio_ok))
    if not all(v is None or isinstance(v, str) or isfinite(v) for v in result.values()):
        raise ValueError("non-finite closed replay metric")
    return result


def _simple_from_log(value):
    try:
        result = expm1(value)
    except OverflowError as exc:
        raise ValueError("unrepresentable log return") from exc
    if not isfinite(result) or result <= -1:
        raise ValueError("nonfinite or nonpositive equity return")
    return result


# Shared research-only CDaR and sequence stress diagnostics.
from .drawdown_stress import MAX_TRADES, conditional_drawdown_at_risk, trade_sequence_stress


def covariance_shrinkage_review(paths, *, weights=None, target_daily_volatility=None):
    """Bounded aligned-return Ledoit–Wolf diagnostic at fixed signed weights.

    Scikit-learn's maximum-likelihood covariance is rescaled to the existing
    n-1 sample convention. Scaled-identity shrinkage can LOWER apparent
    risk of duplicated paths; a separate conservative envelope cannot use
    that reduction to increase reference exposure. No broker sizing or
    allocation authority. Constant data are explicitly unqualified.
    """
    if (type(paths) is not dict or len(paths)<2
            or any(type(k) is not str or not k or len(k)>128 for k in paths)
            or any(type(v) not in (list,tuple) for v in paths.values())):
        raise ValueError("named finite aligned reference paths required")
    ids=sorted(paths);n=len(paths[ids[0]]);k=len(ids)
    if n<2 or any(len(paths[name])!=n for name in ids):
        raise ValueError("equal-length reference paths required")
    if target_daily_volatility is not None and (not _finite_real(target_daily_volatility)
            or not 0<target_daily_volatility<=1):
        raise ValueError("invalid reference volatility target")
    if weights is None:
        w=[1/k]*k
    else:
        if type(weights) is not dict or set(weights)!=set(ids) or any(not _finite_real(v) for v in weights.values()):
            raise ValueError("exact finite signed weight scope required")
        w=[float(weights[name]) for name in ids]
    try:gross=fsum(abs(v) for v in w)
    except OverflowError as exc:raise ValueError("unrepresentable reference gross weight") from exc
    if not isfinite(gross) or not 0<gross<=1+1e-12:
        raise ValueError("reference gross weight must be within (0,1]")
    result=dict(status="insufficient_observations",observations=n,paths=k,
                constant_paths=None,sample_rank=None,ledoit_wolf_rank=None,
                sample_condition_number=None,ledoit_wolf_condition_number=None,
                ledoit_wolf_fraction=None,sample_daily_variance=None,fixed_diagonal_shrinkage_variance=None,
                ledoit_wolf_variance=None,conservative_daily_variance=None,sample_daily_volatility=None,
                fixed_diagonal_shrinkage_volatility=None,ledoit_wolf_volatility=None,
                conservative_daily_volatility=None,worst_alignment_volatility=None,
                target_daily_volatility=target_daily_volatility,sample_only_scale=None,
                down_only_scale=0. if target_daily_volatility is not None else None,
                gross_reference_weight=gross,weight_basis="fixed signed gross <= 1 reference",
                variance_unit="daily_simple_fraction_squared",volatility_unit="per_day_simple_fraction",
                covariance_convention="demeaned sample n-1; ML Ledoit-Wolf rescaled n/(n-1)",
                time_alignment="caller-supplied; not independently verified",
                promotion_allowed=False,execution_authorized=False)
    if n>5000 or k>128:
        return dict(result,status="above_diagnostic_sample_limit")
    if not all(_finite_real(v) and -1<v<=1e6 for name in ids for v in paths[name]):
        raise ValueError("invalid simple reference return")
    if n<30:return result
    constants=[name for name in ids if all(v==paths[name][0] for v in paths[name])]
    result["constant_paths"]=constants
    if len(constants)==k:return dict(result,status="all_paths_constant")
    try:
        import numpy as np
        from sklearn.covariance import ledoit_wolf
    except ImportError:
        return dict(result,status="optional_ml_unavailable")
    try:
        with np.errstate(over="raise",invalid="raise",divide="raise"):
            X=np.asarray([paths[name] for name in ids],dtype=float).T
            W=np.asarray(w,dtype=float);centered=X-X.mean(axis=0)
            sample=(centered.T@centered)/(n-1)
            shrunk,alpha=ledoit_wolf(X,assume_centered=False)
            shrunk=shrunk*n/(n-1)
            alpha=float(alpha)
            if not 0<=alpha<=1 or not np.isfinite(sample).all() or not np.isfinite(shrunk).all():
                return dict(result,status="unqualified_numeric")
            def condition(matrix):
                eig=np.linalg.eigvalsh(matrix)
                top=float(eig[-1]);tol=max(top*1e-12,np.finfo(float).tiny)
                if top<=0 or float(eig[0]) < -tol:return None,None
                rank=int(np.count_nonzero(eig>tol))
                return rank,top/float(eig[0]) if rank==k else None
            sample_rank,sample_cond=condition(sample);lw_rank,lw_cond=condition(shrunk)
            if sample_rank is None or lw_rank is None:
                return dict(result,status="unqualified_numeric")
            # Compute sample projection directly to avoid cancellation of
            # signed hedges. The identity-target projection is algebraically
            # identical to w'LWw without catastrophic cancellation.
            sample_var=float(np.var(centered@W,ddof=1))
            diag_var=float(np.dot(W**2,np.diag(sample)))
            identity_var=float(np.trace(sample)/k*np.dot(W,W))
            lw_var=(1-alpha)*sample_var+alpha*identity_var
            fixed_var=.75*sample_var+.25*diag_var
            conservative=max(sample_var,fixed_var,lw_var)
            worst=fsum(abs(v)*float(sd) for v,sd in zip(w,np.sqrt(np.diag(sample))))
            if not all(isfinite(v) and v>=0 for v in (sample_var,fixed_var,lw_var,conservative,worst)):
                return dict(result,status="unqualified_numeric")
            sv,fv,lv,cv=(sqrt(v) for v in (sample_var,fixed_var,lw_var,conservative))
            qualified=not any(name in constants and weight!=0 for name,weight in zip(ids,w)) and sv>0 and cv>0
            sample_scale=down_scale=None
            if target_daily_volatility is not None:
                if qualified:
                    from .adaptive_exposure import reference_volatility_scale
                    scale=reference_volatility_scale(target=target_daily_volatility,sample=sv,alternatives=(fv,lv))
                    sample_scale=scale["sample_only_scale"]
                    down_scale=scale["down_only_scale"]
                else:
                    down_scale=0.
            return dict(result,status="computed_with_constant_paths" if constants else "computed_proxy_only",
                        sample_rank=sample_rank,ledoit_wolf_rank=lw_rank,
                        sample_condition_number=sample_cond,ledoit_wolf_condition_number=lw_cond,
                        ledoit_wolf_fraction=alpha,sample_daily_variance=sample_var,
                        fixed_diagonal_shrinkage_variance=fixed_var,ledoit_wolf_variance=lw_var,
                        conservative_daily_variance=conservative,sample_daily_volatility=sv,
                        fixed_diagonal_shrinkage_volatility=fv,ledoit_wolf_volatility=lv,
                        conservative_daily_volatility=cv,worst_alignment_volatility=worst,
                        sample_only_scale=sample_scale,down_only_scale=down_scale)
    except (ValueError,FloatingPointError,OverflowError,np.linalg.LinAlgError):
        return dict(result,status="unqualified_numeric")


def shared_block_basic_lower_bounds(block_ids, vectors, *, width=None,
                                    minimum_observations=100,minimum_blocks=10,
                                    draws=5000,seed=17321):
    """Shared contiguous-block resampling, max-centered simultaneous bound.

    Caller specifies its calendar grouping and units. The result is
    nominal and descriptive, not a statistical/promotion authorization.
    """
    from itertools import groupby,islice
    from math import ceil
    from random import Random
    if (type(minimum_observations) is not int or minimum_observations<2
            or type(minimum_blocks) is not int or minimum_blocks<2
            or type(draws) is not int or not 1000<=draws<=10000
            or type(seed) is not int or not 0<=seed<=2**32-1):
        raise ValueError("invalid block review policy")
    vectors=list(islice(iter(vectors),5001));ids=list(islice(iter(block_ids),5001));n=len(vectors)
    if len(ids)!=n or n>5000:
        raise ValueError("invalid aligned block input")
    if width is None:width=len(vectors[0]) if vectors else None
    if type(width) is not int or not 1<=width<=192:
        raise ValueError("invalid contrast width")
    if any(len(v)!=width or any(not _finite_real(x) for x in v) for v in vectors):
        raise ValueError("invalid aligned contrast vector")
    blocks=[];seen=set()
    for key,indices in groupby(range(n),key=ids.__getitem__):
        try:
            if key is None or key in seen:
                raise ValueError("noncontiguous or missing block")
            seen.add(key)
        except TypeError as exc:
            raise ValueError("invalid block identifier") from exc
        ix=list(indices)
        blocks.append((len(ix),[fsum(vectors[j][i] for j in ix) for i in range(width)]))
    k=len(blocks)
    means=[fsum(b[1][i] for b in blocks)/n if n else None for i in range(width)]
    critical=None
    if n>=minimum_observations and k>=minimum_blocks:
        rng=Random(seed);errors=[]
        for _ in range(draws):
            sample=[blocks[rng.randrange(k)] for _ in range(k)]
            denom=sum(v[0] for v in sample)
            errors.append(max(fsum(v[1][i] for v in sample)/denom-means[i] for i in range(width)))
        critical=max(0.,sorted(errors)[ceil(.95*draws)-1])
    return dict(observations=n,blocks=k,draws=draws if critical is not None else 0,seed=seed,
                critical=critical,means=means,
                lowers=[v-critical if critical is not None else None for v in means],
                nominal_familywise_confidence=.95,execution_authorized=False)
