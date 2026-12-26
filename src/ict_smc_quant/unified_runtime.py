"""Single-process paper runtime. No broker or live execution interface."""
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from math import isfinite
from .interoperability import ingest
from .integrated_research import assess
from .currency import convert
from .mirror_descent import replay
from .scanner import scan_bars
from .execution_engine import ExecutionEngine, Intent
from .continuous_learning import Outcome, learn
from .directional_intelligence import decide

class UnifiedRuntime:
    def __init__(self, book, instrument, venue, *, quote_currency, account_currency,
                 max_spread, round_trip_cost):
        self.book = book
        self.instrument, self.venue = instrument, venue
        self.quote_currency, self.account_currency = quote_currency, account_currency
        self.engine = ExecutionEngine(book, instrument, venue, max_spread=max_spread,
                                      round_trip_cost=round_trip_cost)
        self.outcomes = []
        self.issued = {}
        self.seen = set()
        self.last = None

    def cycle(self, adapter, bars, *, now, forecast, rates, proposal, target,
              loss_history=(), cost_bps=6, version="paper-v1", directional_context=None, trailing_distance=None, breakeven_after=None):
        # Forecast is a trusted research callback, never an execution callback.
        if now.utcoffset()!=timedelta(0) or (self.last is not None and now<=self.last):
            raise ValueError("nonmonotonic decision clock")
        self.last=now
        events=ingest(adapter,as_of=now)
        bars=list(bars)
        if not bars or any((b.instrument,b.venue)!=(self.instrument,self.venue) for b in bars):
            raise ValueError("wrong bar series")
        # Validate before invoking model. No current/future quotes supplied.
        diagnostic=assess(bars,as_of=now,cost_bps=cost_bps)
        if now-bars[-1].timestamp-timedelta(minutes=15)>timedelta(minutes=15):
            return {"status":"stale_bars","execution_authorized":False}
        if diagnostic["technical"]["regime_shocks"]["entry_review_blocked"]:
            return dict(diagnostic,status="market_diagnostic_block")
        fx=float(convert(Decimal(1),self.quote_currency,self.account_currency,
                         rates,now,timedelta(hours=1)))
        estimates=list(forecast(tuple(bars),now))
        # Full-information loss rows must be timestamped and already resolved.
        rows=list(loss_history)
        ids=[m.model_id for m in estimates]
        if len(set(ids))!=len(ids):
            raise ValueError("duplicate model")
        if any(t.utcoffset() is None or t>=now or set(losses)!=set(ids)
               for t,losses in rows) or any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
            raise ValueError("invalid optimizer history")
        weights=replay([[losses[k] for k in ids] for _,losses in rows])["weights"] if rows else []
        result=assess(bars,as_of=now,estimates=estimates,outcomes=self.outcomes,cost_bps=cost_bps)
        result["weights"]=dict(zip(ids,weights))
        result["event_ids"]=[e.event_id for e in events]
        result["execution_authorized"]=False
        result["status"]="abstain"
        # Existing scanner remains mandatory; forecasts cannot create setups.
        candidates=[c for c in scan_bars(bars) if c.detected_at==bars[-1].timestamp]
        if result["assessment"]["status"]!="review" or not candidates:
            return result
        directions={c.direction for c in candidates}
        if len(directions)!=1 or directions!={"bullish" if proposal.side=="buy" else "bearish"}:
            return result
        # Optional challenger evidence is diagnostic only; never changes frozen baseline.
        if directional_context is not None:
            context=dict(directional_context)
            context["ict_direction"]=1 if proposal.side=="buy" else -1
            result["directional_shadow"]=decide(**context)
        if self.quote_currency!=self.account_currency:
            # Existing settlement fixes FX at entry. Block until exit-time FX is supported.
            result["status"]="blocked_dynamic_fx_settlement"
            return result
        candidate=sorted(candidates,key=lambda c:c.setup_id)[0]
        oid=candidate.setup_id
        if oid in self.seen:
            return result
        self.seen.add(oid)
        p=replace(proposal,fx_to_account=fx)
        intent=Intent(oid,p,self.instrument,self.venue,version,oid,"limit",target,
                      now,now+timedelta(minutes=1),trailing_distance=trailing_distance,
                      breakeven_after=breakeven_after)
        equity=self.book.snapshot.equity
        reasons=self.engine.submit(intent,now)
        result["reasons"]=list(reasons)
        result["status"]="risk_rejected" if reasons else "paper_pending"
        if not reasons:
            self.issued[oid]=(now,equity,version)
        return result

    def on_quote(self, quote):
        start=len(self.engine.events)
        self.engine.on_quote(quote,instrument=self.instrument,venue=self.venue)
        for e in self.engine.events[start:]:
            if e.net_pnl is not None:
                issued,equity,version=self.issued.pop(e.order_id)
                self.outcomes.append(Outcome(e.order_id,"ict_smc",self.instrument,
                    "unclassified",issued,e.at,e.net_pnl/equity,self.venue,"15m",version))
            elif e.state in ("cancelled","expired"):
                self.issued.pop(e.order_id,None)
        return learn(self.outcomes,quote.at)
