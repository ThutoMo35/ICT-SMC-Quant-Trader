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
