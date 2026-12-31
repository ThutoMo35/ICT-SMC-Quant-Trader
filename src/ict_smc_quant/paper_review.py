"""Offline explanations of completed decisions, isolated from submission and risk."""
from math import isfinite

from .llm_orchestration import Budget, Orchestrator

_REASONS = {
    "precision_entry_unqualified": "The one-minute trigger did not confirm the proposed direction and higher-timeframe setup.",
    "macro_calendar_unqualified": "The calendar check could not clear the proposed entry.",
    "weekday_not_validated": "The strategy lacks qualifying evidence for this instrument and weekday.",
    "strategy_rule_unqualified": "The selected strategy rule did not confirm the entry.",
    "pd_array_unqualified": "The entry failed the required premium, discount or retracement check.",
    "invalid_categorical_uncertainty": "The model outputs or uncertainty limits failed validation.",
    "entropy_evidence_missing": "At least one forecast lacks the required outcome probabilities.",
    "high_predictive_entropy": "The combined forecast exceeded the uncertainty limit.",
    "model_probability_disagreement": "The models disagreed beyond the configured limit.",
    "nonpositive_outcome_direction": "The combined forecast did not favor a positive net outcome.",
    "invalid_model_pool_evidence": "The model history or trading cost inputs failed validation.",
    "spread_forecast_unqualified": "The spread-tail cost forecast was absent, incompatible, stale or could not clear the trading cost hurdle.",
    "fx_model_review_unqualified": "The model comparison or FX cost review could not clear this entry.",
    "paper_provenance_unavailable": "The simulator could not verify the evidence for this decision.",
    "pdca_plan_mismatch": "The evaluation differed from the registered improvement plan.",
    "footprint_unqualified":"Trade-level footprint is missing, stale, incomplete or has unknown aggressor sides.",
    "crosscheck_unqualified":"Reference data absent, incompatible or disagreeing at the exact closed-bar timestamp.",
    "invalid_entry_zone":"No valid directional zone and protective stop.",
    "session_affinity_unqualified":"No historically qualified strategy/session/instrument cell; entry review blocked.",
    "top_down_not_aligned": "Higher timeframes and the M15 trigger did not align; entry review blocked.",
    "no_setup": "No current ICT/SMC setup.",
    "direction_conflict": "The scanner did not agree on the proposed side.",
    "duplicate_setup": "This setup was already reserved.",
    "dynamic_fx_unavailable": "Exit-time currency conversion is unavailable.",
    "no_forecast": "No forecast was supplied.",
    "model_limit": "Too many forecast models.",
    "invalid_forecast": "Invalid or duplicate model estimate.",
    "forecast_error": "The forecast adapter failed.",
    "forecast_scope_mismatch": "The forecast is missing or mismatches the proposed terms.",
    "forecast_time_mismatch": "Forecast timing does not match the available bar data.",
    "insufficient_evidence": "The evidence did not clear the review threshold.",
    "reservation_rejected": "The simulation risk or order checks rejected the proposal.",
    "paper_cycle_persistence_failed":"Decision coverage could not be saved; new simulated intent withdrawn.",
    "paper_decision_persistence_failed":"Decision evidence could not be saved; new simulated intent withdrawn.",
    "duplicate_paper_decision":"Previously recorded simulation decision; no new entry.",
    "reserved_in_simulation": "Paper entry reserved. A fill still requires a later quote.",
    "stale_bars": "The latest closed bar is stale.",
    "crash_proxy": "The crash threshold blocked entry.",
    "jump": "An abrupt price move blocked entry.",
    "gap": "The opening gap blocked entry.",
    "data_discontinuity": "Missing intervals require a fresh contiguous window.",
    "warmup": "More closed bars are needed.",
    "unresolved_volatility": "The volatility scale could not be established.",
}
_REGIMES = {"range", "directional_or_mixed", "range_breakout", "crash_proxy", "jump",
            "gap", "data_discontinuity", "warmup", "unresolved_volatility"}


def explain_decision(result, *, model=None):
    """An optional trusted local model can prioritize one verified fact, never add prose.

    Invoke after cycle(). No runtime reference, tools, raw market text, model names,
    account data or secrets cross the review boundary. All facts remain visible.
    """
    trace = result["trace"]
    reason, regime = trace["reason"], trace["regime"]
    if (result["execution_authorized"] is not False or trace["execution_authorized"] is not False
            or reason not in _REASONS or regime not in _REGIMES):
        raise ValueError("invalid paper decision")
    scan = (f"Current scanner setups {len(trace['setup_ids'])}." if trace["scan_ran"]
            else "Entry scan skipped.")
    facts = {"decision": _REASONS[reason],
             "market": f"Regime {regime.replace('_', ' ')}. {scan}"}
    refs = {"decision": ["trace.reason"], "market": ["trace.regime", "trace.scan_ran", "trace.setup_ids"]}
    edge = result.get("assessment", {}).get("conservative_net_bps")
    if type(edge) in (int, float) and isfinite(edge):
        facts["forecast"] = f"Lowest model estimate after costs and uncertainty {edge:.2f} bps."
        refs["forecast"] = ["assessment.conservative_net_bps"]
    if "session_affinity" in result:
        facts["session_affinity"]="Exact session-pair qualification: "+result["session_affinity"]["status"]+"."
        refs["session_affinity"]=["session_affinity.status","session_affinity.bucket"]
    if "case_memory" in result:
        matches = result["case_memory"]
        count = len(matches["observation_ids"])
        mean = matches["mean_return_bps"]
        if count == 30 and type(mean) in (float, int) and isfinite(mean):
            facts["history"] = f"Mean account return across 30 similar paper outcomes {mean:.2f} bps."
        else:
            facts["history"] = f"Only {count} comparable paper outcomes. No mean reported."
        refs["history"] = ["case_memory.observation_ids", "case_memory.mean_return_bps"]

    focus, source = "decision", "local"
    if model is not None:
        # Retrieval + one model call. Synchronous deadline checking is cooperative.
        reviewer = Orchestrator(model, budget=Budget(calls=2, seconds=2, workers=1))
        try:
            answer = reviewer.rag(
                'Return only {"focus": "<one supplied fact ID>"}. Prioritize a useful detail.',
                lambda _: dict(facts),
            )
            if (type(answer) is dict and set(answer) == {"focus"}
                    and type(answer["focus"]) is str and answer["focus"] in facts):
                focus, source = answer["focus"], "model_selection"
            else:
                source = "invalid_selection"
        except Exception:
            source = "review_unavailable"
    return {"source": source, "focus": focus, "facts": facts, "references": refs,
            "execution_authorized": False}
