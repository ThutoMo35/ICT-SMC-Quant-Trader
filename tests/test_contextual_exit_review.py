from dataclasses import replace
from datetime import datetime, timezone, timedelta
import pytest
from ict_smc_quant.mirror_descent import (
    EXIT_ARMS, EXIT_CONTEXTS, ExitContextEvidence, ContextExitFill,
    ContextExitReward, ContextExitRound, context_exit_receipt_digest,
    contextual_exit_review, exit_context_label,
)

T=datetime(2026,12,28,tzinfo=timezone.utc)
SCOPE=dict(instrument="EURUSD",venue="fixture",timeframe="M15",model_version="v1")

def seal(row):
    return replace(row, receipt_digest=context_exit_receipt_digest(row))

def make(i, *, positive=True, vr=1.1, atr=.7, aligned=1):
    decision=T+timedelta(minutes=10*i)
    context=ExitContextEvidence(vr,aligned,atr,decision-timedelta(seconds=1),"a"*64,True)
    entry_id="entry-"+str(i)
    rewards=[]
    for arm in EXIT_ARMS[1:]:
        # All alternatives share the decision, entry, direction and stop.
        # These are synthetic counterfactual receipts, not real execution.
        price=102 if arm=="2R_be" and positive else 99
        rewards.append(ContextExitReward(arm,entry_id,
            (ContextExitFill(1.,price,decision+timedelta(minutes=2)),),
             .1,True,decision+timedelta(minutes=3),"b"*64,True,True))
    return seal(ContextExitRound(str(i),**SCOPE,decision_at=decision,context=context,
                entry_id=entry_id,entry_at=decision+timedelta(minutes=1),
                entry_price=100,initial_stop=99,direction=1,entry_evidence_digest="c"*64,
                rewards=tuple(rewards),receipt_digest=""))

def review(rows, **kw):
    return contextual_exit_review(rows,**SCOPE,as_of=T+timedelta(days=1),minimum=2,**kw)

def test_contexts_exact_attachment_thresholds():
    assert len(EXIT_CONTEXTS)==len(set(EXIT_CONTEXTS))==12
    assert exit_context_label(make(0,vr=1.05,atr=.6,aligned=0).context)==("neutral","against","lovol")
    assert exit_context_label(make(0,vr=.95,atr=.6001,aligned=1).context)==("neutral","with","hivol")
    assert exit_context_label(make(0,vr=.949,atr=.6,aligned=-1).context)==("range","against","lovol")

def test_past_only_deterministic_choice_and_skip():
    report=review([make(i) for i in range(4)])
    history=report["history"]
    assert [x["arm"] for x in history]==["skip","skip","2R_be","2R_be"]
    assert history[0]["net_r"]==0 and history[2]["net_r"]==pytest.approx(1.9)
    assert history[1]["weights_after"]==history[2]["weights_before"]
    assert report["selected_cumulative_net_r"]==pytest.approx(3.8)
    assert report["exploration"]==0 and not report["execution_authorized"]
    assert not report["actual_broker_fills"] and report["fill_availability_bias_not_resolved"]

def test_negative_or_other_context_stays_skip():
    report=review([make(0,positive=False),make(1,positive=False),make(2,positive=False)])
    assert report["skipped_rounds"]==3 and report["selected_cumulative_net_r"]==0
    report=review([make(0),make(1),make(2,vr=.9)])
    assert report["history"][2]["arm"]=="skip"

def test_missing_reward_or_cost_or_partial_position_fails_closed():
    row=make(0)
    with pytest.raises(ValueError,match="all counterfactual"):
        review([seal(replace(row,rewards=row.rewards[:-1]))])
    bad=replace(row.rewards[0],all_costs_complete=False)
    with pytest.raises(ValueError,match="missing cost evidence"):
        review([seal(replace(row,rewards=(bad,)+row.rewards[1:]))])
    bad=replace(row.rewards[0],fills=(replace(row.rewards[0].fills[0],fraction=.5),))
    with pytest.raises(ValueError,match="invalid exits"):
        review([seal(replace(row,rewards=(bad,)+row.rewards[1:]))])

def test_same_entry_and_receipt_tamper_fail_closed():
    row=make(0)
    bad=replace(row.rewards[0],entry_id="another")
    with pytest.raises(ValueError,match="incomplete counterfactual"):
        review([seal(replace(row,rewards=(bad,)+row.rewards[1:]))])
    with pytest.raises(ValueError,match="digest mismatch"):
        review([replace(row,entry_price=101)])

def test_context_and_known_time_and_overlap_fail_closed():
    row=make(0)
    with pytest.raises(ValueError,match="context was not known"):
        review([seal(replace(row,context=replace(row.context,available_at=T+timedelta(seconds=1))))])
    with pytest.raises(ValueError,match="explicit validated"):
        review([seal(replace(row,context=replace(row.context,validated=False)))])
    bad=replace(row.rewards[0],known_at=T+timedelta(days=2))
    with pytest.raises(ValueError,match="incomplete counterfactual"):
        review([seal(replace(row,rewards=(bad,)+row.rewards[1:]))])
    next_row=make(1)
    # Prior reward known exactly at subsequent decision: strict chronology refuses.
    bad=replace(row.rewards[0],known_at=next_row.decision_at)
    with pytest.raises(ValueError,match="overlapping"):
        review([seal(replace(row,rewards=(bad,)+row.rewards[1:])),next_row])

def test_duplicate_round_and_reversed_order_rejected():
    row=make(0)
    nxt=seal(replace(make(1),round_id=row.round_id))
    with pytest.raises(ValueError,match="duplicate"):
        review([row,nxt])
    with pytest.raises(ValueError,match="overlapping"):
        review([make(1),row])

def test_no_history_no_eligible_evidence():
    report=review([])
    assert report["selected_cumulative_net_r"]==0
    assert report["rounds"]==0 and not report["promotion_allowed"]
