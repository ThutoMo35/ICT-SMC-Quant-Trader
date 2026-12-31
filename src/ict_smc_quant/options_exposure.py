"""Point-in-time linear-underlying options sensitivity context, not a trade signal.

Open interest counts contracts, not the identity/side of their holders.
Only explicitly supplied signed inventory produces an inventory net.
Never estimate dealer positioning by assigning signs to calls/puts.
"""
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from decimal import Decimal, DecimalException, localcontext
from collections import defaultdict
import re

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


@dataclass(frozen=True)
class DelayedOptionRow:
    contract_id: str
    strike: Decimal
    option_type: str
    contract_size: Decimal
    delta: Decimal
    gamma: Decimal
    oi_base_amount: Decimal
    forward_price: Decimal
    ticker_at: datetime
    received_at: datetime
    body_sha256: str


@dataclass(frozen=True)
class DelayedExpirySnapshot:
    instrument: str
    venue: str
    currency: str
    expiry: datetime
    expected_ids: tuple[str, ...]
    rows: tuple[DelayedOptionRow, ...]
    received_at: datetime
    inventory_before_sha256: str
    inventory_after_sha256: str
    inventory_before_at: datetime
    inventory_after_at: datetime


def _linear_sensitivity(amount, delta, gamma, price):
    return amount*delta*price, amount*gamma*price**2*Decimal(".01")


def _serial(value):
    if isinstance(value,Decimal):return str(value)
    if isinstance(value,dict):return {k:_serial(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [_serial(x) for x in value]
    return value


def _sha(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _delayed_context(s, *, as_of, instrument, venue, unavailable):
    # Separate diagnostic: latest Greeks x documented delayed OI, not a
    # synchronized current chain or an account/market-maker inventory.
    if (not _utc(as_of) or (s.instrument,s.venue)!=(instrument,venue)
            or s.venue!="DERIBIT_USDC_OPTIONS" or s.currency!="USDC"
            or not _utc(s.expiry) or s.expiry<=as_of+timedelta(minutes=30)
            or not all(_utc(t) for t in (s.received_at,s.inventory_before_at,s.inventory_after_at))
            or not as_of-timedelta(minutes=15)<=s.inventory_before_at<s.inventory_after_at<=s.received_at<=as_of
            or not _sha(s.inventory_before_sha256) or not _sha(s.inventory_after_sha256)
            or type(s.rows) is not tuple or not 1<=len(s.rows)<=60
            or type(s.expected_ids) is not tuple or len(s.expected_ids)!=len(s.rows)
            or len(set(s.expected_ids))!=len(s.rows)):
        return dict(unavailable,reason="invalid_delayed_expiry_scope")
    months=("JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC")
    if (s.expiry.hour!=8 or s.expiry.minute or s.expiry.second or s.expiry.microsecond
            or s.instrument not in tuple(b+"_USDC-"+str(s.expiry.day)+months[s.expiry.month-1]+str(s.expiry.year%100).zfill(2) for b in ("BTC","ETH"))):
        return dict(unavailable,reason="invalid_delayed_underlying")
    ids=set();economic=set();groups=defaultdict(lambda:[Decimal(0),Decimal(0)])
    with localcontext() as ctx:
        ctx.prec=50
        for c in s.rows:
            if (type(c) is not DelayedOptionRow or type(c.contract_id) is not str or c.contract_id in ids
                    or c.option_type not in ("call","put") or not _sha(c.body_sha256)
                    or not all(_number(v) for v in (c.strike,c.contract_size,c.delta,c.gamma,c.oi_base_amount,c.forward_price))
                    or min(c.strike,c.forward_price)<=0 or c.contract_size!=1 or c.gamma<0 or c.oi_base_amount<0
                    or not (0<=c.delta<=1 if c.option_type=="call" else -1<=c.delta<=0)
                    or not _utc(c.ticker_at) or not _utc(c.received_at)
                    or not as_of-timedelta(minutes=15)<=c.ticker_at<=c.received_at<=s.received_at
                    or not s.inventory_before_at<=c.received_at<=s.inventory_after_at):
                return dict(unavailable,reason="invalid_delayed_contract")
            if c.contract_id!=s.instrument+"-"+format(c.strike.normalize(),"f")+"-"+c.option_type[0].upper():
                return dict(unavailable,reason="invalid_delayed_contract_identity")
            key=(c.strike,c.option_type)
            if key in economic:return dict(unavailable,reason="duplicate_economic_contract")
            ids.add(c.contract_id);economic.add(key)
            # OI is already BTC/ETH underlying coin amount, not contract count.
            d,g=_linear_sensitivity(c.oi_base_amount,c.delta,c.gamma,c.forward_price)
            groups[c.strike][0]+=abs(d);groups[c.strike][1]+=g
        if ids!=set(s.expected_ids):return dict(unavailable,reason="incomplete_delayed_expiry")
        def vals(v):return dict(gross_oi_delta_notional=str(v[0]),gross_oi_gamma_notional_per_1pct=str(v[1]))
        times=[c.ticker_at for c in s.rows]
        prices=[c.forward_price for c in s.rows]
        return unavailable | vals([sum((v[i] for v in groups.values()),Decimal(0)) for i in range(2)]) | dict(
            status="observed_delayed_oi_sensitivity",reason=None,scope="single_expiry",instrument=s.instrument,venue=s.venue,currency=s.currency,
            expiry=s.expiry.isoformat(),observed_at=s.received_at.isoformat(),contract_count=len(s.rows),
            inventory_bracket_matched=True,coverage_independently_verified=False,full_chain_coverage=False,
            greeks_as_of=min(times).isoformat(),greeks_latest_at=max(times).isoformat(),
            oi_as_of=None,oi_delay_hours=8,oi_time_basis="provider_documented_delay_not_exact_measurement_time",
            oi_nominal_earliest_at=(min(times)-timedelta(hours=8)).isoformat(),oi_nominal_latest_at=(max(times)-timedelta(hours=8)).isoformat(),
            oi_unit="underlying_base_coin",sum_oi_base_amount=str(sum((c.oi_base_amount for c in s.rows),Decimal(0))),
            price_basis="per_ticker_expiry_forward",forward_price_min=str(min(prices)),forward_price_max=str(max(prices)),
            by_strike_expiry=[dict(expiry=s.expiry.isoformat(),strike=str(k),**vals(v)) for k,v in sorted(groups.items())],
            source_id="deribit_public_delayed_oi",snapshot_sha256=digest(_serial(asdict(s))),
            signed_inventory_complete=False,signed_inventory_attested=False,dealer_position_verified=False,
            gamma_measure="delta_notional_change_at_fixed_forward_price_for_1pct_forward_move",
            contract_model="linear_quote_currency",current_chain_verified=False)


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
        if type(s) is DelayedExpirySnapshot:
            return _delayed_context(s,as_of=as_of,instrument=instrument,venue=venue,unavailable=unavailable)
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
                d,g=_linear_sensitivity(c.multiplier,c.delta,c.gamma,s.underlying_price)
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
