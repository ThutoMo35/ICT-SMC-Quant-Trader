"""Research diagnostics only; never authorize execution."""
from math import isfinite
from statistics import mean

def capital_review(*, probability_lower, win_r, loss_r, risk_cap,
                   kelly_fraction, stress_loss_r, stress_budget,
                   gross_leverage, leverage_cap):
    values = (probability_lower, win_r, loss_r, risk_cap, kelly_fraction,
              stress_loss_r, stress_budget, gross_leverage, leverage_cap)
    if not all(isfinite(x) for x in values):
        raise ValueError("nonfinite risk inputs")
    if not (0 <= probability_lower <= 1 and win_r > 0 and loss_r > 0
            and 0 < risk_cap <= 1 and 0 <= kelly_fraction <= 1
            and stress_loss_r >= loss_r and 0 < stress_budget <= 1
            and gross_leverage >= 0 and leverage_cap > 0):
        raise ValueError("invalid risk inputs")
    # Payoffs are net of costs, expressed per unit of proposed risk.
    p = probability_lower
    kelly = max(0., p/loss_r - (1-p)/win_r)
    cap = min(risk_cap, kelly_fraction*kelly, stress_budget/stress_loss_r)
    if gross_leverage > leverage_cap:
        cap = 0.
    return {"risk_fraction_ceiling": cap, "kelly_fraction_full": kelly,
            "status": "shadow_review" if cap > 0 else "abstain",
            "execution_authorized": False}

def expected_shortfall(losses, confidence=.95):
    x = sorted(losses, reverse=True)
    if not x or not all(isfinite(v) for v in x) or not 0 < confidence < 1:
        raise ValueError("invalid loss sample")
    mass = len(x)*(1-confidence)
    if mass < 1:
        raise ValueError("insufficient tail observations")
    n = int(mass)
    return (sum(x[:n]) + ((mass-n)*x[n] if n<len(x) else 0))/mass
