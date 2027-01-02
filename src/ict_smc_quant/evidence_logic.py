"""Three-valued advisory evidence logic. Never authorizes orders."""
from itertools import product

def _state(v):
    if v is None or type(v) is bool:return v
    raise ValueError("evidence must be true, false or unknown")

def logic(op,*items):
    vals=tuple(_state(v) for v in items)
    if op=="NOT":
        if len(vals)!=1:raise ValueError("NOT requires one evidence input")
        return None if vals[0] is None else not vals[0]
    if op not in ("AND","OR","XOR") or len(vals)<2:raise ValueError("invalid evidence operation")
    if op=="AND":return False if False in vals else None if None in vals else True
    if op=="OR":return True if True in vals else None if None in vals else False
    return None if None in vals else bool(sum(vals)%2)

POLICIES=("zone_baseline","ob","fvg","pd","ote","ema","macd","pd_and_ema","pd_or_ema","pd_xor_ema",
          "pd_and_not_ema","ote_and_macd","pd_or_ote","ema_and_macd","ema_or_macd")

def strategy_masks(*,ob,fvg,pd,ote,ema,macd):
    for v in (ob,fvg,pd,ote,ema,macd):_state(v)
    if ob is True and fvg is True:raise ValueError("one selected zone kind")
    if ote is True and pd is not True:raise ValueError("OTE depends on qualifying PD")
    return dict(zone_baseline=True,ob=ob,fvg=fvg,pd=pd,ote=ote,ema=ema,macd=macd,
        pd_and_ema=logic("AND",pd,ema),pd_or_ema=logic("OR",pd,ema),
        pd_xor_ema=logic("XOR",pd,ema),pd_and_not_ema=logic("AND",pd,logic("NOT",ema)),
        ote_and_macd=logic("AND",ote,macd),pd_or_ote=logic("OR",pd,ote),
        ema_and_macd=logic("AND",ema,macd),ema_or_macd=logic("OR",ema,macd))

def hard_gate_diagnostic(required):
    """Only explicit truth of EVERY required independent hard gate clears the
    diagnostic. Not used as the actual hard governor and cannot route orders."""
    if not required or any(not isinstance(k,str) or not k for k in required):raise ValueError("required named gates")
    missing=[k for k,v in required.items() if _state(v) is not True]
    return dict(all_explicit=not missing,blocked=sorted(missing),execution_authorized=False)

def overlap(rows,keys):
    tables={}
    for i,a in enumerate(keys):
        for b in keys[:i]:
            c={f"{x}|{y}":0 for x,y in product((True,False,None),repeat=2)}
            for r in rows:
                x,y=_state(r[a]),_state(r[b]);c[f"{x}|{y}"]+=1
            union=c["True|True"]+c["True|False"]+c["False|True"]
            tables[f"{a}|{b}"]=dict(counts=c,jaccard_known=c["True|True"]/union if union else None)
    return tables
