"""Leakage-aware validation primitives for financial time series."""
from __future__ import annotations

from dataclasses import dataclass
from math import erf, exp, isfinite, log, sqrt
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
    An embargo removes observations immediately after each test window from
    later training windows. No random shuffling is performed.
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
    stride = step or test_size
    if stride < 1:
        raise ValueError("step must be >= 1")
    folds = []
    test_start = min_train_size
    while test_start < n_samples:
        test_stop = min(test_start + test_size, n_samples)
        test = tuple(range(test_start, test_stop))
        purged, embargoed, train = [], [], []
        embargo_start = max(0, test_start - embargo)
        embargo_stop = min(n_samples, test_stop + embargo)
        for i in range(test_start):
            if ends[i] >= test_start:
                purged.append(i)
            elif embargo and embargo_start <= i < embargo_stop:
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


def binary_brier_score(probabilities: Iterable[float], labels: Iterable[int]) -> float:
    p, y = list(probabilities), list(labels)
    if not p or len(p) != len(y):
        raise ValueError("probabilities and labels must have equal non-zero length")
    if any(not isfinite(x) or not 0 <= x <= 1 for x in p):
        raise ValueError("probabilities must be finite and in [0, 1]")
    if any(x not in (0, 1) for x in y):
        raise ValueError("labels must be binary")
    return sum((a - b) ** 2 for a, b in zip(p, y)) / len(p)


def expected_calibration_error(probabilities: Iterable[float], labels: Iterable[int],
                               bins: int = 10) -> float:
    p, y = list(probabilities), list(labels)
    if not p or len(p) != len(y) or bins < 1:
        raise ValueError("invalid calibration inputs")
    if any(not isfinite(x) or not 0 <= x <= 1 for x in p):
        raise ValueError("probabilities must be finite and in [0, 1]")
    if any(x not in (0, 1) for x in y):
        raise ValueError("labels must be binary")
    total = len(p)
    error = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        indices = [i for i, value in enumerate(p)
                   if lo <= value < hi or (b == bins - 1 and value == 1)]
        if indices:
            confidence = sum(p[i] for i in indices) / len(indices)
            accuracy = sum(y[i] for i in indices) / len(indices)
            error += len(indices) / total * abs(confidence - accuracy)
    return error


def deflated_sharpe_ratio(observed_sharpe: float, n_observations: int,
                          trials: int, skew: float = 0.0,
                          kurtosis: float = 3.0) -> float:
    """Approximate probabilistic Sharpe against a multiple-testing hurdle.

    This is a transparent approximation, not a substitute for a full
    Deflated Sharpe Ratio implementation with effective independent trials.
    kurtosis is non-excess kurtosis.
    """
    vals = (observed_sharpe, skew, kurtosis)
    if not all(isfinite(x) for x in vals) or n_observations < 2 or trials < 1 or kurtosis < 1:
        raise ValueError("invalid DSR inputs")
    if trials == 1:
        benchmark = 0.0
    else:
        # Expected maximum of N approximately standard-normal trials.
        from statistics import NormalDist
        nd = NormalDist()
        benchmark = nd.inv_cdf(1 - 1 / trials) * sqrt(max(1e-12, 1 - 0.5772156649 / max(2.0, log(trials))))
    variance = (1 - skew * observed_sharpe + ((kurtosis - 1) / 4) * observed_sharpe ** 2) / (n_observations - 1)
    if variance <= 0:
        raise ValueError("Sharpe sampling variance is non-positive")
    z = (observed_sharpe - benchmark) / sqrt(variance)
    return 0.5 * (1 + erf(z / sqrt(2)))
