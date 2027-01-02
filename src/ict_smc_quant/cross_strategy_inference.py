"""Evidence relationships, not execution authorization or causal proof."""
from dataclasses import dataclass
from datetime import datetime
from math import isfinite, sqrt
from statistics import mean, stdev

@dataclass(frozen=True)
class Evidence:
    event_id: str
    family: str
    root_id: str
    instrument: str
    venue: str
    direction: int
    available_at: datetime

def infer(events, as_of):
    if as_of.tzinfo is None: raise ValueError("timezone required")
    unique={}
    for e in events:
        if e.available_at.tzinfo is None or e.direction not in (-1,1) or not e.root_id:
            raise ValueError("invalid evidence")
        if e.available_at<=as_of:
            unique[(e.instrument,e.venue,e.event_id,e.family)]=e
    groups={}
    for e in unique.values():
        groups.setdefault((e.instrument,e.venue),[]).append(e)
    links=[]
    for key, items in groups.items():
        for i,a in enumerate(items):
            for b in items[i+1:]:
                if a.family==b.family: continue
                relation=("shared_evidence" if a.root_id==b.root_id else
                          "agreement" if a.direction==b.direction else "conflict")
                links.append(dict(instrument=key[0],venue=key[1],left=a.event_id,
                    right=b.event_id,families=sorted((a.family,b.family)),
                    relation=relation,independent=False,execution_authorized=False))
    return links

def paired_effect(observations, as_of, minimum=30):
    """Matched net-return differences; only matured outcomes.
    Descriptive uncertainty, not a significance test for dependent market data.
    """
    if as_of.tzinfo is None or minimum<2: raise ValueError("invalid cutoff")
    seen=set(); values=[]
    for key, resolved_at, combined, baseline in observations:
        if resolved_at.tzinfo is None: raise ValueError("timezone required")
        if resolved_at>as_of: continue
        if key in seen: raise ValueError("duplicate observation")
        seen.add(key)
        if not all(isfinite(v) for v in (combined,baseline)): raise ValueError("invalid return")
        values.append(combined-baseline)
    n=len(values)
    return dict(n=n,mean_increment=mean(values) if n else None,
        descriptive_se=stdev(values)/sqrt(n) if n>1 else None,
        status="requires_block_bootstrap_and_holdout" if n>=minimum else "insufficient_data",
        execution_authorized=False)


# Shared structure phenomena belong to one family, not multiple independent votes.
STRATEGY_FAMILIES={
    "smc":("erl_sweep_reversal","irl_sweep_reversal","fvg_continuation","bos_continuation",
           "cisd_displacement_proxy","validated_fvg","validated_order_block"),
    "crt":("crt",),
    "orb":("orb_sydney","orb_tokyo","orb_london","orb_new_york"),
    "channel":("keltner_breakout","keltner_reversion","pretzel_mini_pup_proxy"),
}
COMBINATIONS=("combo_smc_crt","combo_smc_orb","combo_smc_channel")


def combine_signal_map(by, stamps, scopes):
    """SMC anchor now and supporter now or last two closed same-scope bars.

    Input events indexed by closed-bar timestamp. All participating-family
    directions must be unopposed; correlated evidence is not independent votes.
    Returns causal shadow signals, not an override of risk or a prediction.
    """
    from collections import defaultdict
    if len(stamps)!=len(scopes) or any(b<=a for a,b in zip(stamps,stamps[1:])):
        raise ValueError("invalid composition sequence")
    out={c:defaultdict(set) for c in COMBINATIONS}
    def dirs(family, ix):
        return {d for n in STRATEGY_FAMILIES[family] for i in ix
                for d in by.get(n,{}).get(stamps[i],set())}
    for i,t in enumerate(stamps):
        current=dirs("smc",[i])
        if len(current)!=1:
            continue
        recent=[j for j in range(max(0,i-2),i+1) if scopes[j]==scopes[i]]
        if dirs("smc",recent)!=current:
            continue
        for support in ("crt","orb","channel"):
            if dirs(support,recent)==current:
                out["combo_smc_"+support][t].update(current)
    return out
