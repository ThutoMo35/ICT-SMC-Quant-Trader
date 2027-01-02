"""Closed-trade compounded-proxy drawdown diagnostics. No sizing or execution.

Inputs are ordered, nonoverlapping net returns on a common wealth basis,
not dollars, percentage points, trade PnL or R multiples. Outputs are positive
fractions (0.10 means 10% drawdown), not predicted losses or account marks.
"""
from dataclasses import dataclass
from itertools import islice
from math import ceil, expm1, floor, isfinite, log1p
from numbers import Real
from random import Random

VERSION = "closed-return-drawdown-stress-v1"
MIN_STRESS_TRADES = 30
MAX_TRADES = 5000
MAX_REPLICATIONS = 10000


def _logs(values, return_unit, *, minimum):
    if return_unit not in ("simple_fraction", "log_return"):
        raise ValueError("explicit return_unit must be simple_fraction or log_return")
    data = list(islice(iter(values), MAX_TRADES + 1))
    if not minimum <= len(data) <= MAX_TRADES:
        raise ValueError(f"require {minimum}–{MAX_TRADES} ordered net returns")
    if any(isinstance(x, bool) or not isinstance(x, Real) for x in data):
        raise ValueError("returns must be finite real numbers")
    try:
        data = [float(x) for x in data]
    except (OverflowError, ValueError):
        raise ValueError("returns must be finite real numbers") from None
    if not all(isfinite(x) for x in data):
        raise ValueError("returns must be finite real numbers")
    if return_unit == "simple_fraction" and any(x <= -1 for x in data):
        raise ValueError("simple returns must be strictly greater than -1")
    logs = [log1p(x) if return_unit == "simple_fraction" else x for x in data]
    if any(abs(x) > 700 for x in logs):
        raise ValueError("return exceeds numerical research envelope")
    return logs


def _log_grid(logs):
    """Exact common dyadic grid for the already converted binary64 logs.

    All denominators are powers of two. Scale once per input, not once
    per Monte Carlo path. Integer gap arithmetic cannot erase a small
    loss at a large peak or a residual on recovery.
    """
    ratios = [ret.as_integer_ratio() for ret in logs]
    denominator = max(d for _, d in ratios)
    return [n * (denominator // d) for n, d in ratios], denominator


def _drawdowns(logs):
    units, denominator = _log_grid(logs)
    gap = 0
    for ret in units:
        gap = max(0, gap - ret)
        yield -expm1(-gap / denominator)


def _max_drawdown_units(units, denominator):
    gap = max_gap = 0
    for ret in units:
        gap -= ret
        if gap < 0:
            gap = 0
        elif gap > max_gap:
            max_gap = gap
    return -expm1(-max_gap / denominator)


def _nearest_rank(values, q):
    """Empirical inverse-CDF percentile (no interpolation)."""
    ordered = sorted(values)
    return ordered[max(0,ceil(q*len(ordered))-1)]


@dataclass(frozen=True, slots=True)
class ConditionalDrawdownRisk:
    observations: int
    confidence: float
    drawdown_at_risk: float
    conditional_drawdown_at_risk: float
    max_drawdown: float
    empirical_tail_observation_mass: float
    return_unit: str
    drawdown_unit: str = "positive_fraction"
    method: str = "empirical time-point drawdowns with fractional worst-tail weighting"
    execution_authorized: bool = False


def conditional_drawdown_at_risk(returns, *, return_unit, confidence=.95):
    """CDaR = mean of worst (1-confidence) drawdown distribution mass.
    Drawdowns sampled at each trade closure on compounded equity from 1.
    Distinct from ES of returns or tail max drawdowns across paths. A partial
    final tail observation receives fractional weight. No p-value or CI.
    """
    if isinstance(confidence,bool) or not isinstance(confidence,Real) or not .5 < confidence < 1:
        raise ValueError("confidence must be a finite number between 0.5 and 1")
    confidence = float(confidence)
    if not .5 < confidence < 1:
        raise ValueError("confidence must be a finite number between 0.5 and 1")
    logs = _logs(returns,return_unit,minimum=20)
    mass = (1.-confidence)*len(logs)
    if mass < 1.-1e-10:
        raise ValueError("insufficient observations for one empirical tail drawdown")
    if abs(mass-round(mass)) < 1e-10:
        mass=float(round(mass))
    dds=list(_drawdowns(logs))
    worst=sorted(dds,reverse=True)
    whole=floor(mass)
    part=mass-whole
    tail=sum(worst[:whole])+(part*worst[whole] if part else 0.)
    return ConditionalDrawdownRisk(len(logs),float(confidence),
        _nearest_rank(dds,float(confidence)),tail/mass,worst[0],mass,return_unit)


def _distribution(values):
    ordered=sorted(values)
    n=len(ordered)
    def q(p):return ordered[max(0,ceil(p*n)-1)]
    return {"p50_max_drawdown":q(.5),"p95_max_drawdown":q(.95),
            "p99_max_drawdown":q(.99),"worst_max_drawdown":ordered[-1],
            "mean_max_drawdown":sum(ordered)/n}


def trade_sequence_stress(returns, *, return_unit, seed=17, replications=10000, block_size=5):
    """Compare independent permutation without replacement versus moving-block
    bootstrap with replacement (non-wrapping contiguous blocks). Both paths
    have original trade count. Permutation keeps original return multiset and
    terminal compounded return; moving blocks preserve within-block ordering
    and may change terminal return. Neither is predictive or a risk guarantee.
    """
    if type(seed) is not int or not 0<=seed<=2**32-1:
        raise ValueError("seed must be a uint32 integer")
    if type(replications) is not int or not 1000<=replications<=MAX_REPLICATIONS:
        raise ValueError("replications must be integer in 1000–10000; default 10000 each method")
    logs=_logs(returns,return_unit,minimum=MIN_STRESS_TRADES)
    n=len(logs)
    if type(block_size) is not int or not 2<=block_size<=n//4:
        raise ValueError("block size must be integer >=2 with at least four blocks per path")
    units, denominator = _log_grid(logs)
    seed_block=seed^0x9E3779B9
    rng=Random(seed)
    block_rng=Random(seed_block)
    perm_stats=[];block_stats=[]
    for _ in range(replications):
        draw=units.copy();rng.shuffle(draw)
        perm_stats.append(_max_drawdown_units(draw, denominator))
        block=[]
        while len(block)<n:
            a=block_rng.randrange(n-block_size+1)
            block.extend(units[a:a+min(block_size,n-len(block))])
        block_stats.append(_max_drawdown_units(block, denominator))
    return {"version":VERSION,"observations":n,"return_unit":return_unit,
            "drawdown_unit":"positive_fraction","replications_per_method":replications,
            "seed_shuffle":seed,"seed_block":seed_block,"block_size":block_size,
            "observed_max_drawdown":_max_drawdown_units(units, denominator),
            "trade_permutation":_distribution(perm_stats),
            "moving_block_bootstrap":_distribution(block_stats),
            "method":"empirical nearest-rank quantiles of max fractional drawdown",
            "assumptions":"net ordered nonoverlapping trades; compounded closure proxy only; shuffle removes serial dependence; moving blocks approximate local dependence; no mark-to-market, regime or liquidity extrapolation",
            "execution_authorized":False}
