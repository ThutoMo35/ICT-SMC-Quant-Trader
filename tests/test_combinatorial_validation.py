from dataclasses import replace
from datetime import datetime,timedelta,timezone
from itertools import combinations
import json
import pytest
from ict_smc_quant import combinatorial_validation as c
from ict_smc_quant.stacked_learning import Observation

T=datetime(2024,1,1,tzinfo=timezone.utc)
def at(i):return T+timedelta(hours=i)
def dataset():
    return [Observation(at(i),at(i)+timedelta(minutes=15),(float(i%2),float(i%3)),i%2) for i in range(240)]
def boundaries():return tuple(at(i) for i in range(0,241,40))
def run(rows,**kwargs):return c.validate_cpcv(rows,boundaries=boundaries(),lockbox_start=at(240),embargo=timedelta(hours=2),family="logistic_regression",**kwargs)


def test_purge_intersecting_labels_and_embargoed_future_training():
    rows=dataset()
    rows[39]=replace(rows[39],resolved_at=at(42))
    rows[79]=replace(rows[79],resolved_at=at(85))
    grouped,splits=c.split_plan(rows,boundaries(),lockbox_start=at(240),embargo=timedelta(hours=2))
    assert len(splits)==15 and [s["test_groups"] for s in splits]==list(combinations(range(6),2))
    split=next(s for s in splits if s["test_groups"]==(1,4))
    assert rows[39] not in split["train"]
    assert rows[80] not in split["train"] and rows[86] not in split["train"]
    assert rows[87] in split["train"]
    for s in splits:
        assert not set(s["train"]) & set(s["test"])
        assert all(all(r.resolved_at<a or r.issued_at>=b for a,b in s["excluded"]) for r in s["train"])


def test_actual_fixed_model_paths_cover_each_observation_once_per_path():
    pytest.importorskip("sklearn")
    result=run(dataset())
    assert result["split_count"]==15 and result["complete_paths"]==5
    for p in result["paths"]:
        assert p["scored_n"]==240 and p["complete"]
        assert len({r["sample_sha256"] for r in p["predictions"]})==240
        assert {r["group_id"] for r in p["predictions"]}==set(range(6))
        assert p["score"]["log_loss"]<p["prior_score"]["log_loss"]
    assert len({p["predictions_sha256"] for p in result["paths"]})==5
    assert result["path_score_distribution"]["log_loss"]["median_difference_from_matched_prior"]<0
    assert result["pbo"] is None and not result["forward_test"]
    assert not result["execution_authorized"] and not result["promotion_allowed"]
    assert any(s["future_training_relative_to_test"] for s in result["splits"])
    json.dumps(result,allow_nan=False)


def test_nonconverged_model_never_fabricates_path_scores(monkeypatch):
    monkeypatch.setattr(c,"_fit",lambda *_:(None,False))
    monkeypatch.setattr(c,"_weights",lambda *_:"0"*64)
    result=run(dataset())
    assert result["complete_paths"]==0 and result["path_score_distribution"] is None
    assert all(p["score"] is None and p["scored_n"]==0 for p in result["paths"])


def test_invalid_window_or_lockbox_observation_rejected_before_fitting(monkeypatch):
    monkeypatch.setattr(c,"_fit",lambda *_:pytest.fail("no fit before all splits validated"))
    rows=dataset()
    with pytest.raises(ValueError,match="lockbox"):
        run(rows+[Observation(at(240),at(241),(1.,2.),1)])
    with pytest.raises(ValueError,match="30 observations"):
        run(rows[:225][:40]+rows[65:])


def test_cli_frozen_plan_and_lockbox_validate_before_opening_archives(monkeypatch):
    from hashlib import sha256
    from pathlib import Path
    from scripts import combinatorial_model_validation as cli
    monkeypatch.setattr(cli,"load",lambda *_:pytest.fail("must not open archive"))
    raw=Path("docs/research/2026-12-30-cpcv-eth-plan.json").read_bytes()
    with pytest.raises(ValueError,match="checksum"):
        cli.run(None,raw,"0"*64)
    raw=raw.replace(b'"2023-01-01T00:00:00+00:00"',b'"2022-11-01T00:00:00+00:00"')
    with pytest.raises(ValueError,match="15%"):
        cli.run(None,raw,sha256(raw).hexdigest())
