"""Research-only linear exposure calculations in a common account currency.

Not a venue margin model or execution authorization. The original algebraic
formulas use exact intermediates so overflow or cancellation cannot fabricate
a margin, stress or sizing result. A nonrepresentable result is rejected.
"""
from fractions import Fraction
from math import fsum, isfinite, log, log1p

from .research_numbers import finite_research_float, finite_research_result


def _exact(*values):
    return tuple(Fraction(finite_research_float(v)) for v in values)


def _require_positive(*values):
    if not all(v > 0 for v in values):
        raise ValueError("positive finite values required")


def _series(values):
    try:
        return [finite_research_float(v) for v in values]
    except TypeError as exc:
        raise ValueError("invalid sample") from exc


def positive(*values):
    _require_positive(*_exact(*values))


def margin_snapshot(equity, gross_notional, used_margin, maintenance, reserved=0):
    equity, gross, used, maintenance, reserved = _exact(
        equity, gross_notional, used_margin, maintenance, reserved)
    _require_positive(equity)
    if min(gross, used, maintenance, reserved) < 0:
        raise ValueError("invalid exposure")
    locked = used+reserved
    return dict(effective_leverage=finite_research_result(gross/equity),
                free_margin=finite_research_result(equity-locked),
                utilization=finite_research_result(locked/equity),
                margin_level_pct=finite_research_result(100*equity/used) if used else None,
                excess_liquidity=finite_research_result(equity-maintenance),
                execution_authorized=False)


def risk_notional(equity, risk_fraction, stop_fraction, cost_fraction):
    equity, risk, stop, cost = _exact(equity, risk_fraction, stop_fraction, cost_fraction)
    _require_positive(equity, risk, stop)
    if risk > 1 or cost < 0:
        raise ValueError("invalid risk")
    return finite_research_result(equity*risk/(stop+cost))


def linear_stress(equity, signed_notionals, shocks, maintenance, extra_cost=0):
    equity, maintenance, extra_cost = _exact(equity, maintenance, extra_cost)
    _require_positive(equity)
    n = _series(signed_notionals)
    s = _series(shocks)
    if len(n) != len(s) or min(maintenance, extra_cost) < 0 or any(v < -1 for v in s):
        raise ValueError("invalid scenario")
    stressed = equity+sum(Fraction(a)*Fraction(b) for a, b in zip(n, s))-extra_cost
    return dict(stressed_equity=finite_research_result(stressed),
                maintenance_surplus=finite_research_result(stressed-maintenance),
                maintenance_breach=stressed <= maintenance,
                execution_authorized=False)


def pip_value(units, pip_size, quote_to_account):
    units, pip_size, conversion = _exact(units, pip_size, quote_to_account)
    _require_positive(units, pip_size, conversion)
    return finite_research_result(units*pip_size*conversion)


def covered_forward(spot, base_rate, quote_rate, years):
    spot, base_rate, quote_rate, years = _exact(spot, base_rate, quote_rate, years)
    _require_positive(spot)
    if years < 0:
        raise ValueError("invalid rates")
    base_factor, quote_factor = 1+base_rate*years, 1+quote_rate*years
    _require_positive(base_factor, quote_factor)
    return finite_research_result(spot*quote_factor/base_factor)


def parkinson_variance(highs, lows):
    h, l = _series(highs), _series(lows)
    if not h or len(h) != len(l):
        raise ValueError("invalid sample")
    terms = []
    for a, b in zip(h, l):
        _require_positive(a, b)
        if a < b:
            raise ValueError("invalid range")
        # log1p retains precision for nearly equal prices. For extreme positive
        # ratios that overflow, subtract finite logs instead of logging Inf.
        relative = (a-b)/b
        log_range = log1p(relative) if isfinite(relative) else log(a)-log(b)
        terms.append(log_range**2/(4*len(h)*log(2)))
    return finite_research_result(fsum(terms))


def ewma_variance(previous_variance, previous_return, decay=.94):
    variance, ret, decay = _exact(previous_variance, previous_return, decay)
    if variance < 0 or not 0 < decay < 1:
        raise ValueError("invalid variance")
    return finite_research_result(decay*variance+(1-decay)*ret**2)


def recovery_gain(drawdown):
    drawdown, = _exact(drawdown)
    if not 0 <= drawdown < 1:
        raise ValueError("invalid drawdown")
    return finite_research_result(drawdown/(1-drawdown))
