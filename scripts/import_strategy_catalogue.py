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
}
# Multiple concepts may use one existing implementation; this does not make
# their separately specified strategies interchangeable or separately routed.
MAP=(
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
EXCLUDE=re.compile(r"front-runn|mev sandwich|mev atomic backrunning|momentum ignition|sybil farming|sports betting|prediction market|queue jumping|memecoin bonding curve sniping",re.I)
UNSUPPORTED={2,5,6,7,8,10,11,12,14,16,18,20,21}


def normalized(name):
    return re.sub(r"[^\w]+"," ",unicodedata.normalize("NFKC",name).casefold()).strip()


def import_records(rows):
    by={}
    for row in rows:
        group=row["group"];name=row["name"].strip()
        if group not in GROUPS or not name:raise ValueError("invalid catalogue item")
        key=normalized(name);source={k:row[k] for k in ("source","group","item")}
        if key in by:
            entry=by[key]
            if entry["name"]!=name or entry["source_description"]!=row["description"]:
                raise ValueError("conflicting duplicate catalogue descriptions require review")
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
        if EXCLUDE.search(name):
            status="excluded_from_execution";component="excluded_execution_reference"
        role="theorem_or_model" if group==17 else "execution_tactic" if group in (2,18) else "portfolio_method" if group==15 else "strategy_hypothesis"
        by[key]=dict(id="catalog-"+key.replace(" ","-"),name=name,source_description=row["description"],
            source_refs=[source],family=family,component=component,role=role,requirements=needs,
            maturity=status,source_claims_verified=False,promotion_allowed=False,execution_authorized=False)
    return dict(schema="supplied-strategy-catalogue-v1",source_rows=len(rows),
                distinct_named_concepts=len(by),source_duplicate_rows=len(rows)-len(by),
                entries=list(by.values()),promotion_allowed=False,execution_authorized=False)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    rows=[json.loads(s) for s in a.source.read_text().splitlines()]
    out=import_records(rows)
    a.output.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n")
    print(out["distinct_named_concepts"],Counter(x["maturity"] for x in out["entries"]))
