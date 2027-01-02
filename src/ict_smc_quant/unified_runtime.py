"""Single-process paper runtime. No broker or live execution interface."""
from dataclasses import replace, asdict
import json
import sqlite3
from datetime import timedelta
from decimal import Decimal
from itertools import islice
from math import isfinite

from .case_memory import CaseMemory, SetupContext, market_vector
from .continuous_learning import Outcome, learn
from .contracts import MarketBar
from .currency import convert
from .crt_orb import h4_m15_context
from .directional_intelligence import decide
from .execution_engine import ExecutionEngine, Intent, valid_max_holding_seconds
from .entry_context import entry_context, validate_zone_entry
from .integrated_research import assess
from .internal_intelligence import FXFrictionEvidence, ForecastScope, ModelEstimate, fx_friction_review
from .spread_forecast import SpreadForecast
from .interoperability import ingest, advisory_evidence
from .temporal import session_profile
from .session_matrix import affinity_review
from .feed_crosscheck import latest_crosscheck
from .footprint import footprint
from .mirror_descent import replay, model_pool_review
from .internal_intelligence import categorical_uncertainty_review
from .regime_shocks import classify
from .scanner import scan_bars
from .structure_context import safe_top_down_context, precision_entry_context
from .risk_metrics import pretrade_validation_metrics, simulated_trade_validation_metrics
from . import paper_attribution as attribution
from . import paper_coverage as coverage
from . import paper_entries as entries
from . import pdca

STEP = timedelta(minutes=15)
MAX_MODELS = 8
SETUP_SELECTION_POLICY = "scanner_evidence_desc_v1"


def _forecast_problem(estimates, scope, bar, received, now):
    """All members must describe this plan using information available at decision time."""
    if not estimates:
        return "no_forecast"
    if len(estimates) > MAX_MODELS:
        return "model_limit"
    ids = set()
    for m in estimates:
        if type(m) is not ModelEstimate:
            return "invalid_forecast"
        if (type(m.scope) is not ForecastScope or m.scope != scope or
                (m.instrument, m.venue) != (bar.instrument, bar.venue)):
            return "forecast_scope_mismatch"
        if (not all(type(s) is str and s.strip() for s in (m.model_id, m.version)) or
                m.model_id in ids or
                not all(type(v) in (int, float) and isfinite(v)
                        for v in (m.gross_bps, m.uncertainty_bps)) or m.uncertainty_bps < 0):
            return "invalid_forecast"
        ids.add(m.model_id)
        if (m.available_at.utcoffset() is None or m.trained_through.utcoffset() is None or
                not m.trained_through < m.available_at <= now or
                m.available_at < max(bar.timestamp + STEP, received)):
            return "forecast_time_mismatch"
    return None


def _weights(loss_history, estimates, now):
    rows = list(loss_history)
    ids = [m.model_id for m in estimates]
    if any(t.utcoffset() is None or t >= now or set(losses) != set(ids)
           for t, losses in rows) or any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("invalid optimizer history")
    if not rows:
        return {}
    weights = replay([[losses[k] for k in ids] for _, losses in rows])["weights"]
    return dict(zip(ids, weights))


class UnifiedRuntime:
    """One serialized decision and quote stream. Only the risk book may reserve a trade."""

    def __init__(self, book, instrument, venue, *, quote_currency, account_currency,
                 max_spread, round_trip_cost, evidence_mode="PAPER_SIMULATION", cohort_id="UNSPECIFIED", telemetry=None):
        if evidence_mode not in attribution.MODES or not isinstance(cohort_id,str) or not cohort_id.strip() or len(cohort_id)>128:
            raise ValueError("invalid simulated evidence scope")
        self.evidence_mode=evidence_mode
        self.cohort_id=cohort_id
        self._paper_decisions=[]
        self._paper_outcomes=[]
        self._paper_entries=[]
        self._paper_fills={}
        self._telemetry=telemetry
        if telemetry is not None:
            from .telemetry import TelemetryStore
            if not isinstance(telemetry,TelemetryStore):
                raise TypeError("telemetry must be a TelemetryStore")
        self._pdca_plan = None
        if pdca.is_pdca(cohort_id):
            if telemetry is None:
                raise ValueError("PDCA cohort requires durable telemetry")
            self._pdca_plan=telemetry.pdca_plan(cohort_id)
            pdca.validate_runtime(self._pdca_plan,evidence_mode=evidence_mode,
                instrument=instrument,venue=venue,account_scope=attribution.account_scope(book.snapshot.account),
                quote_currency=quote_currency,account_currency=account_currency)
        self.book = book
        self.instrument, self.venue = instrument, venue
        self.quote_currency, self.account_currency = quote_currency, account_currency
        self.engine = ExecutionEngine(book, instrument, venue, max_spread=max_spread,
                                      round_trip_cost=round_trip_cost)
        self.outcomes = []
        self.issued = {}
        self.seen = set()
        self.last = None
        self._last_quote = None
        self._memory = CaseMemory()

    @staticmethod
    def _entry_result():
        return dict(paper_entry_receipts=[], paper_entry_persistence_failures=[],
                    unmatched_paper_entry_events=0)

    def _record_entry(self, event, result, quote=None):
        # The engine already processed the risk transition. Evidence failures
        # must never undo protection, fabricate an exit or create a label.
        if event.state == entries.FILL:
            binding = self.issued.get(event.order_id)
        else:
            binding = self.issued.pop(event.order_id, None)
            self._paper_fills.pop(event.order_id, None)
        if binding is None:
            result["unmatched_paper_entry_events"] += 1
            return
        try:
            receipt = entries.make(json.loads(binding[-1]), event, quote)
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            result["unmatched_paper_entry_events"] += 1
            return
        if event.state == entries.FILL:
            self._paper_fills[event.order_id] = event
        self._paper_entries.append(attribution.canonical(receipt))
        result["paper_entry_receipts"].append(receipt)
        if self._telemetry is not None:
            try:
                self._telemetry.record_paper_entry(receipt)
            except (ValueError, TypeError, sqlite3.Error, OSError, OverflowError):
                result["paper_entry_persistence_failures"].append(receipt["receipt_id"])

    def cycle(self, adapter, bars, *, now, forecast, rates, proposal, target,
              loss_history=(), cost_bps=6, version="paper-v1", directional_context=None,
              trailing_distance=None, breakeven_after=None, trailing_activation=None, trailing_step=None, max_holding_seconds=None, horizon_bars=1, h4_reference=None, higher_timeframes=None, require_top_down=False, require_valid_zone=False, trusted_intelligence_sources=(), session_matrix=None, require_session_affinity=False, reference_feed=(), require_crosscheck=False, primary_market=None, reference_market=None, crosscheck_tolerance_bps=5, reference_timestamp_verified=False, footprint_trades=(), footprint_window=None, footprint_bin=None, footprint_window_complete=False, require_footprint=False, m1_bars=(), require_precision_entry=False, macro_calendar=None, require_macro_evidence=False, positioning_snapshot=None, options_snapshot=None, strategy_rule=None, require_day_affinity=False, day_discovery=None, day_evaluation=None, require_pd_array=False, require_ote=False, model_pool_history=None, fx_friction=None, require_fx_model_review=False, require_spread_forecast=False, require_entropy_review=False, max_normalized_entropy=.8, max_normalized_disagreement=.1):
        if (now.utcoffset() != timedelta(0) or (self.last is not None and now <= self.last)
                or (self._last_quote is not None and now < self._last_quote)):
            raise ValueError("nonmonotonic decision clock")
        if self._pdca_plan is not None:
            self._pdca_plan=self._telemetry.pdca_plan(self.cohort_id)
            pdca.validate_window(self._pdca_plan,now,version,proposal.side,horizon_bars)
        if not valid_max_holding_seconds(max_holding_seconds):
            raise ValueError("invalid simulation holding period")
        protection=dict(trailing_distance=trailing_distance,breakeven_after=breakeven_after,
                        trailing_activation=trailing_activation,trailing_step=trailing_step)
        # Preserve legacy receipt schema and policy identity when no cap is
        # requested. Capped runs have their own configuration identity.
        if max_holding_seconds is not None:
            protection["max_holding_seconds"]=max_holding_seconds
        bars = tuple(bars)
        if not bars or any(not isinstance(b, MarketBar) or
                           (b.instrument, b.venue) != (self.instrument, self.venue) for b in bars):
            raise ValueError("wrong bar series")
        if any(x.timestamp >= y.timestamp for x, y in zip(bars, bars[1:])):
            raise ValueError("nonmonotonic history")
        if any(x.received_at<x.timestamp+STEP for x in bars):
            raise ValueError("bar received before its close")
        received = max(x.received_at for x in bars)
        if received > now:
            raise ValueError("bar not yet received")
        shock = classify(bars, as_of=now)
        last = bars[-1]
        result = {**self._entry_result(), "technical": {"regime_shocks": shock}, "execution_authorized": False,
                  "session_profile":session_profile(now,crypto=self.venue=="BINANCE_FUTURES_USDM"),
                  "event_ids": [], "weights": {}}
        if positioning_snapshot is not None:
            from .cftc_positioning import positioning_context
            result["positioning_context"]=positioning_context(positioning_snapshot,as_of=now,instrument=self.instrument)
        if options_snapshot is not None:
            from .options_exposure import exposure_context
            result["options_exposure_context"]=exposure_context(options_snapshot,as_of=now,instrument=self.instrument,venue=self.venue)
        trace = {"as_of": now.isoformat(), "bar_open": last.timestamp.isoformat(),
                 "regime": shock["regime"], "session": result["session_profile"]["session"],
                 "setup_ids": [], "scan_ran": False, "model_count": 0,
                 "forecast_called":False,"forecast_member_count":None,
                 "execution_authorized": False}

        def review_pending(reason):
            for event in self.engine.review_pending_events(now, block_reason=reason):
                trace["withdrawn_ids"].append(event.order_id)
                self._record_entry(event, result)

        if type(require_spread_forecast) is not bool:
            raise ValueError("spread forecast requirement must be boolean")
        cost_forecast=fx_friction.spread_forecast if type(fx_friction) is FXFrictionEvidence else None
        spread_forecast_active=require_spread_forecast or cost_forecast is not None
        spread_policy=(dict(method=cost_forecast.method,source_id=cost_forecast.source_id,
                            receipt_basis=cost_forecast.receipt_basis,max_gap_seconds=cost_forecast.max_gap_seconds)
                       if type(cost_forecast) is SpreadForecast else None)

        def coverage_profile():
            profile=dict(runtime_version=version,python_source_sha256=attribution.python_source_sha256(),
                setup_selection_policy=SETUP_SELECTION_POLICY,
                limit_lifetime_seconds=attribution.LIMIT_LIFETIME_SECONDS,
                strategy="ict_smc" if strategy_rule is None else "ict_smc+"+strategy_rule,
                cost_bps=cost_bps,side=proposal.side,horizon_bars=horizon_bars,
                risk_limits=asdict(self.book._limits),max_spread=self.engine._max_spread,
                simulator_fixed_round_trip_cost=self.engine._cost,quote_currency=self.quote_currency,
                account_currency=self.account_currency,
                protection=dict(protection),
                required_gates=dict(top_down=require_top_down,valid_zone=require_valid_zone,session=require_session_affinity,
                    crosscheck=require_crosscheck,footprint=require_footprint,precision=require_precision_entry,
                    macro=require_macro_evidence,weekday=require_day_affinity,pd=require_pd_array,ote=require_ote,
                    fx_model=require_fx_model_review,entropy=require_entropy_review,spread_forecast=spread_forecast_active),
                optional_context=dict(directional=directional_context is not None,h4=h4_reference is not None,
                    higher_timeframes=higher_timeframes is not None,macro=macro_calendar is not None,
                    footprint=footprint_window is not None,model_pool=model_pool_history is not None,
                    fx_friction=fx_friction is not None),
                crosscheck_tolerance_bps=crosscheck_tolerance_bps,max_normalized_entropy=max_normalized_entropy,
                max_normalized_disagreement=max_normalized_disagreement)
            if spread_forecast_active:
                profile["spread_forecast_policy"]=spread_policy
            if type(cost_bps) not in (int,float) or not isfinite(cost_bps) or cost_bps<0:
                raise ValueError("invalid coverage cost")
            return profile

        def finish(status, reason):
            # Preserve the ordinary technical snapshot on abstentions, without
            # calling a forecast for a missing setup or scoring a rejected estimate.
            if "assessment" not in result and status == "abstain":
                result.update(assess(bars, as_of=now, outcomes=self.outcomes, cost_bps=cost_bps, higher_timeframes=higher_timeframes))
            self.last = now
            result.update(status=status, trace=dict(trace, status=status, reason=reason))
            if self._telemetry is not None:
                try:
                    profile=coverage_profile()
                    cycle=coverage.make_receipt(runtime=self,bars=bars,now=now,trace=result["trace"],
                        policy=profile,decision_id=trace.get("decision_receipt_id") if status=="paper_pending" else None)
                    inserted=self._telemetry.record_paper_cycle(cycle)
                    result["paper_cycle_receipt"]=cycle
                    result["paper_cycle_persistence"]="recorded" if inserted else "already_recorded"
                    if not inserted and status=="paper_pending":
                        raise ValueError("duplicate accepted cycle")
                except (ValueError,TypeError,sqlite3.Error,OSError,OverflowError,AttributeError,KeyError):
                    result["paper_cycle_persistence"]="unavailable"
                    result.pop("paper_cycle_receipt",None)
                    if status=="paper_pending":
                        # The failed cycle must not leave a usable reservation.
                        event = self.engine.cancel(trace["selected_id"], now,
                                                   reason="paper_cycle_persistence_failed")
                        self._record_entry(event, result)
                        result.update(status="abstain",trace=dict(trace,status="abstain",reason="paper_cycle_persistence_failed"))
            else:
                result["paper_cycle_persistence"]="not_configured"
            result["trade_validation"]=pretrade_validation_metrics(result,proposal,target,last,now)
            return result

        if self._pdca_plan is not None:
            try:
                pdca.validate_profile(self._pdca_plan,coverage_profile(),last.timeframe,
                                      trace["session"],trace["regime"])
            except (ValueError,TypeError,OverflowError):
                return finish("abstain","pdca_plan_mismatch")

        # Evaluate safety before invoking even a read-only adapter or a model.
        stale = now >= last.timestamp + 2 * STEP
        reason = shock["regime"] if shock["entry_review_blocked"] else None
        if stale:
            reason = "stale_bars"
        trace["withdrawn_ids"] = []
        review_pending(reason)
        if reason:
            return finish("stale_bars" if stale else "market_diagnostic_block", reason)

        if (not isinstance(version, str) or not version.strip()
                or type(cost_bps) not in (int, float) or not isfinite(cost_bps) or cost_bps < 0):
            raise ValueError("invalid runtime configuration")
        scope = ForecastScope(proposal.side, proposal.entry, proposal.stop, target, horizon_bars)
        trace.update(side=scope.side, horizon_bars=horizon_bars)
        if require_crosscheck:
            try:
                check=latest_crosscheck(bars,reference_feed,as_of=now,primary_market=primary_market,
                    reference_market=reference_market,tolerance_bps=crosscheck_tolerance_bps,timestamp_verified=reference_timestamp_verified)
            except (ValueError,TypeError,AttributeError,OverflowError):
                check={"status":"abstain","reason":"invalid_reference_context","execution_authorized":False}
            result["feed_crosscheck"]=check
            if check["status"]!="shadow_corroborated":
                review_pending("crosscheck_unqualified")
                return finish("abstain","crosscheck_unqualified")
        if footprint_window is not None or require_footprint:
            try:
                prints=tuple(footprint_trades)
                if any((x.instrument,x.venue)!=(self.instrument,self.venue) for x in prints):raise ValueError("footprint scope mismatch")
                if footprint_window is None or not now-timedelta(minutes=15)<=footprint_window[1]<=now:raise ValueError("stale footprint")
                flow=footprint(prints,start=footprint_window[0],end=footprint_window[1],as_of=now,
                    bin_size=footprint_bin,window_complete=footprint_window_complete)
            except (ValueError,TypeError,AttributeError,OverflowError,ArithmeticError):
                flow={"status":"unavailable","execution_authorized":False}
            result["footprint_context"]=flow
            if require_footprint and flow["status"]!="observed_window":
                review_pending("footprint_unqualified")
                return finish("abstain","footprint_unqualified")
        if require_precision_entry:
            precision=precision_entry_context(bars,m1_bars,as_of=now,higher_timeframes=higher_timeframes)
            result["precision_entry_gate"]=precision
            if precision["status"]!="shadow_aligned" or precision.get("direction")!=("bullish" if scope.side=="buy" else "bearish"):
                review_pending("precision_entry_unqualified")
                return finish("abstain","precision_entry_unqualified")
        if macro_calendar is not None or require_macro_evidence:
            from .macro_calendar import calendar_context
            news=calendar_context(macro_calendar,as_of=now,instrument=self.instrument)
            result["macro_calendar"]=news
            if require_macro_evidence and not news["paper_review_clear"]:
                review_pending("macro_calendar_unqualified")
                return finish("abstain","macro_calendar_unqualified")
        if require_day_affinity:
            from .weekday_strategy import weekday_affinity
            day=weekday_affinity(day_discovery,day_evaluation,instrument=self.instrument,venue=self.venue,
                                 rule=strategy_rule,at=now)
            result["weekday_affinity"]=day
            if day["status"]!="shadow_qualified":
                review_pending("weekday_not_validated")
                return finish("abstain","weekday_not_validated")
        if strategy_rule is not None:
            from .weekday_strategy import shadow_strategy_decision
            decision=shadow_strategy_decision(bars,as_of=now,rule=strategy_rule,side=scope.side,
                                                crypto=self.venue=="BINANCE_FUTURES_USDM")
            result["strategy_policy"]=decision
            if decision["status"]!="shadow_signal":
                review_pending("strategy_rule_unqualified")
                return finish("abstain","strategy_rule_unqualified")
        if require_top_down:
            top=safe_top_down_context(bars,as_of=now,higher_timeframes=higher_timeframes)
            result["top_down_gate"]=top
            if top["status"]!="shadow_aligned" or top["direction"]!=("bullish" if scope.side=="buy" else "bearish"):
                review_pending("top_down_not_aligned")
                return finish("abstain", "top_down_not_aligned")
        if require_pd_array or require_ote:
            from .structure_context import structure
            from .entry_context import validate_pd_entry
            try:
                structural=structure(bars,as_of=now,timeframe="M15")
                pd=validate_pd_entry(structural.get("premium_discount",{}),entry_context(bars,as_of=now),
                    side=scope.side,entry=scope.entry,stop=scope.stop,require_ote=require_ote)
            except (ValueError,TypeError,AttributeError,OverflowError,KeyError):
                pd={"status":"abstain","reason":"invalid_pd_inputs","execution_authorized":False}
            result["premium_discount_gate"]=pd
            if pd["status"]!="qualified":
                review_pending("pd_array_unqualified")
                return finish("abstain","pd_array_unqualified")
        if require_valid_zone:
            try:
                confirmation=validate_zone_entry(entry_context(bars,as_of=now),side=scope.side,entry=scope.entry,stop=scope.stop)
            except (ValueError,TypeError,AttributeError,OverflowError):
                confirmation={"status":"abstain","reason":"invalid_zone_inputs","execution_authorized":False}
            result["zone_validation"]=confirmation
            if confirmation["status"]!="qualified":
                review_pending("invalid_entry_zone")
                return finish("abstain", "invalid_entry_zone")
        events = ingest(adapter, as_of=now)
        advisory,result["external_intelligence"]=advisory_evidence(events,instrument=self.instrument,venue=self.venue,
                   timeframe=last.timeframe,as_of=now,trusted_sources=trusted_intelligence_sources)
        result["event_ids"] = [e.event_id for e in events
                               if (e.instrument, e.venue) == (self.instrument, self.venue)
                               and e.timeframe.lower() in ("15m", "m15")]
        if h4_reference is not None:
            try:
                result["h4_m15_shadow"] = h4_m15_context(h4_reference, bars, as_of=now)
            except (ValueError, TypeError, AttributeError):
                result["h4_m15_shadow"] = {"qualified": False, "stage": "invalid_input",
                                           "execution_authorized": False}
        # No forecast can invent a setup or resolve opposing scanner signals.
        candidates = [c for c in scan_bars(bars) if c.detected_at == last.timestamp]
        trace["scan_ran"] = True
        trace["setup_ids"] = [c.setup_id for c in candidates]
        if not candidates:
            return finish("abstain", "no_setup")
        if {c.direction for c in candidates} != {"bullish" if scope.side == "buy" else "bearish"}:
            return finish("abstain", "direction_conflict")
        # Match the exact historical replay's evidence-score/type/direction
        # ordering. The stable ID is only a final tie-breaker, never a
        # quality signal. Opposing setups already abstained above.
        candidate = min(candidates, key=lambda c: (-c.evidence_score, c.setup_type, c.direction, c.setup_id))
        oid = candidate.setup_id
        trace.update(selected_id=oid, setup_type=candidate.setup_type,
                     selected_evidence_score=candidate.evidence_score,setup_selection_policy=SETUP_SELECTION_POLICY)
        if require_session_affinity:
            affinity=affinity_review(session_matrix,instrument=self.instrument,venue=self.venue,strategy=candidate.setup_type,at=now,
                                     crypto=self.venue=="BINANCE_FUTURES_USDM")
            result["session_affinity"]=affinity
            if affinity["status"]!="shadow_qualified":
                review_pending("session_affinity_unqualified")
                return finish("abstain","session_affinity_unqualified")
        if oid in self.seen:
            return finish("abstain", "duplicate_setup")
        if self.quote_currency != self.account_currency:
            return finish("blocked_dynamic_fx_settlement", "dynamic_fx_unavailable")
        fx = float(convert(Decimal(1), self.quote_currency, self.account_currency,
                           rates, now, timedelta(hours=1)))
        vector = market_vector(shock)

        # Trusted local numeric adapter only. An invalid member invalidates the whole ensemble.
        trace["forecast_called"]=True
        try:
            estimates = list(islice(forecast(bars, now), MAX_MODELS + 1))
            trace["forecast_member_count"]=len(estimates)
        except Exception:
            return finish("abstain", "forecast_error")
        try:
            problem = _forecast_problem(estimates, scope, last, received, now)
        except (TypeError, ValueError, AttributeError, OverflowError):
            problem = "invalid_forecast"
        if problem:
            return finish("abstain", problem)
        trace["model_count"] = len(estimates)
        try:
            model_version,members=attribution.models(estimates)
            trace["validated_model_version"]=model_version
            strategy="ict_smc" if strategy_rule is None else "ict_smc+"+strategy_rule
            policy=dict(runtime_version=version,scanner_rule_version=candidate.rule_version,
                setup_selection_policy=SETUP_SELECTION_POLICY,
                limit_lifetime_seconds=attribution.LIMIT_LIFETIME_SECONDS,
                python_source_sha256=attribution.python_source_sha256(),strategy=strategy,cost_bps=cost_bps,
                risk_limits=asdict(self.book._limits),max_spread=self.engine._max_spread,
                simulator_fixed_round_trip_cost=self.engine._cost,quote_currency=self.quote_currency,
                account_currency=self.account_currency,protection=dict(protection),
                required_gates=dict(top_down=require_top_down,valid_zone=require_valid_zone,session=require_session_affinity,
                    crosscheck=require_crosscheck,footprint=require_footprint,precision=require_precision_entry,
                    macro=require_macro_evidence,weekday=require_day_affinity,pd=require_pd_array,ote=require_ote,
                    fx_model=require_fx_model_review,entropy=require_entropy_review,spread_forecast=spread_forecast_active),
                crosscheck_tolerance_bps=crosscheck_tolerance_bps,max_normalized_entropy=max_normalized_entropy,
                max_normalized_disagreement=max_normalized_disagreement)
            if spread_forecast_active:
                policy["spread_forecast_policy"]=spread_policy
            key=SetupContext.from_setup(candidate,shock["regime"],model_version,horizon_bars,
                strategy=strategy,strategy_version=version,configuration_id=attribution.digest(policy),
                evidence_mode=self.evidence_mode,session=result["session_profile"]["session"],
                cohort_id=self.cohort_id,account_scope=attribution.account_scope(self.book.snapshot.account))
            result["case_memory"]=self._memory.retrieve(key,vector,now)
        except (ValueError,TypeError,AttributeError,OSError,OverflowError):
            return finish("abstain","paper_provenance_unavailable")
        try:
            result["categorical_uncertainty"] = categorical_uncertainty_review(
                estimates,max_entropy=max_normalized_entropy,max_disagreement=max_normalized_disagreement)
        except (TypeError,ValueError,AttributeError,OverflowError):
            return finish("abstain","invalid_categorical_uncertainty")
        if require_entropy_review and result["categorical_uncertainty"]["status"]!="entropy_advisory_clear":
            return finish("abstain",result["categorical_uncertainty"]["status"])
        # Legacy weights remain diagnostics; malformed history cannot crash
        # into a permissive path. Optional governed FX review is veto-only.
        try:
            result["weights"] = _weights(loss_history, estimates, now)
            if model_pool_history is not None or require_fx_model_review:
                result["model_pool_review"] = model_pool_review(
                    model_pool_history if model_pool_history is not None else (),
                    tuple((m.model_id,m.version,m.gross_bps) for m in estimates),
                    instrument=self.instrument,venue=self.venue,side=scope.side,
                    horizon_bars=scope.horizon_bars,as_of=now)
            if fx_friction is not None or require_fx_model_review or spread_forecast_active:
                result["fx_friction_review"] = fx_friction_review(fx_friction,estimates,
                    instrument=self.instrument,venue=self.venue,scope=scope,as_of=now,
                    require_spread_forecast=spread_forecast_active)
        except (TypeError,ValueError,AttributeError,OverflowError):
            return finish("abstain","invalid_model_pool_evidence")
        if spread_forecast_active and (result["fx_friction_review"]["status"]!="advisory_cost_clear"
                or (self.evidence_mode in {"PROSPECTIVE_PAPER","HYBRID_FORWARD"}
                    and (type(cost_forecast) is not SpreadForecast or cost_forecast.receipt_basis!="observed_receipt"))):
            review_pending("spread_forecast_unqualified")
            return finish("abstain","spread_forecast_unqualified")
        if require_fx_model_review and (result["model_pool_review"]["status"]!="advisory_review"
                or result["fx_friction_review"]["status"]!="advisory_cost_clear"):
            return finish("abstain","fx_model_review_unqualified")
        result.update(assess(bars, as_of=now, estimates=estimates, outcomes=self.outcomes,
                             cost_bps=cost_bps, higher_timeframes=higher_timeframes,advisory=advisory))
        assessment = result["assessment"]
        if assessment["status"] != "review":
            return finish("abstain", "insufficient_evidence")
        if directional_context is not None:
            context = dict(directional_context)
            context["ict_direction"] = 1 if scope.side == "buy" else -1
            result["directional_shadow"] = decide(**context)

        p = replace(proposal, fx_to_account=fx)
        intent = Intent(oid, p, self.instrument, self.venue, version, oid, "limit", target,
                        now, now + timedelta(seconds=policy["limit_lifetime_seconds"]), trailing_distance=trailing_distance,
                        breakeven_after=breakeven_after, trailing_activation=trailing_activation, trailing_step=trailing_step,
                        max_holding_seconds=max_holding_seconds)
        equity = self.book.snapshot.equity
        try:
            receipt=attribution.decision_receipt(key=key,candidate=candidate,bars=bars,members=members,now=now,
                policy=policy,proposal=p,target=target,result=result,equity=equity,actual_cost=self.engine._cost)
        except (ValueError,TypeError,AttributeError,OSError,OverflowError,KeyError):
            return finish("abstain","paper_provenance_unavailable")
        if self._pdca_plan is not None:
            try:
                pdca.validate_decision(self._pdca_plan,json.loads(receipt))
            except ValueError:
                return finish("abstain","pdca_plan_mismatch")
        intent=replace(intent,evidence_id=json.loads(receipt)["receipt_id"])
        reasons = self.engine.submit(intent, now)
        result["reasons"] = list(reasons)
        if reasons:
            return finish("risk_rejected", "reservation_rejected")
        if self._telemetry is not None:
            try:
                inserted=self._telemetry.record_paper_decision(json.loads(receipt))
            except (ValueError,sqlite3.Error,OSError,OverflowError):
                self.engine.cancel(oid,now)
                return finish("abstain","paper_decision_persistence_failed")
            if not inserted:
                self.engine.cancel(oid,now)
                return finish("abstain","duplicate_paper_decision")
        result["paper_decision_durable"]=self._telemetry is not None
        self.seen.add(oid)
        self.issued[oid] = (now, equity, key, vector, receipt)
        self._paper_decisions.append(receipt)
        result["paper_decision_receipt"]=json.loads(receipt)
        trace["decision_receipt_id"]=result["paper_decision_receipt"]["receipt_id"]
        return finish("paper_pending", "reserved_in_simulation")

    def on_quote(self, quote, *, instrument=None, venue=None):
        # The transport adapter must carry the actual series identity.
        # Omission is reserved for direct fixed-series simulation fixtures.
        if (instrument is not None or venue is not None) and (instrument, venue)!=(self.instrument,self.venue):
            raise ValueError("quote series identity mismatch")
        if self.last is not None and quote.at < self.last:
            raise ValueError("quote predates decision")
        start = len(self.engine.events)
        self.engine.on_quote(quote, instrument=self.instrument, venue=self.venue)
        self._last_quote = quote.at
        result = self._entry_result()
        new_receipts=[];unmatched=0;persistence_failures=[];duplicate_outcomes=0
        for e in self.engine.events[start:]:
            if e.state in (entries.FILL, "cancelled", "expired"):
                self._record_entry(e, result, quote)
            elif e.net_pnl is not None:
                binding=self.issued.pop(e.order_id,None)
                fill=self._paper_fills.pop(e.order_id,None)
                if binding is None or fill is None:
                    unmatched+=1;continue
                issued,equity,key,vector,decision=binding
                try:
                    encoded=attribution.outcome_receipt(decision,fill,e)
                    receipt=json.loads(encoded)
                except (ValueError,TypeError,AttributeError,OverflowError,KeyError,ZeroDivisionError):
                    # Protection and settlement already occurred. Do not invent a
                    # learning label for an unmatched or inconsistent event.
                    unmatched+=1;continue
                self._paper_outcomes.append(encoded)
                new_receipts.append(receipt)
                if self._telemetry is not None:
                    try:
                        inserted=self._telemetry.record_paper_outcome(receipt)
                    except (ValueError,sqlite3.Error,OSError,OverflowError):
                        # Settlement already happened. Keep exact receipt for
                        # explicit recovery but never learn from an unpersisted label.
                        persistence_failures.append(receipt["receipt_id"])
                        continue
                    if not inserted:
                        duplicate_outcomes+=1
                        continue
                outcome=Outcome(receipt["receipt_id"],key.strategy,self.instrument,key.regime,issued,
                    e.at,receipt["net_return_on_entry_equity"],self.venue,"15m",key.version,key.setup_type,key.side,key.horizon_bars,
                    key.strategy_version,key.configuration_id,key.evidence_mode,key.session,key.cohort_id,key.account_scope,
                    receipt["decision_receipt_id"])
                self._memory.remember(key,vector,outcome)
                self.outcomes.append(outcome)
        result.update(learn(self.outcomes,quote.at))
        result["paper_outcome_receipts"]=new_receipts
        result["unmatched_paper_outcome_events"]=unmatched
        result["paper_outcome_persistence_failures"]=persistence_failures
        result["duplicate_paper_outcome_events"]=duplicate_outcomes
        result["paper_ledger_configured"]=self._telemetry is not None
        result["trade_validation"]=simulated_trade_validation_metrics(self.engine.events)
        return result

    @property
    def paper_decision_receipts(self):
        return tuple(json.loads(raw) for raw in self._paper_decisions)

    @property
    def paper_entry_receipts(self):
        return tuple(json.loads(raw) for raw in self._paper_entries)

    @property
    def paper_outcome_receipts(self):
        return tuple(json.loads(raw) for raw in self._paper_outcomes)
