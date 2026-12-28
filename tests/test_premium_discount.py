from ict_smc_quant.entry_context import premium_discount_context,validate_pd_entry
from ict_smc_quant.structure_context import structure
from ict_smc_quant.contracts import MarketBar
from datetime import datetime,timedelta,timezone
from dataclasses import replace

def zone(source,lo,hi,direction="bullish",status="fresh"):
    return dict(source=source,kind="fvg",low=lo,high=hi,remaining_low=lo,remaining_high=hi,direction=direction,status=status)

def test_confirmed_bullish_discount_and_array_match_with_ote():
    z=[zone("good",102,104),zone("cross",104,106),zone("premium",106,108),
       zone("dead",102,104,status="mitigated")]
    p=premium_discount_context([(2,110)],[(0,100),(3,103)],z,trend=1,close=104)
    assert p["status"]=="mapped" and p["equilibrium"]==105
    assert {a["source"]:a["location"] for a in p["arrays"]}=={"good":"discount","cross":"cross_equilibrium","premium":"premium"}
    assert validate_pd_entry(p,z,side="buy",entry=103,stop=101,require_ote=True)["status"]=="qualified"
    assert validate_pd_entry(p,z,side="buy",entry=104.5,stop=102)["status"]=="abstain"
    assert validate_pd_entry(p,z,side="buy",entry=107,stop=105)["reason"]=="wrong_dealing_range_half"
    assert validate_pd_entry(p,z,side="buy",entry=103,stop=102)["status"]=="abstain"

def test_bearish_premium_and_broken_or_neutral_ranges_abstain():
    z=[zone("p",106,108,"bearish")]
    p=premium_discount_context([(0,110),(3,108)],[(2,100)],z,trend=-1,close=107)
    assert p["premium"]==[105,110]
    assert validate_pd_entry(p,z,side="sell",entry=107,stop=109,require_ote=True)["status"]=="qualified"
    q=premium_discount_context([(0,110),(3,112)],[(2,100)],z,trend=-1,close=107)
    assert q["status"]=="range_broken"
    assert validate_pd_entry(q,z,side="sell",entry=107,stop=109)["status"]=="abstain"
    n=premium_discount_context([(0,110)],[(2,100)],z,trend=0,close=107)
    assert validate_pd_entry(n,z,side="sell",entry=107,stop=109)["reason"]=="pd_bias_unqualified"

def test_flat_series_has_no_manufactured_confirmed_range():
    t=datetime(2026,1,1,tzinfo=timezone.utc);step=timedelta(minutes=15)
    b=[MarketBar("X","SIM","M15",t+i*step,t+(i+1)*step,100,101,99,100) for i in range(45)]
    r=structure(b,as_of=b[-1].received_at)
    assert r["premium_discount"]["status"]=="unavailable"
    assert len([x for x in r["market_structure_labels"] if x["code"]=="EQ"])==1
