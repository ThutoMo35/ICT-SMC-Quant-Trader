"""Simulation-only risk gate. No broker authorization or execution capability."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

@dataclass(frozen=True)
class Limits:
    trade_fraction: float
    daily_loss_fraction: float
    drawdown_fraction: float
    gross_leverage: float
    max_age_seconds: float

@dataclass(frozen=True)
class Snapshot:
    account: str
    observed_at: datetime
    equity: float
    daily_start_equity: float
    peak_equity: float
    reserved_loss: float
    gross_notional: float
    free_margin: float
    healthy: bool
    kill_switch: bool

@dataclass(frozen=True)
class Proposal:
    account: str
    side: str
    entry: float
    stop: float
    quantity: float
    multiplier: float
    fx_to_account: float
    cost_and_gap_reserve: float
    required_margin: float

def evaluate(p: Proposal, s: Snapshot, limits: Limits, now: datetime, *, mode: str):
    """Return rejection reasons; empty tuple permits simulation only.
    Inputs must originate from a trusted reconciled simulator, not an LLM.
    No atomic reservation or broker execution is implemented here.
    """
    if mode != "simulation": return ("execution_disabled",)
    if not s.account or p.account != s.account: return ("account_mismatch",)
    if s.healthy is not True or s.kill_switch is not False: return ("unhealthy_or_killed",)
    if now.utcoffset()!=timedelta(0) or s.observed_at.utcoffset()!=timedelta(0): return ("invalid_clock",)
    values=(*vars(limits).values(),s.equity,s.daily_start_equity,s.peak_equity,s.reserved_loss,s.gross_notional,s.free_margin,p.entry,p.stop,p.quantity,p.multiplier,p.fx_to_account,p.cost_and_gap_reserve,p.required_margin)
    if any(type(x) not in (int,float) or not isfinite(x) or x<0 for x in values): return ("invalid_numeric",)
    if not all(0<x<=1 for x in (limits.trade_fraction,limits.daily_loss_fraction,limits.drawdown_fraction)) or min(limits.gross_leverage,limits.max_age_seconds,s.equity,s.daily_start_equity,s.peak_equity,p.entry,p.stop,p.quantity,p.multiplier,p.fx_to_account,p.required_margin)<=0: return ("invalid_bounds",)
    if not 0<=(now-s.observed_at).total_seconds()<=limits.max_age_seconds: return ("stale_snapshot",)
    if p.side not in ("buy","sell") or not (p.stop<p.entry if p.side=="buy" else p.stop>p.entry): return ("invalid_stop",)
    units = p.quantity * p.multiplier * p.fx_to_account
    if not isfinite(units) or units <= 0:
        return ("invalid_exposure",)
    loss = abs(p.entry - p.stop) * units + p.cost_and_gap_reserve
    notional = p.entry * units
    if not all(isfinite(x) for x in (loss,notional)): return ("overflow",)
    if not all(isfinite(v) for v in (s.gross_notional + notional, s.equity * limits.gross_leverage)):
        return ("overflow",)
    reasons=[]
    if loss>s.equity*limits.trade_fraction: reasons.append("trade_risk")
    if max(0,s.daily_start_equity-s.equity)+s.reserved_loss+loss>=s.daily_start_equity*limits.daily_loss_fraction: reasons.append("daily_loss")
    if max(0,s.peak_equity-s.equity)+s.reserved_loss+loss>=s.peak_equity*limits.drawdown_fraction: reasons.append("drawdown")
    if s.gross_notional+notional>s.equity*limits.gross_leverage: reasons.append("leverage")
    if p.required_margin>s.free_margin: reasons.append("margin")
    return tuple(reasons)
