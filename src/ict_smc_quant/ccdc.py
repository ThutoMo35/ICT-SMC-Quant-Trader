"""Research-only CCDC pair, central-tendency, volatility-smile and VaR diagnostics."""
from collections import Counter
from dataclasses import dataclass
from math import erfc, isfinite, log, prod, sqrt
from statistics import mean, median, pstdev
from typing import Sequence


@dataclass(frozen=True)
class CentralTendency:
    count: int
    arithmetic_mean: float
    median: float
    modes: tuple[float, ...]
    mode_frequency: int
    geometric_mean: float | None
    harmonic_mean: float | None
    weighted_mean: float | None
    trimmed_mean: float
    trim_fraction: float
    midrange: float
    geometric_mean_status: str
    harmonic_mean_status: str


@dataclass(frozen=True)
class PairScan:
    symbol_a: str
    symbol_b: str
    observations: int
    correlation: float
    beta_b_on_a: float
    spread_zscore: float
    spread_mean: float
    spread_std: float
    spread_central_tendency: CentralTendency
    half_life_bars: float | None
    adf_residual_t: float | None
    adf_critical_5pct_approx: float
    cointegration_screen: str
    relationship_state: str
    caveats: tuple[str, ...]


@dataclass(frozen=True)
class VaRBacktest:
    observations: int
    confidence: float
    expected_breaches: float
    breaches: int
    breach_rate: float
    kupiec_lr: float
    kupiec_p_value: float
    coverage_result: str


@dataclass(frozen=True)
class VolatilitySmile:
    points: int
    atm_iv: float | None
    downside_iv: float | None
    upside_iv: float | None
    downside_skew: float | None
    upside_skew: float | None
    shape: str
    note: str


def summarize_central_tendency(
    values: Sequence[float],
    *,
    weights: Sequence[float] | None = None,
    trim_fraction: float = 0.10,
) -> CentralTendency:
    """Return common central-tendency measures for finite numeric observations.

    Geometric and harmonic means are undefined for any non-positive input.
    Weighted mean is None unless explicit non-negative weights are supplied.
    Modes are exact-value modes; a constant/no-repeat sample is reported as
    having no mode rather than treating every observation as modal.
    """
    if not values:
        raise ValueError("at least one observation is required")
    data = [float(value) for value in values]
    if any(not isfinite(value) for value in data):
        raise ValueError("observations must be finite")
    if not 0 <= trim_fraction < 0.5:
        raise ValueError("trim_fraction must be in [0, 0.5)")
    if weights is not None:
        w = [float(weight) for weight in weights]
        if len(w) != len(data) or any(not isfinite(x) or x < 0 for x in w):
            raise ValueError("weights must be finite, non-negative and aligned")
        if sum(w) <= 0:
            raise ValueError("weights must have a positive total")

    counts = Counter(data)
    highest = max(counts.values())
    modes = tuple(sorted(value for value, frequency in counts.items()
                         if frequency == highest)) if highest > 1 else ()
    positive = all(value > 0 for value in data)
    geometric = prod(data) ** (1 / len(data)) if positive else None
    harmonic = len(data) / sum(1 / value for value in data) if positive else None
    ordered = sorted(data)
    trim_count = int(len(ordered) * trim_fraction)
    trimmed = ordered[trim_count:len(ordered) - trim_count] if trim_count else ordered
    weighted = (sum(value * weight for value, weight in zip(data, w)) / sum(w)
                if weights is not None else None)
    return CentralTendency(
        count=len(data),
        arithmetic_mean=mean(data),
        median=median(data),
        modes=modes,
        mode_frequency=highest if modes else 0,
        geometric_mean=geometric,
        harmonic_mean=harmonic,
        weighted_mean=weighted,
        trimmed_mean=mean(trimmed),
        trim_fraction=trim_fraction,
        midrange=(min(data) + max(data)) / 2,
        geometric_mean_status="defined" if positive else "undefined_non_positive_observation",
        harmonic_mean_status="defined" if positive else "undefined_non_positive_observation",
    )


def _corr(x: Sequence[float], y: Sequence[float]) -> float:
    mx, my = mean(x), mean(y)
    dx, dy = [v - mx for v in x], [v - my for v in y]
    den = sqrt(sum(v * v for v in dx) * sum(v * v for v in dy))
    if den == 0:
        raise ValueError("correlation undefined for a constant series")
    return sum(a * b for a, b in zip(dx, dy)) / den


def _ols(x: Sequence[float], y: Sequence[float]) -> tuple[float, float]:
    mx, my = mean(x), mean(y)
    den = sum((v - mx) ** 2 for v in x)
    if den <= 1e-18:
        raise ValueError("hedge ratio undefined")
    beta = sum((a - mx) * (b - my) for a, b in zip(x, y)) / den
    return my - beta * mx, beta


def _adf_t(res: Sequence[float]) -> float | None:
    """ADF(1) residual t-stat with intercept; approximate screen, not formal p-value."""
    if len(res) < 35:
        return None
    y = [res[i] - res[i - 1] for i in range(1, len(res))]
    yy, xx, lag = y[1:], res[1:-1], y[:-1]
    my, mx, ml = mean(yy), mean(xx), mean(lag)
    yc, xc, lc = ([v - my for v in yy], [v - mx for v in xx],
                  [v - ml for v in lag])
    sxx, sll = sum(v * v for v in xc), sum(v * v for v in lc)
    sxl = sum(a * b for a, b in zip(xc, lc))
    syx, syl = sum(a * b for a, b in zip(yc, xc)), sum(a * b for a, b in zip(yc, lc))
    det = sxx * sll - sxl * sxl
    if abs(det) < 1e-18:
        return None
    b = (syx * sll - syl * sxl) / det
    c = (syl * sxx - syx * sxl) / det
    e = [yc[i] - b * xc[i] - c * lc[i] for i in range(len(yc))]
    dof = len(e) - 3
    if dof <= 0:
        return None
    se = sqrt((sum(v * v for v in e) / dof) * sll / det) if det > 0 else 0
    return b / se if se > 0 else None


def scan_pair(
    symbol_a: str,
    symbol_b: str,
    prices_a: Sequence[float],
    prices_b: Sequence[float],
    *,
    min_correlation: float = 0.70,
    z_entry: float = 2.0,
    spread_weights: Sequence[float] | None = None,
    trim_fraction: float = 0.10,
) -> PairScan:
    """Synchronized chronological closed bars; full-sample beta is diagnostic only."""
    if symbol_a == symbol_b or len(prices_a) != len(prices_b) or len(prices_a) < 30:
        raise ValueError("distinct symbols and >=30 aligned observations required")
    if any(not isfinite(float(v)) or v <= 0 for v in (*prices_a, *prices_b)):
        raise ValueError("prices must be finite and positive")
    a, b = [log(float(v)) for v in prices_a], [log(float(v)) for v in prices_b]
    ra, rb = ([a[i] - a[i - 1] for i in range(1, len(a))],
              [b[i] - b[i - 1] for i in range(1, len(b))])
    corr = _corr(ra, rb)
    _, beta = _ols(a, b)
    spread = [v - beta * u for u, v in zip(a, b)]
    central = summarize_central_tendency(
        spread, weights=spread_weights, trim_fraction=trim_fraction
    )
    sm, sd = central.arithmetic_mean, pstdev(spread)
    if sd <= 1e-12:
        raise ValueError("spread variance too small")
    z = (spread[-1] - sm) / sd
    previous_sd = pstdev(spread[:-1])
    phi = (_corr(spread[:-1], spread[1:]) *
           (pstdev(spread[1:]) / previous_sd)) if previous_sd else 0
    half = -log(2) / log(phi) if 0 < phi < 1 else None
    adf = _adf_t(spread)
    critical = -3.34 if len(spread) < 100 else -3.04
    coint = ("provisional_stationarity_support" if adf is not None and adf < critical
             else "not_established")
    state = ("relationship_unproven" if coint != "provisional_stationarity_support"
             else "weak_return_correlation" if abs(corr) < min_correlation
             else "inside_entry_band" if abs(z) < z_entry
             else "divergence_candidate_requires_confirmation")
    return PairScan(
        symbol_a, symbol_b, len(a), corr, beta, z, sm, sd, central, half, adf,
        critical, coint, state, (
            "Correlation is association, not causation or cointegration.",
            "ADF cutoff is approximate; use MacKinnon Engle-Granger critical values for formal inference.",
            "Full-sample beta is look-ahead diagnostic only; replay must estimate beta from past data.",
            "Central-tendency summaries are descriptive; geometric/harmonic means are undefined for non-positive spreads.",
            "Z-score is not a trade instruction; validate costs, liquidity, stability and out-of-sample economics.",
        )
    )


def var_backtest(realized_losses: Sequence[float], var_limits: Sequence[float],
                 *, confidence: float = .99) -> VaRBacktest:
    """Kupiec unconditional-coverage LR test; exceptions are realized loss > VaR."""
    if not realized_losses or len(realized_losses) != len(var_limits) or not 0 < confidence < 1:
        raise ValueError("aligned non-empty inputs and confidence in (0,1) required")
    if any(not isfinite(float(v)) for v in (*realized_losses, *var_limits)) or any(v < 0 for v in var_limits):
        raise ValueError("finite losses and non-negative VaR required")
    n = len(realized_losses)
    q = 1 - confidence
    k = sum(x > v for x, v in zip(realized_losses, var_limits))
    ph = k / n
    term = lambda count, p: 0.0 if count == 0 else count * log(p)
    lr = max(0.0, -2 * ((term(k, q) + term(n-k, 1-q)) -
                        (term(k, ph) + term(n-k, 1-ph))))
    pv = erfc(sqrt(lr / 2))
    return VaRBacktest(n, confidence, n*q, k, k/n, lr, pv,
                       "coverage_not_rejected" if pv >= .05 else "coverage_rejected")


def summarize_volatility_smile(strikes: Sequence[float], implied_vols: Sequence[float],
                               *, spot: float) -> VolatilitySmile:
    """Strike/moneyness IV diagnostic from supplied option-chain data only."""
    if len(strikes) != len(implied_vols) or len(strikes) < 3 or spot <= 0:
        raise ValueError("spot and >=3 aligned strike/IV points required")
    if any(k <= 0 for k in strikes) or any(iv <= 0 or not isfinite(iv) for iv in implied_vols):
        raise ValueError("strikes and IVs must be finite and positive")
    pts = sorted((k/spot, iv) for k, iv in zip(strikes, implied_vols))
    atm = min(pts, key=lambda p: abs(p[0]-1))[1]
    d, u = ([iv for m, iv in pts if m < .95],
            [iv for m, iv in pts if m > 1.05])
    dv, uv = (mean(d) if d else None, mean(u) if u else None)
    shape = ("downside_skew_or_smirk" if dv is not None and uv is not None and dv > uv
             else "smile" if dv is not None and uv is not None and dv > atm and uv > atm
             else "upside_skew" if dv is not None and uv is not None and uv > dv
             else "insufficient_wings")
    return VolatilitySmile(
        len(pts), atm, dv, uv, dv-atm if dv is not None else None,
        uv-atm if uv is not None else None, shape,
        "Options-only: market IV varies by strike/expiry versus flat-vol Black-Scholes assumption. Never infer an options signal for spot/perpetuals without options data."
    )


def symbol_discovery_report() -> dict:
    """Candidate hypotheses only; not a live market scan or measured correlation ranking."""
    return {
        "status": "candidate_universe_only_no_live_market_scan",
        "mt5_candidates": [
            {"pair": ["EURUSD", "GBPUSD"], "hypothesis": "shared USD factor; test correlation and cointegration"},
            {"pair": ["AUDUSD", "NZDUSD"], "hypothesis": "regional/commodity sensitivity; test regime breaks"},
            {"pair": ["XAUUSD", "XAGUSD"], "hypothesis": "precious-metals relative value; normalize contract risk"},
            {"pair": ["US500", "NAS100"], "hypothesis": "equity beta/sector composition divergence"},
        ],
        "binance_usdm_candidates": [
            {"pair": ["BTCUSDT", "ETHUSDT"], "hypothesis": "broad crypto factor; include funding and breakdown risk"},
            {"pair": ["SOLUSDT", "AVAXUSDT"], "hypothesis": "L1 ecosystem relative value; high idiosyncratic risk"},
            {"pair": ["BNBUSDT", "ETHUSDT"], "hypothesis": "large-cap ecosystem relative value; test stability"},
        ],
        "filters": [
            "contract/quote compatibility", "synchronized closed bars", "liquidity and volume",
            "spread/slippage/funding/swap", "rolling correlation and beta stability",
            "cointegration and half-life", "causal estimation and unseen holdout",
        ],
        "video_concepts": [
            "same-sector pairs and spread subtraction", "net-of-cost returns and unseen holdout",
            "strike-dependent implied-volatility smile/skew vs flat Black-Scholes volatility",
            "VaR breach backtest and Kupiec coverage test",
        ],
        "central_tendency": [
            "arithmetic_mean", "median", "mode", "geometric_mean", "harmonic_mean",
            "weighted_mean", "trimmed_mean", "midrange",
        ],
        "safety": "research only; no broker, account, position or order APIs; no baseline/risk-policy changes",
    }
