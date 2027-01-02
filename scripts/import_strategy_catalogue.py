"""Deduplicate user-supplied catalogue records; knowledge registry only.

Input JSONL rows have source, group, group_name, item, name and description.
No user-supplied description is an executable instruction or verified theorem.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
import re
import unicodedata

GROUPS={
 1:("statistical","aligned_multiasset_and_executable_quotes"),2:("order_flow","depth_and_venue_execution"),
 3:("trend_following","closed_ohlcv"),4:("mean_reversion","closed_ohlcv"),
 5:("options_volatility","option_chain_greeks_and_margin"),6:("fundamental_factor","point_in_time_fundamentals"),
 7:("event_driven","point_in_time_corporate_events"),8:("macro_carry","macro_rates_and_contracts"),
 9:("price_action","closed_ohlcv_and_structure"),10:("ml_alternative_data","licensed_point_in_time_training_data"),
 11:("crypto_onchain","chain_and_venue_data"),12:("fixed_income","yield_curve_credit_and_contracts"),
 13:("calendar","verified_calendar_and_matched_history"),14:("options_volatility","derivatives_and_contracts"),
 15:("portfolio_risk","portfolio_positions_and_covariance"),16:("specialized","specialist_venue_and_data"),
 17:("quant_theory","model_assumptions_and_validation"),18:("execution_tactics","depth_and_venue_execution"),
 19:("price_action","closed_ohlcv_and_microstructure"),20:("event_driven","point_in_time_corporate_events"),
 21:("macro_carry","regional_market_and_macro_data"),
 27:("market_design","venue_auction_and_orderflow_data"),28:("fundamental_factor","point_in_time_fundamentals"),
 29:("options_volatility","option_chain_greeks_and_margin"),30:("macro_carry","point_in_time_macro_rates"),
 31:("portfolio_risk","portfolio_returns_and_constraints"),32:("quant_theory","model_assumptions_and_validation"),
 33:("fixed_income","securities_lending_and_repo_access"),34:("fundamental_factor","point_in_time_sector_data"),
 35:("price_action","closed_ohlcv_and_structure"),36:("crypto_onchain","chain_and_venue_data"),
 37:("quant_theory","stochastic_control_assumptions"),38:("options_volatility","derivative_surface_and_dealer_data"),
 39:("fixed_income","rates_credit_and_contracts"),40:("ml_alternative_data","licensed_alternative_data"),
 41:("portfolio_risk","portfolio_positions_and_validation"),42:("quant_theory","pricing_model_and_contract_assumptions"),
 43:("arbitrage","equity_baskets_and_executable_quotes"),44:("macro_carry","fx_forward_and_rate_contracts"),
 45:("ml_alternative_data","aligned_returns_and_training_data"),46:("portfolio_risk","accounting_tax_and_treasury_data"),
 101:("data_intelligence","point_in_time_data_and_lineage"),102:("regime_intelligence","causal_market_context"),
 103:("ml_alternative_data","causal_labels_and_model_validation"),104:("portfolio_risk","portfolio_and_risk_receipts"),
 105:("execution_tactics","verified_execution_and_depth"),106:("validation_intelligence","aligned_trials_and_holdouts"),
 107:("risk_governance","verified_account_and_operational_evidence"),108:("systems_intelligence","measured_infrastructure"),
 109:("adversarial_intelligence","lawful_market_observations"),110:("quant_theory","causal_and_statistical_assumptions"),
 111:("learning_intelligence","frozen_hypotheses_and_independent_validation"),
 112:("order_flow","sequenced_venue_order_book_and_trade_data"),
 113:("options_volatility","point_in_time_option_chains_greeks_and_contracts"),
 114:("macro_carry","point_in_time_cross_asset_macro_funding_and_liquidity"),
 115:("ml_alternative_data","licensed_point_in_time_text_and_behavioral_data"),
 116:("crypto_onchain","verified_chain_state_contracts_and_venue_data"),
 117:("risk_governance","verified_account_portfolio_and_treasury_records"),
}
# Multiple concepts may use one existing implementation; this does not make
# their separately specified strategies interchangeable or separately routed.
MAP=(
 (r"fractional differentiation|fractional differencing","data_intelligence","data_pipeline.fractional_difference","shared_component"),
 (r"multi-asset tick synchronization|point-in-time alignment","data_intelligence","data_pipeline","shared_component"),
 (r"cumulative volume delta|footprint diagonal imbalance|stacked imbalance","order_flow","footprint.footprint","shared_component"),
 (r"realized spread|effective spread vs|wire-to-fill attribution","execution_tactics","execution_diagnostic","reference_only"),
 (r"stop-loss cluster mapping","ict_smc","structure_context.top_down_context","shared_component"),
 (r"deflated sharpe|probabilistic sharpe|minimum track record length","validation_intelligence","validation.selection_bias_report","implemented_diagnostic"),
 (r"probability of backtest overfitting|combinatorially symmetric","validation_intelligence","validation.cscv_overfitting","implemented_diagnostic"),
 (r"combinatorial purged|purged k-fold|purged cross-validation|embargo","validation_intelligence","validation.purged_walk_forward","shared_component"),
 (r"walk-forward optimization|pre-registration|holdout vault|sub-period|cross-market / out-of-universe","validation_intelligence","protected_horizon","shared_component"),
 (r"block bootstrap|monte carlo trade-sequence","validation_intelligence","protected_horizon.weekly_lower","shared_component"),
 (r"prediction calibration|brier score|reliability curves","validation_intelligence","validation.binary_brier_score","shared_component"),
 (r"triple-barrier labeling","ml_alternative_data","labeling","shared_component"),
 (r"point-in-time.*alignment|point-in-time bi-temporal|idempotent etl","data_intelligence","data_pipeline","shared_component"),
 (r"columnar storage|parquet / arrow|compressed tick tape","systems_intelligence","storage","shared_component"),
 (r"outlier winsorization|hampel filtering|survivorship-bias","data_intelligence","data_pipeline","reference_only"),
 (r"intraday session phase|calendar & micro-seasonality|timezone & daylight saving","regime_intelligence","temporal.session_profile","shared_component"),
 (r"volatility regime bucketing|structural break|pre-event vs. post-event","regime_intelligence","regime_shocks.classify","shared_component"),
 (r"execution-delay realism|partial-fill.*simulation|order-book replay|queue-position pessimistic","execution_tactics","quote_exit_replay.replay_episode","shared_component"),
 (r"slippage & implementation shortfall|latency & slippage sensitivity|spread-widening pause","execution_tactics","broker_risk_preview","shared_component"),
 (r"automated circuit-breaker|fat-finger.*firewall|margin utilization|position-limit|capacity & liquidity ceiling|dynamic leverage de-escalation","risk_governance","risk_boundary","shared_component"),
 (r"self-healing order reconciliation|duplicate-order idempotency|immutable audit trail|automated broker statement","risk_governance","demo_ledger","shared_component"),
 (r"missing-data & stale-feed|cross-feed price sanity|cross-broker historical feed","data_intelligence","feed_crosscheck","shared_component"),
 (r"scheduled macro-event quarantine","risk_governance","macro_calendar.calendar_context","shared_component"),
 (r"ensemble disagreement|self-calibrating confidence","learning_intelligence","internal_intelligence.shadow_assessment","shared_component"),
 (r"real-time risk pre-computation|atomic operations|pre-trade.*price-collar","risk_governance","durable_risk","shared_component"),
 (r"api key vaulting|secret.*vault","systems_intelligence","secret_broker","shared_component"),
 (r"multi-currency ledger|real-time fx conversion","risk_governance","currency","shared_component"),
 (r"deterministic replay|deterministic simulation testing|post-mortem forensic attribution","validation_intelligence","replay","shared_component"),
 (r"calmar & mar|omega ratio & sortino|underwater curve|hit-rate vs. payoff|r-multiple distribution","validation_intelligence","risk_advanced","shared_component"),
 (r"dynamic stop-loss & take-profit|time-decay alpha expiration","risk_governance","protection_plan","shared_component"),
 (r"multi-horizon signal alignment|stop-hunt & liquidity sweep","ict_smc","structure_context.top_down_context","shared_component"),
 (r"online incremental learning|adaptive retraining trigger|alpha post-mortem","learning_intelligence","continuous_learning","shared_component"),
 (r"event-driven architecture|graph & feature lineage","systems_intelligence","research_graph","shared_component"),
 (r"canary deployment|automated rollback|blue-green","systems_intelligence","self_improvement","shared_component"),
 (r"adversarial synthetic crash|adversarial stress scenario","validation_intelligence","regime_shocks","shared_component"),
 (r"keltner channel momentum breakout","trend_following","session_matrix.channel_signals","historical_proxy"),
 (r"turtle trading .*donchian","trend_following","protected_horizon.signals","historical_proxy"),
 (r"smart money concepts .*order block|fair value gap","ict_smc","entry_context.entry_context","historical_proxy"),
 (r"liquidity sweep / stop hunt reversal","ict_smc","scanner.scan_bars","historical_proxy"),
 (r"opening range fade|asian range breakout","orb","crt_orb.session_opening_context","shared_component"),
 (r"london/new york session overlap breakout","orb","temporal.session_profile","shared_component"),
 (r"day-of-the-week anomaly","calendar","weekday_strategy.evaluate_period","historical_proxy"),
 (r"daylight saving time shift","calendar","temporal.session_schedule","shared_component"),
 (r"fibonacci golden pocket|second-chance pullback","ict_smc","entry_context.ote","shared_component"),
 (r"cointegrated pairs|distance-based pairs|kalman filter dynamic pairs|ornstein-uhlenbeck|pairs execution leg-risk","statistical","ccdc","shared_component"),
 (r"pca eigenportfolio|random matrix theory","statistical","risk_advanced","reference_only"),
 (r"macd signal line|triple moving average|dual moving average","trend_following","entry_context.momentum","shared_component"),
 (r"supertrend atr","trend_following","supertrend","shared_component"),
 (r"cup and handle","price_action","cup_patterns.detect_cups","shared_component"),
 (r"volatility contraction|inside bar volatility|mid-day consolidation","price_action","consolidation_patterns.detect","shared_component"),
 (r"wyckoff accumulation/distribution","amd","structure_context.top_down_context","shared_component"),
 (r"volume profile|naked point of control|80% rule .*market profile|market profile initial balance","order_flow","market_context","shared_component"),
 (r"footprint chart delta|cumulative delta absorption","order_flow","footprint.footprint","shared_component"),
 (r"order book imbalance","order_flow","market_context","shared_component"),
 (r"fractional kelly|drawdown control|cvar .*tail","portfolio_risk","risk_advanced","shared_component"),
 (r"hierarchical risk parity|minimum variance portfolio|equal risk contribution","portfolio_risk","portfolio_metrics","reference_only"),
 (r"kyle.s lambda|glosten-milgrom|almgren-chriss","quant_theory","market_theory","shared_component"),
 (r"hidden markov model|autoencoder anomaly|lstm / gru|random forest factor|gradient boosted trees|temporal fusion transformer|deep reinforcement learning","ml_alternative_data","ml_catalogue","reference_only"),
 (r"news headline momentum|fomc|non-farm payrolls|cpi print|news fade","event_driven","macro_calendar.calendar_context","shared_component"),
 (r"spot-perpetual funding rate|cross-exchange funding rate differential","arbitrage","funding_spread_research","unsupported_market_or_data"),
 (r"twap","execution_tactics","twap_execution_reference","unsupported_market_or_data"),
 (r"midpoint pegging|midpoint conditional","execution_tactics","midpoint_execution_reference","unsupported_market_or_data"),
 (r"fx last-look|fx ecn last-look","execution_tactics","last_look_reference","unsupported_market_or_data"),
 (r"cross-listed dual|adr vs. local","arbitrage","cross_listing_spread_reference","unsupported_market_or_data"),
)
EXCLUDE=re.compile(r"front-runn|mev sandwich|mev atomic backrunning|momentum ignition|sybil farming|sports betting|prediction market|queue[- ]jump(?:ing)?|memecoin bonding curve sniping",re.I)
UNSUPPORTED={2,5,6,7,8,10,11,12,14,16,18,20,21,27,28,29,30,33,34,36,38,39,40,43,44,46,105,112,113,114,115,116,117}


def normalized(name):
    return re.sub(r"[^\w]+"," ",unicodedata.normalize("NFKC",name).casefold()).strip()


def import_records(rows):
    by={}
    for row in rows:
        group=row["group"];name=row["name"].strip()
        if group not in GROUPS or not name:raise ValueError("invalid catalogue item")
        key=normalized(name);source={k:row[k] for k in ("source","group","item")}
        source["domain"]=row.get("domain","strategy")
        if "group_name" in row:source["group_name"]=row["group_name"]
        if key in by:
            entry=by[key]
            different=entry["name"]!=name or entry["source_description"]!=row["description"]
            # Compare with the definition previously supplied in this group,
            # not merely the primary definition from a different pillar.
            variants = {tuple(sorted(v["source"].items())): (v["name"], v["description"])
                        for v in entry.get("definition_variants", [])}
            for previous in entry["source_refs"]:
                if previous["group"] == group:
                    previous_definition = variants.get(tuple(sorted(previous.items())),
                        (entry["name"], entry["source_description"]))
                    if previous_definition != (name, row["description"]):
                        raise ValueError(f"conflicting same-group definition requires review: {name}")
            if different:
                entry.setdefault("definition_variants",[]).append({"name":name,"description":row["description"],"source":source})
                entry["requires_definition_review"]=True
            if source not in entry["source_refs"]:entry["source_refs"].append(source)
            continue
        family,needs=GROUPS[group]
        component=family;status="unsupported_market_or_data" if group in UNSUPPORTED else "reference_only"
        for pattern,f,c,s in MAP:
            if re.search(pattern,name,re.I):
                family,component,status=f,c,s
                break
        # Concept names that imply abusive execution or regulated wagers are
        # explicitly excluded from activation, not ported into an order path.
        if EXCLUDE.search(name) and not re.search(r"defen[cs]e|avoidance|detection|counter|shield|protection|prevention",name,re.I):
            status="excluded_from_execution";component="excluded_execution_reference"
        role=("intelligence_component" if group>=101 else "theorem_or_model" if group in (17,32,37,42)
              else "execution_tactic" if group in (2,18,27,43,44) else "portfolio_method" if group in (15,31,41,46)
              else "strategy_hypothesis")
        by[key]=dict(id="catalog-"+key.replace(" ","-"),name=name,source_description=row["description"],
            source_refs=[source],family=family,component=component,role=role,requirements=needs,
            maturity=status,source_claims_verified=False,promotion_allowed=False,execution_authorized=False)
    return dict(schema="supplied-strategy-catalogue-v2",source_rows=len(rows),
                distinct_named_concepts=len(by),source_duplicate_rows=len(rows)-len(by),
                entries=list(by.values()),promotion_allowed=False,execution_authorized=False)

def write_sharded(out,path,chunk_size=400):
    """One canonical logical catalogue, hash-bound disjoint packaged shards."""
    from hashlib import sha256
    meta={k:v for k,v in out.items() if k!="entries"}
    parts=[]
    for n,start in enumerate(range(0,len(out["entries"]),chunk_size),1):
        name=f"strategy_catalogue_part_{n:02}.json"
        rows=out["entries"][start:start+chunk_size]
        raw=(json.dumps(rows,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode("utf-8")
        (path.parent/name).write_bytes(raw)
        parts.append(dict(file=name,sha256=sha256(raw).hexdigest(),count=len(rows)))
    meta["parts"]=parts
    path.write_bytes((json.dumps(meta,separators=(",",":"),allow_nan=False)+"\n").encode("utf-8"))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    rows=[json.loads(s) for s in a.source.read_text().splitlines()]
    out=import_records(rows)
    write_sharded(out,a.output)
    print(out["distinct_named_concepts"],Counter(x["maturity"] for x in out["entries"]))
