from datetime import datetime,timedelta,timezone
from dataclasses import replace
import pytest
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.tick_data import TickQuote
from ict_smc_quant.ema20_channel import ChannelTracker,plan_pending,trigger_pending,review_position,update_target

T=datetime(2024,1,2,10,tzinfo=timezone.utc)
STEP=timedelta(minutes=5)
def bar(i,o=100,h=101,l=99,c=100):
    t=T+i*STEP
    return MarketBar("EURUSD","SIM","5m",t,t+STEP,o,h,l,c,source_id="SIM")
def quote(t,bid,ask):
    return TickQuote("EURUSD","SIM",t,bid,ask,0,0,0,"a"*64)
def tracker(variant="base"):
    x=ChannelTracker("EURUSD","SIM","SIM",variant=variant)
    for i in range(100):assert x.push(bar(i)).direction is None
    return x
def long_signal(variant="base"):
    x=tracker(variant)
    x.push(bar(100,96,96.5,94,95))
    y=x.push(bar(101,95,96,94.5,95.5))
    assert y.direction==1
    return x,y
def short_signal():
    x=tracker()
    x.push(bar(100,104,106,103.5,105))
    y=x.push(bar(101,105,105.5,104,104.5))
    assert y.direction==-1
    return x,y

def test_strict_wick_patterns_and_color():
    _,y=long_signal()
    assert y.pattern=="inside" and y.center>96
    x=tracker();x.push(bar(100,96,96.5,94,95))
    assert x.push(bar(101,95,96.5,94.5,95.5)).direction is None
    x=tracker();x.push(bar(100,96,96.5,94,95))
    assert x.push(bar(101,95.5,96,94.5,95)).direction is None
    x=tracker("color_agnostic");x.push(bar(100,96,96.5,94,95))
    assert x.push(bar(101,95.5,96,94.5,95)).direction==1
    x=tracker();x.push(bar(100,96,96.5,94,95))
    assert x.push(bar(101,95,97,93,96)).pattern=="outside"
    short_signal()

def test_warmup_gap_and_scope_fail_closed():
    x=ChannelTracker("EURUSD","SIM","SIM")
    for i in range(30):x.push(bar(i))
    x.push(bar(30,96,96.5,94,95))
    assert x.push(bar(31,95,96,94.5,95.5)).direction is None
    x=tracker();x.push(bar(102,96,96.5,94,95))
    assert x.push(bar(103,95,96,94.5,95.5)).direction is None
    with pytest.raises(ValueError):x.push(replace(bar(104),instrument="OTHER"))
    with pytest.raises(ValueError):x.push(replace(bar(104),received_at=bar(104).timestamp))

def test_long_pending_timing_spread_gap_and_side():
    x,s=long_signal()
    q=quote(s.available_at-timedelta(seconds=1),95.5,95.6)
    pending=plan_pending(s,q,tick_size=.1)
    assert pending.trigger==pytest.approx(96.2) and pending.stop==pytest.approx(94.4)
    with pytest.raises(ValueError):trigger_pending(pending,quote(s.available_at-timedelta(milliseconds=1),96.2,96.3))
    state=trigger_pending(pending,quote(s.available_at,96.05,96.15))
    assert state.status=="waiting"
    state=trigger_pending(pending,quote(s.available_at+timedelta(seconds=1),96.2,96.3))
    assert state.status=="filled" and state.position.entry==pytest.approx(96.3)
    assert trigger_pending(pending,quote(s.available_at+STEP,96.2,96.3)).status=="expired"
    assert trigger_pending(pending,quote(s.available_at,96.05,97.0)).status=="rejected_spread"
    assert trigger_pending(pending,quote(s.available_at,100.,100.1)).status=="rejected_target"
    assert plan_pending(s,quote(s.available_at-timedelta(seconds=61),95.5,95.6),tick_size=.1) is None

def test_short_stop_and_target_use_ask_side():
    x,s=short_signal()
    p=plan_pending(s,quote(s.available_at-timedelta(seconds=1),104.5,104.6),tick_size=.1)
    assert p.trigger==pytest.approx(103.9) and p.stop==pytest.approx(105.7)
    op=trigger_pending(p,quote(s.available_at,103.8,103.9)).position
    assert op.entry==103.8
    assert review_position(op,quote(s.available_at+timedelta(seconds=1),105.5,105.6)).status=="open"
    z=review_position(op,quote(s.available_at+timedelta(seconds=2),105.5,106.2))
    assert z.status=="stop" and z.exit_price==106.2 and z.net_r_6bps < -1

def test_target_updates_only_after_new_closed_bar_and_stop_has_priority():
    x,s=long_signal()
    p=plan_pending(s,quote(s.available_at-timedelta(seconds=1),95.5,95.6),tick_size=.1)
    op=trigger_pending(p,quote(s.available_at,96.2,96.3)).position
    frame=x.push(bar(102,96,96.2,94,95))
    changed=update_target(op,frame)
    assert changed.stop==op.stop and changed.target==frame.center
    with pytest.raises(ValueError):review_position(changed,quote(frame.available_at-timedelta(seconds=1),99,99.1))
    # An updated target below the stop would satisfy both; stop takes precedence.
    both=replace(changed,target=changed.stop-.2)
    z=review_position(both,quote(frame.available_at,changed.stop-.1,changed.stop))
    assert z.status=="stop"
    assert review_position(op,quote(op.entry_at+timedelta(seconds=1),op.target-.1,op.target+.1)).status=="open"
    z=review_position(op,quote(op.entry_at+timedelta(seconds=2),op.target,op.target+.1))
    assert z.status=="target" and z.exit_price==op.target
    assert z.net_r_12bps < z.net_r_6bps < z.gross_r


def test_replay_stream_one_pending_fill_exit_and_gap_halt():
    from ict_smc_quant.ema20_channel import replay_channel_ticks
    # Dense fixture ticks reconstruct exactly the bar inputs, with a
    # 30-second maximum quote gap. First eligible tick is in next interval.
    stream=[]
    bars=[bar(i) for i in range(100)]+[bar(100,96,96.5,94,95),bar(101,95,96,94.5,95.5)]
    for b in bars:
        for j in range(10):
            bid=b.open if j==0 else b.high if j==1 else b.low if j==2 else b.close
            stream.append(quote(b.timestamp+timedelta(seconds=30*j),bid,bid+.1))
    trigger=bars[-1].timestamp+STEP
    stream.append(quote(trigger,96.2,96.3))
    # gap after opening: do not silently assume flat or count profit.
    stream.append(quote(trigger+timedelta(seconds=61),99.8,99.9))
    r=replay_channel_ticks(stream,instrument="EURUSD",venue="SIM",source_id="SIM",
                          start=T,end=trigger+STEP,tick_size=.1)
    assert r["event_counts"]["pending"]==1 and r["event_counts"]["filled"]==1
    assert r["event_counts"]["unresolved_quote_gap"]==1 and r["halted_after_unresolved"]
    assert r["closed_trades"]==0 and r["execution_authorized"] is False
    assert r["events"][0]["at"]==trigger.isoformat()
    # Replace gap with observed target crossing; target from the signal.
    stream[-1]=quote(trigger+timedelta(seconds=30),99.8,99.9)
    r=replay_channel_ticks(stream,instrument="EURUSD",venue="SIM",source_id="SIM",
                          start=T,end=trigger+STEP,tick_size=.1)
    assert r["event_counts"]["target"]==1 and r["closed_trades"]==1
    assert r["events"][-1]["net_r_12bps"]<r["events"][-1]["gross_r"]


def test_variant_minimum_rr_and_h1_unavailable():
    _,s=long_signal("minimum_rr")
    s=replace(s,center=96.25)
    assert plan_pending(s,quote(s.available_at-timedelta(seconds=1),95.5,95.6),tick_size=.1) is None
    x=tracker("h1_trend");x.push(bar(100,96,96.5,94,95))
    f=x.push(bar(101,95,96,94.5,95.5))
    assert f.h1_ema50 is None and f.direction is None


def test_signal_session_filter_and_spread_stress():
    _,s=long_signal("session")
    q=quote(s.available_at-timedelta(seconds=1),95.5,95.6)
    p=plan_pending(s,q,tick_size=.1,spread_multiplier=2)
    assert p is not None and p.trigger==pytest.approx(96.3)
    z=trigger_pending(p,quote(s.available_at,96.15,96.25))
    assert z.status=="filled" and z.position.entry==pytest.approx(96.35)
    with pytest.raises(ValueError):trigger_pending(p,quote(s.available_at,96.4,96.3))
