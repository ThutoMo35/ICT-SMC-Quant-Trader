"""Leakage-aware validation primitives for financial time series."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import erfc, exp, frexp, fsum, hypot, isfinite, ldexp, log, sqrt
from numbers import Integral, Real
from typing import Iterable, Sequence


@dataclass(frozen=True, slots=True)
class WalkForwardFold:
    train_indices: tuple[int, ...]
    test_indices: tuple[int, ...]
    purged_indices: tuple[int, ...]
    embargoed_indices: tuple[int, ...]


def purged_walk_forward(
    n_samples: int,
    *,
    min_train_size: int,
    test_size: int,
    label_end_indices: Sequence[int] | None = None,
    embargo: int = 0,
    step: int | None = None,
) -> tuple[WalkForwardFold, ...]:
    """Expanding-window walk-forward splits with label-overlap purging.

    label_end_indices[i] is the final observation consumed by label i. The
    training sample is purged when its label interval reaches the test window.
    For strictly past-only training, embargo is a gap BEFORE each test.
    A training label must also finish before that gap. Unlike symmetric
    purged K-fold, no future rows are ever used in training.
    """
    if n_samples < 1 or min_train_size < 1 or test_size < 1 or embargo < 0:
        raise ValueError("invalid walk-forward dimensions")
    if min_train_size >= n_samples:
        raise ValueError("min_train_size must be smaller than n_samples")
    ends = list(label_end_indices) if label_end_indices is not None else list(range(n_samples))
    if len(ends) != n_samples or any(not isinstance(x, int) for x in ends):
        raise ValueError("label_end_indices must contain one integer per sample")
    if any(x < i or x >= n_samples for i, x in enumerate(ends)):
        raise ValueError("each label end must be >= its sample index and < n_samples")
    stride = test_size if step is None else step
    if stride < 1:
        raise ValueError("step must be >= 1")
    folds = []
    test_start = min_train_size
    while test_start < n_samples:
        test_stop = min(test_start + test_size, n_samples)
        test = tuple(range(test_start, test_stop))
        purged, embargoed, train = [], [], []
        embargo_start = max(0, test_start - embargo)
        for i in range(test_start):
            if ends[i] >= test_start:
                purged.append(i)
            elif embargo and ends[i] >= embargo_start:
                embargoed.append(i)
            else:
                train.append(i)
        if train:
            folds.append(WalkForwardFold(tuple(train), test, tuple(purged), tuple(embargoed)))
        test_start += stride
    return tuple(folds)


def spread_adjusted_return(direction: int, entry_mid: float, exit_mid: float,
                            entry_spread: float, exit_spread: float,
                            fee_rate: float = 0.0) -> float:
    """Net simple return using half-spread at entry/exit and proportional fees."""
    vals = (entry_mid, exit_mid, entry_spread, exit_spread, fee_rate)
    if not all(isfinite(x) for x in vals) or entry_mid <= 0 or exit_mid <= 0:
        raise ValueError("prices must be positive and all inputs finite")
    if direction not in {-1, 1} or min(entry_spread, exit_spread, fee_rate) < 0:
        raise ValueError("invalid direction, spread or fee")
    entry = entry_mid + direction * entry_spread / 2
    exit_ = exit_mid - direction * exit_spread / 2
    if entry <= 0 or exit_ <= 0:
        raise ValueError("spread-adjusted prices must be positive")
    gross = direction * (exit_ - entry) / entry
    return gross - 2 * fee_rate


def _binary_inputs(probabilities, labels):
    p, y = list(probabilities), list(labels)
    if not p or len(p) != len(y):
        raise ValueError("probabilities and labels must have equal non-zero length")
    try:
        valid = all(isinstance(x, Real) and not isinstance(x, bool) and
                    isfinite(x) and 0 <= x <= 1 for x in p)
    except (TypeError, OverflowError):
        valid = False
    if not valid:
        raise ValueError("probabilities must be finite real numbers in [0, 1]")
    if any(not isinstance(x, Integral) or isinstance(x, bool) or x not in (0,1) for x in y):
        raise ValueError("labels must be binary integers")
    return [float(x) for x in p], [int(x) for x in y]


def _positive_class_bins(p, y, bins):
    from bisect import bisect_right
    if type(bins) is not int or not 1 <= bins <= 100:
        raise ValueError("bins must be an integer between 1 and 100")
    boundaries = [i/bins for i in range(1,bins)]
    counts = [0]*bins
    sums = [0.]*bins
    positives = [0]*bins
    for probability, label in zip(p,y):
        i = bisect_right(boundaries,probability)
        counts[i] += 1
        sums[i] += probability
        positives[i] += label
    records=[]
    for i,count in enumerate(counts):
        forecast = sums[i]/count if count else None
        observed = positives[i]/count if count else None
        records.append(dict(lower=i/bins, upper=(i+1)/bins, count=count,
            mean_probability=forecast, observed_positive_rate=observed,
            absolute_gap=abs(forecast-observed) if count else None))
    return records


def binary_brier_score(probabilities: Iterable[float], labels: Iterable[int]) -> float:
    p,y = _binary_inputs(probabilities,labels)
    return fsum((a-b)**2 for a,b in zip(p,y))/len(p)


def expected_calibration_error(probabilities: Iterable[float], labels: Iterable[int],
                               bins: int = 10) -> float:
    """Positive-class equal-width ECE (not top-label confidence ECE)."""
    p,y = _binary_inputs(probabilities,labels)
    rows = _positive_class_bins(p,y,bins)
    return fsum(row["count"]*row["absolute_gap"] for row in rows if row["count"])/len(p)


def binary_reliability_report(probabilities, labels):
    """Fixed-bin, resolved-label reliability diagnostic; never fit or promote.

    Report empirical positive-class frequency, not merely confidence or
    entropy. Counts expose sparse bins; no iid calibration guarantee.
    """
    from .sequence_intelligence import binary_entropy_summary
    p,y = _binary_inputs(probabilities,labels)
    if len(p) > 50000:
        raise ValueError("bounded reliability sample required")
    rows = _positive_class_bins(p,y,10)
    n = len(p)
    for row in rows:
        row["status"] = ("empty" if not row["count"] else
                         "sparse" if row["count"] < 10 else "descriptive")
    supported = sum(row["count"] for row in rows if row["count"]>=10)
    confident = [(v,label) for v,label in zip(p,y) if v<=.2 or v>=.8]
    high_count = len(confident)
    high_errors = sum(int(v>=.8)!=label for v,label in confident)
    enough = n>=30
    both = len(set(y))==2
    status = ("insufficient_observations" if not enough else
              "descriptive_only_single_class" if not both else
              "descriptive_only_sparse_bins" if supported<n else "descriptive_only")
    entropy = binary_entropy_summary(p)
    return dict(status=status,observations=n,both_classes_present=both,
                observed_positive_rate=fsum(y)/n,bins=rows,
                supported_bin_observations=supported,minimum_bin_observations=10,
                classwise_ece=fsum(r["count"]*r["absolute_gap"] for r in rows if r["count"])/n if enough else None,
                brier_score=binary_brier_score(p,y),
                mean_normalized_entropy=entropy["mean_normalized_entropy"],
                high_confidence_threshold=.8,high_confidence_count=high_count,
                high_confidence_errors=high_errors,
                high_confidence_error_rate=high_errors/high_count if enough and high_count>=10 else None,
                method="positive-class fixed deciles; empirical frequencies and binary entropy; no fitted calibrator",
                calibration_verified=False,promotion_allowed=False,execution_authorized=False)


def _sharpe_scalar(value):
    """Accept real finite inputs, never booleans or implicit strings."""
    try:
        if isinstance(value, Real) and not isinstance(value, bool) and isfinite(value):
            v = float(value)
            if isfinite(v):
                return v
    except (TypeError, OverflowError, ValueError):
        pass
    raise ValueError("invalid or unrepresentable Sharpe input")


def _sharpe_observations(n):
    if type(n) is not int or n < 2:
        raise ValueError("invalid observations")
    _sharpe_scalar(n)
    return n


def _sharpe_variance(observed, skew, kurtosis):
    """Exact arithmetic on validated binary64 inputs prevents cancellation.

    The population/sample-central-moment convention requires Pearson's
    inequality (non-excess kurtosis >= skewness squared + 1). Allow only
    a tiny relative rounding tolerance for empirically computed moments.
    A nonpositive implied sampling variance remains undefined.
    """
    s, g, k = map(Fraction, (observed, _sharpe_scalar(skew), _sharpe_scalar(kurtosis)))
    lower = 1 + g*g
    if k < 1 or lower-k > max(lower, k) * Fraction(16 * 2**-52):
        raise ValueError("incompatible non-excess kurtosis and skewness")
    variance = 1-g*s+(k-1)*s*s/4
    if variance <= 0:
        raise ValueError("nonpositive Sharpe sampling variance")
    return variance


def _finite_sharpe_result(value):
    try:
        result = float(value)
    except OverflowError:
        raise ValueError("unrepresentable Sharpe diagnostic result") from None
    if not isfinite(result):
        raise ValueError("unrepresentable Sharpe diagnostic result")
    return result


def probabilistic_sharpe_ratio(observed_sharpe: float, n_observations: int,
                              benchmark: float=0., skew: float=0., kurtosis: float=3.) -> float:
    """Bailey/López de Prado nonannualized per-period Sharpe approximation.

    Kurtosis is non-excess. Independent-observation/asymptotic assumptions
    matter; this is not a probability of future profit or permission.
    """
    s, b = map(_sharpe_scalar, (observed_sharpe, benchmark))
    n = _sharpe_observations(n_observations)
    variance = _sharpe_variance(s, skew, kurtosis)
    gap = Fraction(s)-Fraction(b)
    # Compute z² without overflowing an intermediate squared Sharpe, or
    # losing a small positive variance to cancellation. If z² exceeds
    # binary64 range, the Gaussian tail is already below representable mass.
    try:
        magnitude = sqrt(float(gap*gap*(n-1)/variance))
    except OverflowError:
        return 1.0 if gap > 0 else 0.0
    z = -magnitude if gap < 0 else magnitude
    return .5*erfc(-z/sqrt(2))


def expected_max_sharpe(trials, trial_sharpe_std, *, null_mean=0.):
    """Expected maximum approximation of comparable Gaussian null trials."""
    from statistics import NormalDist
    sd, mu = map(_sharpe_scalar, (trial_sharpe_std, null_mean))
    if type(trials) is not int or not 1<=trials<=10_000_000 or sd<0:
        raise ValueError("invalid multiple-testing inputs")
    if trials==1:return mu
    g=.5772156649015329
    nd=NormalDist()
    factor=(1-g)*nd.inv_cdf(1-1/trials)+g*nd.inv_cdf(1-1/(trials*exp(1.)))
    return _finite_sharpe_result(Fraction(mu)+Fraction(sd)*Fraction(factor))


def deflated_sharpe_ratio(observed_sharpe: float, n_observations: int,
                          trials: int, skew: float=0., kurtosis: float=3.,
                          *, trial_sharpe_std: float|None=None) -> float:
    """Published DSR approximation using the per-period null trial dispersion.

    If trial dispersion is absent, use the zero-skill IID approximation
    1/sqrt(T-1), not an unscaled standard-normal maximum. Production-quality
    comparison should supply aligned trial dispersion explicitly and account
    for dependence. No annualized Sharpe inputs or capital authority.
    """
    n = _sharpe_observations(n_observations)
    sd=1/sqrt(n-1) if trial_sharpe_std is None else trial_sharpe_std
    benchmark=expected_max_sharpe(trials,sd)
    return probabilistic_sharpe_ratio(observed_sharpe,n,benchmark,skew,kurtosis)


def minimum_track_record_length(observed_sharpe,n_benchmark=0.,skew=0.,kurtosis=3.,confidence=.95):
    """IID approximation to periods needed for PSR >= confidence, null if SR <= hurdle."""
    from math import ceil
    from statistics import NormalDist
    s, b, conf = map(_sharpe_scalar, (observed_sharpe, n_benchmark, confidence))
    if not .5 < conf < 1:
        raise ValueError("invalid track record inputs")
    variance = _sharpe_variance(s, skew, kurtosis)
    if s<=b:return None
    gap = Fraction(s)-Fraction(b)
    periods = 1+variance*(Fraction(NormalDist().inv_cdf(conf))/gap)**2
    _finite_sharpe_result(periods)
    return max(2,ceil(periods))


def _scaled_periodic(values):
    """Power-of-two normalization preserves meaningful variation at tiny scales."""
    x = list(values)
    if len(x) < 2 or not all(isfinite(v) for v in x):
        raise ValueError("invalid periodic returns")
    scale = max(abs(v) for v in x)
    if scale == 0:
        return x
    exponent = frexp(scale)[1]
    return [ldexp(v, -exponent) for v in x]


def _period_sharpe(values):
    from statistics import mean, stdev
    x = _scaled_periodic(values)
    sd = stdev(x)
    return _finite_sharpe_result(mean(x)/sd) if sd > 0 else None


def _period_moments(values):
    """Non-excess population central moments, computed without mean absorption.

    Center relative to an observed anchor on the normalized scale first.
    This retains one-ULP differences when the mean of the original values
    rounds to one endpoint, and avoids a subnormal standard deviation.
    """
    from statistics import mean, pstdev
    x = _scaled_periodic(values)
    offsets = [v-x[0] for v in x]
    mu, sd = mean(offsets), pstdev(offsets)
    if sd <= 0:
        raise ValueError("undefined periodic moments")
    z = [(v-mu)/sd for v in offsets]
    g = mean(v**3 for v in z)
    k = mean(v**4 for v in z)
    # Standardized real observations have non-excess kurtosis >= 1;
    # remove only arithmetic roundoff at that boundary.
    if 1-16*2**-52 <= k < 1:
        k = 1.0
    return g, k


def _aligned_trials(paths):
    if not isinstance(paths,dict) or len(paths)<2 or any(not isinstance(k,str) or not k for k in paths):
        raise ValueError("at least two named strategy paths required")
    x={k:list(v) for k,v in paths.items()}
    if len({len(v) for v in x.values()})!=1 or not x or len(next(iter(x.values())))<2:
        raise ValueError("aligned equal-length paths required")
    try:
        valid = all(isinstance(r, Real) and not isinstance(r, bool) and
                    isfinite(r) and -1 < r <= 1e6
                    for v in x.values() for r in v)
    except (TypeError, OverflowError):
        valid = False
    if not valid:
        raise ValueError("invalid or unrepresentable simple account-proxy returns")
    return {k:[float(r) for r in v] for k,v in x.items()}


def cscv_overfitting(paths,*,blocks=8):
    """CSCV on a fixed aligned return matrix (NOT purged model-training CPCV).

    Split equal contiguous blocks; choose best training Sharpe on half,
    compare its rank on complement. Average ties explicitly. Undefined
    strategies invalidate a partition rather than silently selecting a subset.
    """
    from itertools import combinations
    from statistics import mean
    from math import isclose
    x=_aligned_trials(paths); n=len(next(iter(x.values())))
    if type(blocks) is not int or blocks<4 or blocks>12 or blocks%2 or n%blocks or n//blocks<2:
        raise ValueError("even equal-sized CSCV blocks required")
    width=n//blocks;ids=tuple(x);parts=[];invalid=0;ties=0
    for train_blocks in combinations(range(blocks),blocks//2):
        t=set(train_blocks);tr=[i for b in t for i in range(b*width,(b+1)*width)]
        te=[i for b in range(blocks) if b not in t for i in range(b*width,(b+1)*width)]
        a={k:_period_sharpe(x[k][i] for i in tr) for k in ids}
        z={k:_period_sharpe(x[k][i] for i in te) for k in ids}
        if any(v is None for v in [*a.values(),*z.values()]):
            invalid+=1;continue
        best=max(a.values());winners=[k for k in ids if isclose(a[k],best,rel_tol=1e-12,abs_tol=1e-12)]
        ties+=int(len(winners)>1)
        ranks=[]
        for k in winners:
            r=z[k]
            tied=sum(isclose(v,r,rel_tol=1e-12,abs_tol=1e-12) for v in z.values())
            less=sum(v<r and not isclose(v,r,rel_tol=1e-12,abs_tol=1e-12) for v in z.values())
            ranks.append((less+(tied+1)/2)/(len(ids)+1))
        parts.append(dict(train_blocks=list(train_blocks),winners=winners,rank_percentiles=ranks,
            below_median=mean(r<.5 for r in ranks),median_or_worse=mean(r<=.5 for r in ranks),
            loss_fraction=mean(z[k]<0 for k in winners)))
    return dict(blocks=blocks,periods=n,trials=len(ids),valid_partitions=len(parts),invalid_partitions=invalid,
        tied_train_partitions=ties,probability_of_backtest_overfitting=mean(p["below_median"] for p in parts) if parts and not invalid else None,
        median_or_worse_fraction=mean(p["median_or_worse"] for p in parts) if parts and not invalid else None,
        selected_negative_oos_sharpe_fraction=mean(p["loss_fraction"] for p in parts) if parts and not invalid else None,
        status="diagnostic_only" if parts and not invalid else "undefined_partition",
        partitions=parts,execution_authorized=False)


def _covariance_stress(paths):
    """Evaluate the same predeclared aligned *daily closure proxies*.

    All paths receive fixed equal weight; no model selection or capital
    allocation. Portfolio variance is w'Σw, computed from the weighted
    period series rather than constructing a potentially singular matrix.
    Compare it with a diagonal covariance target, a fixed 25% diagonal
    shrinkage, and a 50% blend toward perfect positive comovement. These
    convex covariance mixtures hold marginal sample variances fixed.
    """
    from statistics import stdev
    from sys import float_info
    from .risk_advanced import historical_tail_risk, covariance_shrinkage_review
    ids = sorted(paths)
    n = len(paths[ids[0]])
    k = len(ids)
    result = dict(status="insufficient_observations", observations=n,
                  paths=k, constant_paths=None,
                  basis="equal-weight daily closed-return proxy, not account NAV",
                  return_unit="simple_fraction", volatility_unit="per_day_simple_fraction",
                  diagonal_shrinkage_fraction=.25, comovement_stress_fraction=.5,
                  sample_daily_volatility=None, diagonal_volatility=None,
                  diagonal_shrink_25pct_volatility=None,
                  halfway_comovement_stress_volatility=None,
                  perfect_positive_comovement_volatility=None,
                  empirical_equal_weight_var_95=None,
                  empirical_equal_weight_expected_shortfall_95=None,
                  empirical_tail_observation_mass=None, data_driven_shrinkage=None,
                  time_alignment="caller-supplied common calendar grid; no independent verification",
                  limitation="fixed equal weights; no actual NAV, missing-data coverage, leverage, stress P&L or trading authority inferred",
                  promotion_allowed=False, execution_authorized=False)
    if n < 30:
        return result
    if n > 5000 or k > 128:
        return dict(result, status="above_diagnostic_sample_limit")
    sd = [stdev(paths[name]) for name in ids]
    constants = [name for name in ids if all(v == paths[name][0] for v in paths[name])]
    result["constant_paths"] = constants
    if len(constants) == k:
        return dict(result, status="all_paths_constant")
    # Unlike Sharpe, covariance/volatility has units and cannot simply be
    # normalized away in the reported receipt. Do not mislabel varying
    # subnormal-dispersion paths as constant or publish rounded zero risk.
    if any(name not in constants and v < float_info.min for name, v in zip(ids, sd)):
        return dict(result, status="unqualified_numeric")
    # Daily rebalance proxy, not a claim these strategies could be traded
    # concurrently or that the same capital was ever allocated this way.
    equal = [fsum(paths[name][i]/k for name in ids) for i in range(n)]
    sample = stdev(equal)
    diagonal = hypot(*(v/k for v in sd))
    perfect = fsum(v/k for v in sd)
    shrunk = hypot(sqrt(.75)*sample, sqrt(.25)*diagonal)
    stressed = hypot(sqrt(.5)*sample, sqrt(.5)*perfect)
    tail = historical_tail_risk(equal)
    return dict(result, status="computed_with_constant_paths" if constants else "computed_proxy_only",
                sample_daily_volatility=sample, diagonal_volatility=diagonal,
                diagonal_shrink_25pct_volatility=shrunk,
                halfway_comovement_stress_volatility=stressed,
                perfect_positive_comovement_volatility=perfect,
                empirical_equal_weight_var_95=tail.var_loss,
                empirical_equal_weight_expected_shortfall_95=tail.expected_shortfall,
                empirical_tail_observation_mass=tail.empirical_tail_observation_mass,
                data_driven_shrinkage=covariance_shrinkage_review(paths))


def selection_bias_report(paths,*,blocks=8):
    """Conservative raw-trial-count stress on comparable daily closed-return paths."""
    from statistics import stdev
    x=_aligned_trials(paths);n=len(next(iter(x.values())))
    result=dict(status="unqualified",observations=n,raw_trial_count=len(x),
                dependence_verified=False,promotion_allowed=False,execution_authorized=False,
                covariance_stress=_covariance_stress(x))
    if n<30:return dict(result,reason="insufficient_observations")
    if len({tuple(v) for v in x.values()})!=len(x):return dict(result,reason="duplicate_trial_paths")
    sr={k:_period_sharpe(v) for k,v in x.items()}
    if any(v is None for v in sr.values()):return dict(result,reason="constant_trial")
    winner=min(sr,key=lambda k:(-sr[k],k))
    sd=stdev(sr.values());benchmark=expected_max_sharpe(len(x),sd)
    skew,kurt=_period_moments(x[winner])
    psr=probabilistic_sharpe_ratio(sr[winner],n,0,skew,kurt)
    dsr=deflated_sharpe_ratio(sr[winner],n,len(x),skew,kurt,trial_sharpe_std=sd)
    try:pbo=cscv_overfitting(x,blocks=blocks)
    except ValueError:pbo=dict(status="undefined_partition",probability_of_backtest_overfitting=None,execution_authorized=False)
    p=pbo["probability_of_backtest_overfitting"]
    passes=sr[winner]>0 and dsr>=.95 and p is not None and p<=.25 and pbo["median_or_worse_fraction"]<=.25
    return dict(result,status="diagnostic_screen_pass" if passes else "unqualified",
        reason="selection_stress_only_not_promotion",winner=winner,period_sharpes=sr,
        trial_sharpe_std=sd,expected_max_null_sharpe=benchmark,winner_skew=skew,winner_nonexcess_kurtosis=kurt,
        psr_vs_zero=psr,deflated_sharpe_probability=dsr,
        minimum_periods_iid_approx=minimum_track_record_length(sr[winner],benchmark,skew,kurt),
        cscv=pbo,trial_count_assumption="all raw named trials; independence unproven",
        limitation="model-based diagnostic; serial/cross-trial dependence and untouched holdout still require separate validation")


def bundled_selection_bias_audit():
    """Versioned prior-viewed development audit, never today's decision evidence."""
    from importlib.resources import files
    import json
    data=json.loads(files("ict_smc_quant").joinpath("resources/selection_bias_audit.json").read_text(encoding="utf-8"))
    if data.get("prior_viewed_development") is not True or data.get("execution_authorized") is not False:
        raise ValueError("invalid diagnostic receipt")
    return data
