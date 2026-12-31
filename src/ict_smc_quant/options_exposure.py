"""Point-in-time linear-underlying options sensitivity context, not a trade signal.

Open interest counts contracts, not the identity/side of their holders.
Only explicitly supplied signed inventory produces an inventory net.
Never estimate dealer positioning by assigning signs to calls/puts.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, DecimalException, localcontext
from collections import defaultdict

from .paper_attribution import digest


@dataclass(frozen=True)
class OptionContract:
    contract_id: str
    strike: Decimal
    expiry: datetime
    option_type: str
    multiplier: Decimal
    delta: Decimal
    gamma: Decimal
    open_interest: int
    signed_inventory: int | None = None


@dataclass(frozen=True)
class OptionSnapshot:
    instrument: str
    venue: str
    currency: str
    source_id: str
    greeks_as_of: datetime
    received_at: datetime
    oi_as_of: datetime
    oi_received_at: datetime
    underlying_price: Decimal
    contracts: tuple[OptionContract, ...]
    complete: bool
    contract_model: str = "unknown"


def _utc(t):
    return isinstance(t,datetime) and t.utcoffset()==timedelta(0)


def _number(v):
    return (isinstance(v,Decimal) and v.is_finite()
            and abs(v)<=Decimal("1e15") and (not v or abs(v)>=Decimal("1e-15")))


def exposure_context(snapshot, *, as_of, instrument, venue):
    """A caller-attested complete, synchronized chain using provider Greeks.

    Delta is underlying units per underlying unit move; gamma is delta
    change per underlying price unit. Multiplier converts price movement
    to quote-currency P&L for one contract. Not for inverse or quanto
    contracts. Gross OI is one-sided contract-count sensitivity, not
    the net exposure of everyone involved in the market.
    """
    unavailable=dict(status="unavailable",gross_oi_delta_notional=None,
        gross_oi_gamma_notional_per_1pct=None,signed_inventory_delta_notional=None,
        signed_inventory_gamma_notional_per_1pct=None,dealer_net_gamma=None,
        dealer_net_delta=None,by_strike_expiry=[],execution_authorized=False)
    try:
        s=snapshot
        if (type(s) is not OptionSnapshot or not _utc(as_of)
                or (s.instrument,s.venue)!=(instrument,venue)
                or not all(isinstance(v,str) and v.strip() for v in (s.instrument,s.venue,s.currency,s.source_id))
                or s.complete is not True or s.contract_model!="linear_quote_currency" or type(s.contracts) is not tuple or not 1<=len(s.contracts)<=20000
                or not all(_utc(t) for t in (s.greeks_as_of,s.received_at,s.oi_as_of,s.oi_received_at))
                or not as_of-timedelta(minutes=15)<=s.greeks_as_of<=s.received_at<=as_of
                or not as_of-timedelta(days=4)<=s.oi_as_of<=s.oi_received_at<=as_of
                or not _number(s.underlying_price) or s.underlying_price<=0):
            return dict(unavailable,reason="unavailable_scope_coverage_time_or_price")
        ids=set();economic=set();groups=defaultdict(lambda:[Decimal(0)]*4)
        all_signed=True
        with localcontext() as ctx:
            ctx.prec=50
            for c in s.contracts:
                if (type(c) is not OptionContract or not isinstance(c.contract_id,str) or not c.contract_id.strip()
                    or c.contract_id in ids or not _utc(c.expiry) or c.expiry<=as_of
                    or c.option_type not in ("call","put")
                    or not all(_number(v) for v in (c.strike,c.multiplier,c.delta,c.gamma))
                    or c.strike<=0 or c.multiplier<=0 or c.gamma<0
                    or not (0<=c.delta<=1 if c.option_type=="call" else -1<=c.delta<=0)
                    or type(c.open_interest) is not int or not 0<=c.open_interest<=10**12
                    or (c.signed_inventory is not None and (type(c.signed_inventory) is not int
                        or abs(c.signed_inventory)>c.open_interest))):
                    return dict(unavailable,reason="invalid_or_duplicate_contract")
                key=(c.expiry,c.strike,c.option_type)
                if key in economic:
                    return dict(unavailable,reason="duplicate_economic_contract")
                ids.add(c.contract_id);economic.add(key)
                d=c.multiplier*c.delta*s.underlying_price
                g=c.multiplier*c.gamma*s.underlying_price**2*Decimal(".01")
                acc=groups[(c.expiry,c.strike)]
                acc[0]+=abs(d)*c.open_interest
                acc[1]+=g*c.open_interest
                if c.signed_inventory is None:
                    all_signed=False
                else:
                    acc[2]+=d*c.signed_inventory
                    acc[3]+=g*c.signed_inventory
            totals=[sum((v[i] for v in groups.values()),Decimal(0)) for i in range(4)]
            def values(v):
                return dict(gross_oi_delta_notional=str(v[0]),gross_oi_gamma_notional_per_1pct=str(v[1]),
                            signed_inventory_delta_notional=str(v[2]) if all_signed else None,
                            signed_inventory_gamma_notional_per_1pct=str(v[3]) if all_signed else None)
            rows=[dict(expiry=e.isoformat(),strike=str(k),**values(v))
                  for (e,k),v in sorted(groups.items())]
            # Hash exact observed data, not merely calculated totals.
            from dataclasses import asdict
            def serial(value):
                if isinstance(value,Decimal):return str(value)
                if isinstance(value,dict):return {k:serial(v) for k,v in value.items()}
                if isinstance(value,(tuple,list)):return [serial(x) for x in value]
                return value
            evidence=serial(asdict(s))
            return unavailable | values(totals) | dict(
                status="observed_chain",reason=None,instrument=s.instrument,venue=s.venue,
                currency=s.currency,source_id=s.source_id,observed_at=s.received_at.isoformat(),
                greeks_as_of=s.greeks_as_of.isoformat(),oi_as_of=s.oi_as_of.isoformat(),
                oi_received_at=s.oi_received_at.isoformat(),underlying_price=str(s.underlying_price),
                contract_count=len(s.contracts),by_strike_expiry=rows,
                coverage_independently_verified=False,signed_inventory_complete=all_signed,
                signed_inventory_attested=False,snapshot_sha256=digest(evidence),contract_model=s.contract_model,
                gamma_measure="delta_notional_change_at_fixed_price_for_1pct_underlying_move",
                dealer_position_verified=False)
    except (ValueError,TypeError,AttributeError,OverflowError,DecimalException):
        return dict(unavailable,reason="invalid_chain")
