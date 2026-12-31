"""Internal research orchestration. Never grants execution authority."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from .cross_strategy_inference import infer, paired_effect
from .strategy_registry import research_features, catalogue_summary
from .spread_forecast import SpreadForecast

@dataclass(frozen=True, slots=True)
class ForecastScope:
    """Terms behind a side-relative gross return estimate for a paper proposal."""
    side: str
    entry: float
    stop: float
    target: float
    horizon_bars: int

    def __post_init__(self):
        if (self.side not in ("buy", "sell") or type(self.horizon_bars) is not int
                or self.horizon_bars < 1
                or not all(type(x) in (int, float) and isfinite(x) and x > 0
                           for x in (self.entry, self.stop, self.target))
                or not (self.stop < self.entry < self.target if self.side == "buy"
                        else self.target < self.entry < self.stop)):
            raise ValueError("invalid forecast scope")


@dataclass(frozen=True)
class ModelEstimate:
    model_id: str
    instrument: str
    venue: str
    available_at: datetime
    trained_through: datetime
    gross_bps: float
    uncertainty_bps: float
    version: str
    scope: ForecastScope | None = None
    class_labels: tuple[str,...] | None = None
    class_logits: tuple[float,...] | None = None
    class_temperature: float = 1.0

def categorical_uncertainty_review(estimates, *, max_entropy=.8, max_disagreement=.1):
    """Optional veto-only proposal-outcome review; never calibrates or promotes.

    The caller supplies logits for the same already scope-validated proposal,
    instrument, venue, model version, and horizon. Raw bps are not logits.
    """
    from .sequence_intelligence import softmax_entropy, ensemble_entropy
    if (not all(type(x) in (int,float) and isfinite(x) and 0<=x<=1 for x in (max_entropy,max_disagreement))):
        raise ValueError("invalid experimental entropy ceilings")
    base=dict(status="entropy_evidence_missing",execution_authorized=False,
              promotion_allowed=False,advisory_only=True,
              calibration_verified=False,thresholds_validated=False,
              max_normalized_entropy=max_entropy,max_normalized_disagreement=max_disagreement)
    if not estimates:return base
    supplied=[m for m in estimates if m.class_labels is not None or m.class_logits is not None]
    if not supplied:return base
    outputs=[];members=[]
    for m in supplied:
        if m.class_labels!=("nonpositive_net","positive_net") or m.class_logits is None or len(m.class_logits)!=2:
            raise ValueError("proposal net-outcome logits must use explicit aligned binary classes")
        # Runtime review freezes temperature at 1 until a separately fitted,
        # independently validated calibration receipt exists.
        if type(m.class_temperature) not in (int,float) or m.class_temperature!=1:
            raise ValueError("runtime categorical temperature must remain one")
        result=softmax_entropy(m.class_logits,m.class_temperature)
        outputs.append(result["probabilities"])
        members.append(dict(model_id=m.model_id,version=m.version,
                            normalized_entropy=result["normalized_entropy"]))
    if len(supplied)!=len(estimates):
        return dict(base,available_members=len(supplied),required_members=len(estimates))
    diag=ensemble_entropy(outputs)
    high=diag["mixture_normalized_entropy"]>max_entropy
    disagree=diag["normalized_js_disagreement"]>max_disagreement
    adverse=diag["mean_distribution"][1]<=.5
    reason="high_predictive_entropy" if high else "model_probability_disagreement" if disagree else "nonpositive_outcome_direction" if adverse else "entropy_advisory_clear"
    return dict(base,status=reason,members=members,**{k:v for k,v in diag.items() if k not in base})

def shadow_assessment(*, events, closes, estimates, observations, as_of,
                      instrument, venue, cost_bps, max_age=timedelta(minutes=15)):
    if as_of.utcoffset() is None or not isfinite(cost_bps) or cost_bps<0 or max_age<=timedelta(0):
        raise ValueError("invalid assessment context")
    relevant=[e for e in events if e.instrument==instrument and e.venue==venue]
    eligible=[e for e in relevant if e.available_at.utcoffset() is not None and as_of-max_age<=e.available_at<=as_of]
    links=infer(eligible,as_of)
    features=research_features(closes)
    accepted={}
    for m in estimates:
        if (m.instrument,m.venue)!=(instrument,venue): continue
        if m.available_at.utcoffset() is None or m.trained_through.utcoffset() is None:
            raise ValueError("naive model timestamp")
        if not m.trained_through<m.available_at<=as_of or m.available_at<as_of-max_age:
            continue
        if not all(isfinite(v) for v in (m.gross_bps,m.uncertainty_bps)) or m.uncertainty_bps<0:
            raise ValueError("invalid estimate")
        if not m.model_id or not m.version or m.model_id in accepted:
            raise ValueError("invalid or duplicate model")
        accepted[m.model_id]=m.gross_bps-cost_bps-m.uncertainty_bps
    effect=paired_effect(observations,as_of)
    # Conservative diagnostic only; no unvalidated confidence amplification.
    lower=min(accepted.values()) if accepted else None
    conflict=any(x["relation"]=="conflict" for x in links)
    # Deterministic evidence board inspired by analyst/researcher separation.
    # No invented analyst narrative or simulated LLM debate.
    roles={"technical":[],"fundamental_macro":[],"sentiment_news":[],"market_flow":[]}
    for e in eligible:
        role=("fundamental_macro" if e.family=="external_macro" else "sentiment_news" if e.family=="external_sentiment" else
              "market_flow" if e.family in ("external_flow","external_positioning") else "technical")
        roles[role].append(e.event_id)
    bullish=[e.event_id for e in eligible if e.direction==1]
    bearish=[e.event_id for e in eligible if e.direction==-1]
    board=dict(analyst_evidence=roles,bullish_evidence=bullish,bearish_evidence=bearish,
               missing_roles=[k for k,v in roles.items() if not v],opposing_evidence_available=bool(bullish and bearish),
               independent_evidence_not_established=True,conflict=conflict,
               reviewer="deterministic_structured_evidence",risk_review="separate_hard_governor_required",
               execution_authorized=False)
    return {"mode":"shadow","instrument":instrument,"venue":venue,
            "as_of":as_of.isoformat(),"features":features,"links":links,
            "model_net_lower_bps":accepted,"conservative_net_bps":lower,
            "relationship_effect":effect,"conflict":conflict,"research_board":board,"strategy_catalogue":catalogue_summary(),
            "status":"review" if features and lower is not None and lower>0 and not conflict else "abstain",
            "execution_authorized":False,"user_interface":False}


def optimization_needs_check(matrix, ablation, selection_bias=None):
    """HCIDM research readiness report; deficits are explicit and evidence-based."""
    ranked=[]
    for row in matrix.get("cells",[]):
        if row.get("bucket")=="ALL":ranked.append(row)
    accepted=[r for r in matrix.get("cells",[]) if r.get("status")=="research_candidate_not_promoted"]
    candidates=[r for r in ranked if r["test"]["12"]["n"]>=20 and r["test"]["12"]["mean_bps"] is not None]
    candidates.sort(key=lambda r:r["test"]["12"]["mean_bps"],reverse=True)
    variants=ablation.get("variants",{})
    model_checks=[]
    for name,v in variants.items():
        model_checks.append(dict(model=name,brier=v["test_brier"],base_rate_brier=v["base_rate_brier"],
              passes_calibration_control=v["test_brier"]<v["base_rate_brier"],validation_gate=v["validation_gate"],
              later_trades=v["test_selected"],later_net_12bps=v["metrics"]["12"]["mean_net_trade_return"],
              execution_authorized=False))
    needs=[]
    if not isinstance(selection_bias,dict) or selection_bias.get("status")!="diagnostic_screen_pass":needs.append("selection_bias_diagnostic_unqualified_or_unavailable")
    if not accepted:needs.append("no_session_cell_passes_discovery_and_later_cost_stress")
    if any(r["test"]["6"]["mean_bps"] is not None and r["test"]["6"]["mean_bps"]>0 and r["test"]["12"]["mean_bps"]<=0 for r in candidates):
        needs.append("cost_sensitive_strategy_requires_execution_cost_research")
    if not model_checks:needs.append("model_training_unavailable_or_insufficient")
    if model_checks and not any(x["passes_calibration_control"] for x in model_checks):
        needs.append("calibration_and_regularization_before_complexity")
    if any(x["later_trades"]<20 for x in model_checks):needs.append("insufficient_later_trade_evidence")
    if matrix.get("segments",1)>1:needs.append("data_gaps_require_venue_calendar_and_quote_validation")
    learning=bundled_learning_family_audit()
    if not any(v.get("brier",1.)<learning["prior_brier"] for v in (*learning["supervised"].values(),learning["hybrid"])):
        needs.append("historical_supervised_and_hybrid_models_do_not_beat_prior")
    if not any(v["mae"]<v["baseline_mae"] for v in learning["sequence"].values()):
        needs.append("historical_sequence_and_lora_models_do_not_beat_simple_mean")
    stack=learning.get("dependent_stack_audit",{})
    if stack.get("historical_gate_pass") is not True:
        needs.append("dependent_stack_requires_independent_net_edge_not_just_interlinking")
    logic_review=learning.get("logic_gate_audit",{})
    if not logic_review.get("qualified"):
        needs.append("logic_gate_confluence_no_cost_adjusted_edge")
    if logic_review.get("pd_or_ote_redundant") is True:
        needs.append("pd_or_ote_is_duplicate_evidence")
    orb=learning.get("eurusd_london_orb_locked_audit",{})
    if orb.get("qualified") is not True:
        needs.append("eurusd_london_orb_locked_cost_adjusted_edge_unqualified")
    stress=learning.get("stage3_drawdown_stress_audit",{})
    if stress.get("qualified") is not True:
        needs.append("historical_drawdown_tail_stress_unqualified")
    needs.append("contextual_exit_learning_requires_verified_paired_quote_cost_receipts")
    needs.extend(("multiple_testing_adjustment_required","independent_untouched_future_paper_required","real_bid_ask_fee_funding_contract_required"))
    return dict(status="research_not_ready_for_promotion",qualified_cells=len(accepted),needs=needs,
                best_exploratory_rules=[dict(strategy=x["strategy"],later_mean_bps_12=x["test"]["12"]["mean_bps"],n=x["test"]["12"]["n"]) for x in candidates[:3]],
                model_checks=model_checks,historical_learning_audit=learning,execution_authorized=False,promotion_allowed=False)


@dataclass(frozen=True, slots=True)
class FXFrictionEvidence:
    instrument: str
    venue: str
    side: str
    horizon_bars: int
    available_at: datetime
    spread_bps: float
    roundtrip_commission_bps: float
    adverse_swap_bps: float
    slippage_gap_reserve_bps: float
    source: str
    spread_forecast: SpreadForecast | None = None

def fx_friction_review(evidence, estimates, *, instrument, venue, scope, as_of, require_spread_forecast=False):
    """Conservative 2.5x full round-trip hurdle over explicit cost components.

    Inputs are advisory observations from the caller, not independently
    authenticated broker receipts. Missing costs cannot be interpreted as zero.
    Uses side-relative bps, equally for BUY and SELL, not invented Kelly odds.
    """
    result=dict(status="cost_evidence_unavailable",execution_authorized=False,advisory_only=True)
    if type(evidence) is not FXFrictionEvidence or not estimates:return result
    if ((evidence.instrument,evidence.venue,evidence.side,evidence.horizon_bars)!=
        (instrument,venue,scope.side,scope.horizon_bars) or evidence.available_at.utcoffset()!=timedelta(0)
        or as_of.utcoffset()!=timedelta(0) or not as_of-timedelta(seconds=5)<=evidence.available_at<=as_of
        or not isinstance(evidence.source,str) or not evidence.source.strip()):return result
    costs=(evidence.spread_bps,evidence.roundtrip_commission_bps,evidence.adverse_swap_bps,evidence.slippage_gap_reserve_bps)
    if any(type(v) not in (int,float) or not isfinite(v) or v<0 for v in costs) or not costs[0]>0:return result
    forecast=evidence.spread_forecast
    if require_spread_forecast and forecast is None:return result
    supplemental=0.
    if forecast is not None:
        if (type(forecast) is not SpreadForecast or forecast.status!="advisory_forecast"
                or (forecast.instrument,forecast.venue,forecast.source_id,forecast.horizon_bars)!=
                   (instrument,venue,evidence.source,scope.horizon_bars)
                or not as_of-timedelta(seconds=5)<=forecast.issued_at<=as_of):
            return result
        # A spread forecast can only add a reserve ABOVE the actual observed
        # spread; never replace it or discount commission, swap or slippage.
        conservative_upper=max(forecast.upper_bps,forecast.all_session_upper_bps)
        supplemental=max(0.,conservative_upper-evidence.spread_bps)
        result.update(observed_spread_bps=evidence.spread_bps,forecast_upper_bps=conservative_upper,
                      session_upper_bps=forecast.upper_bps,all_session_upper_bps=forecast.all_session_upper_bps,
                      supplemental_spread_reserve_bps=supplemental,spread_forecast_method=forecast.method,
                      spread_forecast_evidence_sha256=forecast.evidence_sha256,
                      spread_forecast_issued_at=forecast.issued_at.isoformat(),
                      spread_forecast_receipt_basis=forecast.receipt_basis,
                      spread_forecast_statistical_qualification="unverified")
    total=sum(costs)+supplemental
    if not isfinite(total):return result
    if any(type(m) is not ModelEstimate or m.scope!=scope or (m.instrument,m.venue)!=(instrument,venue)
           or not isfinite(m.gross_bps) or not isfinite(m.uncertainty_bps) or m.uncertainty_bps<0
           or not m.trained_through<m.available_at<=as_of for m in estimates):return result
    lower=min(m.gross_bps-m.uncertainty_bps for m in estimates)
    hurdle=2.5*total
    net=lower-total
    if not all(isfinite(v) for v in (hurdle,lower,net)):return result
    return dict(result,status="advisory_cost_clear" if lower>hurdle else "below_full_cost_hurdle",
                total_cost_bps=total,required_gross_lower_bps=hurdle,conservative_gross_lower_bps=lower,
                conservative_net_lower_bps=net,broker_costs_independently_verified=False)



def bundled_learning_family_audit():
    """Prior-viewed model evidence, not current forecasts or execution permission."""
    from importlib.resources import files
    import json
    data=json.loads(files("ict_smc_quant").joinpath("resources/learning_family_audit.json").read_text(encoding="utf-8"))
    if (data.get("protocol")!="prior-viewed-learning-audit-v1"
        or data.get("prior_viewed_development") is not True or data.get("execution_authorized") is not False
        or data.get("promotion_allowed") is not False):
        raise ValueError("invalid historical learning evidence")
    return data
