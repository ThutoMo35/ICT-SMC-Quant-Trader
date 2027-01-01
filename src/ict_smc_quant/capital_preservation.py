"""Research diagnostics only; never authorize execution."""
from fractions import Fraction
from math import isfinite
from numbers import Real


def _finite_float(value):
    if not isinstance(value, Real) or isinstance(value, bool):
        raise ValueError("finite real risk input required")
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError("unrepresentable risk input") from exc
    if not isfinite(result):
        raise ValueError("nonfinite risk inputs")
    return result


def capital_review(*, probability_lower, win_r, loss_r, risk_cap,
                   kelly_fraction, stress_loss_r, stress_budget,
                   gross_leverage, leverage_cap):
    """Offline sizing ceiling in units of proposed risk (net reward/loss R).

    Full Kelly is nonnegative here but not itself a permissible allocation.
    None of these estimates authenticates an account or grants order authority.
    """
    (p, win_r, loss_r, risk_cap, kelly_fraction, stress_loss_r, stress_budget,
     gross_leverage, leverage_cap) = map(
        _finite_float, (probability_lower, win_r, loss_r, risk_cap,
                        kelly_fraction, stress_loss_r, stress_budget,
                        gross_leverage, leverage_cap))
    if not (0 <= p <= 1 and win_r > 0 and loss_r > 0
            and 0 < risk_cap <= 1 and 0 <= kelly_fraction <= 1
            and stress_loss_r >= loss_r and 0 < stress_budget <= 1
            and gross_leverage >= 0 and leverage_cap > 0):
        raise ValueError("invalid risk inputs")

    # Compute using exact representations of the validated finite floats.
    # Individual divisions can overflow even when their difference is finite.
    p = Fraction(p)
    kelly = max(Fraction(0), p / Fraction(loss_r) - (1-p) / Fraction(win_r))
    cap = min(Fraction(risk_cap), Fraction(kelly_fraction)*kelly,
              Fraction(stress_budget)/Fraction(stress_loss_r))
    if gross_leverage > leverage_cap:
        cap = Fraction(0)
    try:
        full, ceiling = float(kelly), float(cap)
    except OverflowError as exc:
        raise ValueError("unrepresentable Kelly diagnostic") from exc
    return {"risk_fraction_ceiling": ceiling, "kelly_fraction_full": full,
            "status": "shadow_review" if ceiling > 0 else "abstain",
            "execution_authorized": False}


def expected_shortfall(losses, confidence=.95):
    """Signed expected loss over the worst empirical tail, in input units.

    Gains can be negative losses. Require at least one full observation's
    probability mass, and fractionally weight the next observation.
    Confidence uses its decimal float spelling (e.g. 0.9 means 90%).
    """
    try:
        x = sorted((_finite_float(v) for v in losses), reverse=True)
    except TypeError as exc:
        raise ValueError("invalid loss sample") from exc
    confidence = _finite_float(confidence)
    if not x or not 0 < confidence < 1:
        raise ValueError("invalid loss sample")
    # Decimal confidence avoids a false insufficient-tail decision for
    # 10 * (1 - 0.9). Exact accumulation avoids intermediate overflow:
    # the signed tail average is bounded by the finite input extrema.
    mass = len(x)*(1-Fraction(str(confidence)))
    if mass < 1:
        raise ValueError("insufficient tail observations")
    n = int(mass)
    total = sum(Fraction(v) for v in x[:n])
    part = mass-n
    if part:
        total += part*Fraction(x[n])
    return float(total/mass)
