"""Reconstruct bounded *observed* MT5 position episodes, never execution authority.

A positive opening order identifier and a flat-to-flat volume sequence are
required. A window may still omit broker history, adjustments or costs. Only
fully observed, unambiguous reported components enter the sample scorecard.
"""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import json
from math import isfinite
import re

VERSION = "mt5-observed-episodes-v1"
MAX_DEALS = 20000
ZERO = Decimal(0)


def _positive_int(value):
    if type(value) is not int or not 0 < value < 2**64:
        raise ValueError("invalid deal identifier")
    return value


def _decimal(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("missing or invalid reported component")
    d = Decimal(str(value))
    if abs(d) > Decimal("1e15"):
        raise ValueError("reported component outside validation bound")
    return d


def _time(ms):
    return datetime.fromtimestamp(ms/1000, timezone.utc).isoformat()


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",",":"), allow_nan=False).encode()).hexdigest()


def _normal(deal, start_ms, end_ms):
    ticket = _positive_int(deal.ticket)
    pos = _positive_int(deal.position_id)
    order = _positive_int(deal.order)
    ms = _positive_int(deal.time_msc)
    if not start_ms <= ms <= end_ms or type(deal.time) is not int or deal.time != ms//1000:
        raise ValueError("deal clock outside observed window")
    symbol = deal.symbol
    if not isinstance(symbol,str) or not re.fullmatch(r"[A-Za-z0-9._#:+-]{1,80}",symbol):
        raise ValueError("invalid instrument")
    if type(deal.entry) is not int or deal.entry not in (0,1,2,3):
        raise ValueError("invalid entry kind")
    if type(deal.type) is not int or deal.type not in (0,1):
        raise ValueError("invalid side")
    volume = _decimal(deal.volume)
    if volume <= ZERO:
        raise ValueError("invalid deal volume")
    amounts=[]
    for field in ("profit","commission","swap","fee"):
        try:
            amounts.append(_decimal(getattr(deal,field,None)))
        except (ValueError,TypeError,OverflowError,InvalidOperation):
            amounts.append(None)
    return dict(ticket=ticket,position=pos,order=order,ms=ms,symbol=symbol,entry=deal.entry,
                side=1 if deal.type==0 else -1,volume=volume,amounts=tuple(amounts))


def _new(account, record, volume, *, reversal=False):
    return dict(episode_id=_digest([account,record["position"],record["ticket"]]),
                symbol=record["symbol"],side=record["side"],open_ms=record["ms"],
                opened=volume,closed=ZERO,remaining=volume,amounts=[ZERO]*4,
                reasons={"REVERSAL_COMPONENT_ALLOCATION_UNKNOWN"} if reversal else set(),tickets=[record["ticket"]])


def _add_amounts(episode, record):
    if any(v is None for v in record["amounts"]):
        episode["reasons"].add("MISSING_REPORTED_COMPONENT")
    else:
        for i, amount in enumerate(record["amounts"]):
            episode["amounts"][i]+=amount
        if record["entry"]==0 and record["amounts"][0]!=ZERO:
            episode["reasons"].add("AMBIGUOUS_OPENING_PROFIT")


def _finish(ep, closed_ms=None):
    scored=closed_ms is not None and not ep["reasons"]
    gross,commission,swap,fee=ep["amounts"]
    net=gross+commission+swap+fee
    return dict(episode_id=ep["episode_id"],instrument=ep["symbol"],direction="long" if ep["side"]==1 else "short",
                opened_at_utc=_time(ep["open_ms"]),closed_at_utc=_time(closed_ms) if closed_ms is not None else None,
                entry_volume=float(ep["opened"]),exit_volume=float(ep["closed"]),remaining_volume=float(ep["remaining"]),
                trade_deal_tickets=ep["tickets"],cost_status="COMPLETE_REPORTED_COMPONENTS" if scored else "UNSCORED",
                reasons=sorted(ep["reasons"]|({"OPEN_EPISODE"} if closed_ms is None else set())),
                gross_pnl=float(gross) if scored else None,reported_net_pnl=float(net) if scored else None,
                reported_costs=float(-(commission+swap+fee)) if scored else None,
                strategy_attribution_verified=False)


def _position(account, records):
    records=sorted(records,key=lambda r:(r["ms"],r["ticket"]))
    first=records[0]
    # POSITION_IDENTIFIER corresponds to the order that originally opened it.
    # A first observed IN add-on is not evidence of a complete opening.
    if first["entry"]!=0 or first["order"]!=first["position"]:
        raise ValueError("opening not established")
    if len({r["symbol"] for r in records})!=1:
        raise ValueError("position instrument changed")
    by_time=defaultdict(set)
    for r in records:
        by_time[r["ms"]].add((r["entry"],r["side"]))
    if any(len(kinds)>1 for kinds in by_time.values()):
        raise ValueError("ambiguous same-millisecond ordering")
    completed=[]
    ep=_new(account,first,first["volume"])
    _add_amounts(ep,first)
    for r in records[1:]:
        if ep is None:
            raise ValueError("unexpected reuse of closed position identifier")
        v=r["volume"];kind=r["entry"]
        if kind==0:
            if r["side"]!=ep["side"]:
                raise ValueError("opposite opening without reversal")
            ep["opened"]+=v;ep["remaining"]+=v;ep["tickets"].append(r["ticket"])
            _add_amounts(ep,r)
            continue
        if r["side"]==ep["side"]:
            raise ValueError("closing side inconsistent")
        ep["tickets"].append(r["ticket"])
        if kind==2:
            if v<=ep["remaining"]:
                raise ValueError("invalid reversal volume")
            remainder=v-ep["remaining"]
            ep["closed"]+=ep["remaining"];ep["remaining"]=ZERO
            # Combined deal's costs are not allocated by guessing. Retain
            # separate close/open volume geometry, but score neither episode.
            ep["reasons"].add("REVERSAL_COMPONENT_ALLOCATION_UNKNOWN")
            completed.append(_finish(ep,r["ms"]))
            ep=_new(account,r,remainder,reversal=True)
            continue
        if v>ep["remaining"]:
            raise ValueError("close exceeds observed exposure")
        ep["closed"]+=v;ep["remaining"]-=v
        if kind==3:
            ep["reasons"].add("CLOSE_BY_COMPONENT_ALLOCATION_UNKNOWN")
        _add_amounts(ep,r)
        if ep["remaining"]==ZERO:
            completed.append(_finish(ep,r["ms"]));ep=None
    if ep is not None:
        completed.append(_finish(ep))
    return completed


def _metrics(scored):
    if not scored:
        return None
    net=[Decimal(str(e["reported_net_pnl"])) for e in scored]
    wins=[v for v in net if v>ZERO];losses=[v for v in net if v<ZERO]
    total=sum(net,ZERO);loss=-sum(losses,ZERO)
    return dict(episode_count=len(net),wins=len(wins),losses=len(losses),breakeven=len(net)-len(wins)-len(losses),
                win_rate=len(wins)/len(net),net_pnl=float(total),
                gross_pnl=float(sum((Decimal(str(e["gross_pnl"])) for e in scored),ZERO)),
                reported_costs=float(sum((Decimal(str(e["reported_costs"])) for e in scored),ZERO)),
                expectancy=float(total/len(net)),
                profit_factor=float(sum(wins,ZERO)/loss) if loss else None,
                profit_factor_status="FINITE" if loss else "NO_LOSSES" if wins else "NO_WINS_OR_LOSSES")


def reconcile_observed_history(deals, *, account_id, start, end):
    """Read one exact bounded account-window batch; do not merge prior reviews."""
    if start.utcoffset()!=timedelta(0) or end.utcoffset()!=timedelta(0) or start>=end:
        raise ValueError("invalid history interval")
    start_ms=int(start.timestamp()*1000);end_ms=int(end.timestamp()*1000)
    if len(deals)>MAX_DEALS:
        raise ValueError("history review bound exceeded")
    positions=defaultdict(list);unique={};poisoned=set()
    invalid=duplicates=nontrade=0;global_invalid=False
    for deal in deals:
        typ=getattr(deal,"type",None);pos=getattr(deal,"position_id",None)
        has_pos=type(pos) is int and pos>0
        if type(typ) is int and typ in (0,1):
            try:
                r=_normal(deal,start_ms,end_ms)
            except (ValueError,AttributeError,TypeError,OverflowError,InvalidOperation):
                invalid+=1
                if has_pos:poisoned.add(pos)
                else:global_invalid=True
                continue
            prior=unique.get(r["ticket"])
            if prior is not None:
                if prior==r:
                    duplicates+=1
                else:
                    invalid+=1;poisoned.update((prior["position"],r["position"]))
                continue
            unique[r["ticket"]]=r
            positions[pos].append(r)
        else:
            nontrade+=1
            # Canceled trades or unknown type may invalidate observed P&L.
            if type(typ) is not int or typ in (13,14) or not 2<=typ<=17:
                invalid+=1
                if not has_pos:global_invalid=True
            # A position-associated separate cash event may be an unallocated cost.
            if has_pos:poisoned.add(pos)
    details=[];unmatched=set(poisoned)
    for pos, records in positions.items():
        if global_invalid or pos in poisoned:
            unmatched.add(pos);continue
        try:
            details.extend(_position(account_id,records))
        except (ValueError,ArithmeticError):
            unmatched.add(pos)
    closed=[e for e in details if e["closed_at_utc"] is not None]
    scored=[e for e in closed if e["reported_net_pnl"] is not None]
    digest_rows=[]
    for r in sorted(unique.values(),key=lambda r:r["ticket"]):
        digest_rows.append(dict(r,volume=str(r["volume"]),amounts=[None if a is None else str(a) for a in r["amounts"]]))
    digest=_digest([VERSION,digest_rows,sorted(poisoned),invalid,duplicates,nontrade,global_invalid])
    return dict(skill_id="ict_smc.mt5_episode_reconciliation",rule_version=VERSION,
                status="INVALID_BATCH" if global_invalid else "OBSERVED_WINDOW",
                history_window_start_utc=start.isoformat(),history_window_end_utc=end.isoformat(),
                input_sha256=digest,reported_rows=len(deals),duplicate_deals=duplicates,
                invalid_trading_deals=invalid,nontrade_records=nontrade,unmatched_positions=len(unmatched),
                open_episodes=len(details)-len(closed),closed_episodes=len(closed),
                scored_episodes=len(scored),incomplete_closed_episodes=len(closed)-len(scored),
                metrics=_metrics(scored),episode_details=details,
                account_history_completeness_verified=False,strategy_attribution_verified=False,execution_authorized=False)
