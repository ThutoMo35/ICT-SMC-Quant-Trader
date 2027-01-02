"""Research-only mathematics. No order, sizing or authorization interface.

Default group statistics are descriptive. Market outcomes are dependent and
selection-biased; do not interpret these as causal/predictive significance.
"""
from collections import Counter
from datetime import datetime
from math import isfinite, sqrt
from typing import Mapping

import numpy as np

MATH_DIAGNOSTIC_VERSION = "mathematical-diagnostics-v1"


def _groups(labels, outcomes, *, multivariate):
    labels = list(labels)
    if any(not isinstance(g, str) or not g.strip() for g in labels):
        raise ValueError("nonempty named groups required")
    y = np.asarray(outcomes, dtype=float)
    if (y.ndim != (2 if multivariate else 1) or len(y) != len(labels)
            or not np.isfinite(y).all()):
        raise ValueError("finite observations matching group labels required")
    if not multivariate:
        y = y[:, None]
    p = y.shape[1]
    groups = sorted(set(labels))
    n, k = len(y), len(groups)
    counts = Counter(labels)
    if n > 50000 or p > 64 or k > 128 or p < (2 if multivariate else 1) or k < 2 or min(counts.values()) < max(2, p + 1):
        raise ValueError("at least two groups; each group needs >= max(2, outcomes+1) observations")
    if n - k < p:
        raise ValueError("insufficient residual degrees of freedom")
    center = y.mean(axis=0)
    y = y - center
    scale = y.std(axis=0)
    if not np.isfinite(scale).all() or (scale == 0).any():
        raise ValueError("constant or nonfinite response variance")
    y = y / scale
    gidx = np.asarray([groups.index(g) for g in labels])
    return labels, y, gidx, groups, counts


def _ss(y, idx, k):
    h = np.zeros((y.shape[1], y.shape[1]))
    e = np.zeros_like(h)
    overall = y.mean(axis=0)
    for group in range(k):
        a = y[idx == group]
        m = a.mean(axis=0)
        diff = m - overall
        h += len(a) * np.outer(diff, diff)
        residual = a - m
        e += residual.T @ residual
    return h, e


def _f(y, idx, k):
    h, e = _ss(y, idx, k)
    den = float(e[0, 0]) / (len(y) - k)
    num = float(h[0, 0]) / (k - 1)
    return num / den if den else float("inf")


def _pillai(y, idx, k):
    h, e = _ss(y, idx, k)
    return float(np.trace(np.linalg.solve(h + e, h)))


def _block_permutation(labels, y, idx, k, statistic, observed, *, block_ids, repetitions, seed):
    # Explicit exchangeability approval is validated by caller; this is not
    # a test that the proposed blocks really are independent/exchangeable.
    blocks = list(block_ids)
    if len(blocks) != len(labels) or any(not isinstance(b, str) or not b for b in blocks):
        raise ValueError("named blocks aligned to observations required")
    spans = []
    for i, block in enumerate(blocks):
        if i == 0 or block != blocks[i-1]:
            if any(block == old for old, *_ in spans):
                raise ValueError("block IDs must be contiguous and unique")
            spans.append((block, i, i+1, int(idx[i])))
        else:
            b, start, _, group = spans[-1]
            if group != idx[i]:
                raise ValueError("each block must have one fixed group label")
            spans[-1] = (b, start, i+1, group)
    sizes = {stop-start for _, start, stop, _ in spans}
    block_labels = np.asarray([group for _, _, _, group in spans])
    if len(sizes) != 1 or min(Counter(block_labels).values()) < 2 or len(set(block_labels)) != k:
        raise ValueError("equal length exchangeable blocks; >=2 blocks in every group required")
    if isinstance(repetitions, bool) or not isinstance(repetitions, int) or not 99 <= repetitions <= 20000:
        raise ValueError("permutation repetitions must be an integer from 99 to 20000")
    rng = np.random.default_rng(seed)
    size = next(iter(sizes))
    exceedances = 0
    for _ in range(repetitions):
        perm = np.repeat(rng.permutation(block_labels), size)
        exceedances += statistic(y, perm, k) >= observed - 1e-12
    return {"permutation_p": (exceedances+1)/(repetitions+1),
            "permutations": repetitions, "seed": seed,
            "block_count": len(spans), "block_size": size,
            "inference": "conditional_exchangeable_blocks_monte_carlo",
            "caution": "exchangeability must be justified independently; serial dependence, nonstationarity, unequal variance and multiple testing can invalidate inference"}


def group_comparison(labels, outcomes, *, multivariate=False, block_ids=None,
                     assume_exchangeable_blocks=False, permutations=999, seed=17):
    """One-way ANOVA F/eta², or one-way MANOVA Pillai's trace.
    Pass explicit temporal block IDs AND exchangeability assumption to obtain
    a block-label permutation p-value. Otherwise returns no p-value.
    No asymptotic market p-values are reported.
    """
    labels, y, idx, groups, counts = _groups(labels, outcomes, multivariate=multivariate)
    k, p = len(groups), y.shape[1]
    h, e = _ss(y, idx, k)
    if np.linalg.matrix_rank(e) != p or np.linalg.cond(e) > 1e10:
        raise ValueError("within-group response covariance is singular or ill-conditioned")
    stat_fn = _pillai if multivariate else _f
    observed = stat_fn(y, idx, k)
    result = {"version": MATH_DIAGNOSTIC_VERSION, "test": "MANOVA_Pillai" if multivariate else "ANOVA_F",
              "statistic": observed, "sample_size": len(y), "outcome_dimension": p,
              "group_counts": dict(counts), "df_between": k-1, "df_residual": len(y)-k,
              "permutation_p": None, "inference": "descriptive_only",
              "caution": "No predictive or causal evidence; historical data can be dependent and selected."}
    if multivariate:
        result["pillai_upper_bound"] = min(p, k-1)
    else:
        result["eta_squared"] = float(h[0,0] / (h[0,0] + e[0,0]))
    if not isfinite(observed) or observed < 0 or (multivariate and observed > min(p,k-1) + 1e-9):
        raise ValueError("unstable statistic")
    if block_ids is not None or assume_exchangeable_blocks:
        if not assume_exchangeable_blocks or block_ids is None:
            raise ValueError("inference requires explicit block IDs and exchangeability assumption")
        result.update(_block_permutation(labels, y, idx, k, stat_fn, observed,
            block_ids=block_ids, repetitions=permutations, seed=seed))
    return result


def risk_inequality_diagnostics(*, projected_loss, loss_budget, projected_drawdown,
                                drawdown_cap, estimated_round_trip_cost, cost_cap,
                                estimated_net_reward, minimum_reward_risk):
    """Report policy-consistency inequalities; not a risk-governor decision.
    Amounts share currency units; drawdown values share units (fraction).
    Thresholds must be fixed outside evaluation and actual sizing is not implied.
    """
    vals = (projected_loss, loss_budget, projected_drawdown, drawdown_cap,
            estimated_round_trip_cost, cost_cap, estimated_net_reward, minimum_reward_risk)
    if any(isinstance(v, bool) or not isfinite(v) for v in vals):
        raise ValueError("finite explicit numeric bounds required")
    if not (projected_loss > 0 and loss_budget >= 0 and 0 <= projected_drawdown <= 1
            and 0 <= drawdown_cap <= 1 and 0 <= estimated_round_trip_cost
            and 0 <= cost_cap and minimum_reward_risk > 0):
        raise ValueError("invalid nonnegative risk bounds or units")
    margins = {"projected_loss_le_budget": loss_budget-projected_loss,
               "projected_drawdown_le_cap": drawdown_cap-projected_drawdown,
               "estimated_cost_le_cap": cost_cap-estimated_round_trip_cost,
               "net_reward_ge_minimum_rr_times_loss": estimated_net_reward-minimum_reward_risk*projected_loss}
    if not all(isfinite(v) for v in margins.values()):
        raise ValueError("nonfinite margins")
    return {"margins": margins, "satisfied": sorted(k for k,v in margins.items() if v >= 0),
            "violated": sorted(k for k,v in margins.items() if v < 0),
            "scope": "descriptive research; no execution permission"}


def set_diagnostics(required, observed, prohibited):
    """Research-only sets of separately established evidence predicates."""
    if any(isinstance(x, (str, bytes)) for x in (required, observed, prohibited)):
        raise ValueError("explicit collections of named predicates required")
    required, observed, prohibited = (set(x) for x in (required, observed, prohibited))
    if not required or any(not isinstance(x,str) or not x for x in required|observed|prohibited):
        raise ValueError("nonempty required named predicates; explicit evidence required")
    if required & prohibited:
        raise ValueError("conflicting declared requirements")
    return {"intersection": sorted(required & observed), "union": sorted(required | observed),
            "missing_required": sorted(required-observed), "unexpected": sorted(observed-required),
            "prohibited_observed": sorted(observed & prohibited),
            "scope": "descriptive research; no execution permission"}


def causal_vector_trajectory(samples, *, as_of, feature_scales):
    """Backward finite differences along observed feature trajectory, NOT a
    recovered global vector field. Timestamps/availability are timezone-aware;
    scales must be fixed in advance (feature-unit normalization).
    Samples are triples (event timestamp, available_at, {feature: value}).
    """
    def aware(t): return isinstance(t,datetime) and t.utcoffset() is not None
    if not aware(as_of) or not feature_scales:
        raise ValueError("timezone-aware cutoff and predeclared scales required")
    if any(not isinstance(k,str) or not k or isinstance(feature_scales[k],bool)
           or not isfinite(feature_scales[k]) or feature_scales[k] <= 0 for k in feature_scales):
        raise ValueError("positive finite scale for every named feature required")
    keys = sorted(feature_scales)
    samples = list(samples)
    if len(samples) < 2:
        raise ValueError("at least two observed states required")
    result = []
    last = None
    for ts, available, values in samples:
        if not aware(ts) or not aware(available) or not ts <= available <= as_of:
            raise ValueError("unavailable or invalid state")
        if set(values) != set(keys) or any(isinstance(values[k],bool) or not isfinite(values[k]) for k in keys):
            raise ValueError("finite complete feature schema required")
        state = np.array([values[k]/feature_scales[k] for k in keys], dtype=float)
        if not np.isfinite(state).all():
            raise ValueError("nonfinite scaled state")
        if last is not None:
            prev_ts, prev_available, prev_state = last
            dt = (ts-prev_ts).total_seconds()
            if dt <= 0 or available < prev_available:
                raise ValueError("strict event chronology and monotone availability required")
            velocity = (state-prev_state)/dt
            magnitude = float(np.linalg.norm(velocity))
            if not np.isfinite(velocity).all() or not isfinite(magnitude):
                raise ValueError("nonfinite gradient")
            result.append({"timestamp": ts.isoformat(), "available_at": available.isoformat(),
                           "interval_seconds": dt, "velocity_per_second": dict(zip(keys,map(float,velocity))),
                           "magnitude": magnitude})
        last = ts, available, state
    return {"version": MATH_DIAGNOSTIC_VERSION, "states":len(samples), "trajectory":result,
            "method":"causal observed backward differences; no interpolation, global field or predictive inference"}
