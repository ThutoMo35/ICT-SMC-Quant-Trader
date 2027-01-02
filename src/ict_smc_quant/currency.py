"""Research-only currency conversion; no execution authorization."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import re

def currency(code: str) -> str:
    code = code.strip().upper()
    if not re.fullmatch(r"[A-Z]{3,8}", code):
        raise ValueError("invalid currency identifier")
    return code

def detect_pair(symbol: str, known_codes: set[str]) -> tuple[str, str]:
    symbol = symbol.upper().replace("/", "").replace("-", "")
    matches = [(a, b) for a in known_codes for b in known_codes
               if a != b and a + b == symbol]
    if len(matches) != 1:
        raise ValueError("unknown or ambiguous instrument; require metadata")
    return matches[0]

@dataclass(frozen=True)
class FXRate:
    base: str
    quote: str
    rate: Decimal
    observed_at: datetime
    available_at: datetime
    source: str

def convert(amount: Decimal, base: str, quote: str, rates: list[FXRate],
            as_of: datetime, max_age: timedelta) -> Decimal:
    base, quote = currency(base), currency(quote)
    if not amount.is_finite() or as_of.utcoffset() is None or max_age <= timedelta(0):
        raise ValueError("invalid conversion request")
    if base == quote:
        return amount
    edges = {}
    for r in rates:
        a, b = currency(r.base), currency(r.quote)
        if (a == b or not r.source.strip() or not r.rate.is_finite() or r.rate <= 0
            or r.observed_at.utcoffset() is None or r.available_at.utcoffset() is None):
            raise ValueError("invalid FX observation")
        if not r.observed_at <= r.available_at <= as_of or as_of-r.observed_at > max_age:
            continue
        for key, value in (((a,b),r.rate), ((b,a),Decimal(1)/r.rate)):
            previous = edges.get(key)
            if previous is None or r.observed_at > previous[0]:
                edges[key] = (r.observed_at,value)
            elif r.observed_at == previous[0] and value != previous[1]:
                raise ValueError("conflicting FX rates")
    if (base,quote) in edges:
        return amount*edges[base,quote][1]
    for pivot in ("USD","EUR","GBP"):
        if (base,pivot) in edges and (pivot,quote) in edges:
            return amount*edges[base,pivot][1]*edges[pivot,quote][1]
    raise ValueError("no fresh causal conversion path")


@dataclass(frozen=True, slots=True)
class CurrencyFactorPosition:
    """Explicit base/quote contract metadata and signed base units."""
    position_id: str
    base: str
    quote: str
    signed_base_units: Decimal
    mark_quote_per_base: Decimal

def currency_factor_review(positions, *, rates, reporting_currency, as_of, max_age,
                           equity: Decimal, net_cap_fraction: Decimal):
    """Read-only marked FX factor exposures. Every leg is converted separately.

    Existing positions are never silently scaled, and net factor caps are
    not replacements for gross leverage, stop loss or margin checks.
    """
    reporting_currency=currency(reporting_currency)
    if (not equity.is_finite() or equity<=0 or not net_cap_fraction.is_finite() or
            not 0<net_cap_fraction<=1 or as_of.utcoffset() is None or max_age<=timedelta(0)):
        raise ValueError("invalid factor review")
    positions=list(positions);rates=list(rates);seen=set();net={};gross={}
    for p in positions:
        a,b=currency(p.base),currency(p.quote)
        if (not p.position_id or p.position_id in seen or a==b or
                not p.signed_base_units.is_finite() or p.signed_base_units==0 or
                not p.mark_quote_per_base.is_finite() or p.mark_quote_per_base<=0):
            raise ValueError("invalid currency position")
        seen.add(p.position_id)
        for code,units in ((a,p.signed_base_units),(b,-p.signed_base_units*p.mark_quote_per_base)):
            val=convert(units,code,reporting_currency,rates,as_of,max_age)
            net[code]=net.get(code,Decimal(0))+val
            gross[code]=gross.get(code,Decimal(0))+abs(val)
    cap=equity*net_cap_fraction
    return dict(reporting_currency=reporting_currency,net={k:str(v) for k,v in net.items()},
                gross={k:str(v) for k,v in gross.items()},cap=str(cap),
                breaches=sorted(k for k,v in net.items() if abs(v)>cap),
                positions_count=len(positions),execution_authorized=False,advisory_only=True)
