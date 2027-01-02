"""Finite-number contract for standalone research diagnostics, not execution."""
from math import isfinite
from numbers import Real


def finite_research_float(value):
    if not isinstance(value, Real) or isinstance(value, bool):
        raise ValueError("finite real risk input required")
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("unrepresentable risk input") from exc
    if not isfinite(result):
        raise ValueError("nonfinite risk inputs")
    return result


def finite_research_result(value):
    """Reject nonfinite and nonzero-but-underflowed diagnostic quantities."""
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("unrepresentable research result") from exc
    if not isfinite(result) or (value != 0 and result == 0):
        raise ValueError("unrepresentable research result")
    return result
