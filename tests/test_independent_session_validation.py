from scripts.independent_session_validation import qualifies, select_training_cell
from copy import deepcopy


def metric(**overrides):
    return dict(n=100, days=30, mean_bps=2, profit_factor=1.2, daily_positive=.6,
                sharpe_ratio=1, drawdown=.2, **{}) | overrides


def cell(name, train, test):
    return dict(strategy=name, bucket="ALL", train={"12": train}, test={"12": test})


def test_frozen_selection_cannot_switch_to_better_holdout():
    cells = [cell("a", metric(mean_bps=3), metric(mean_bps=-2)),
             cell("b", metric(), metric(mean_bps=100))]
    assert select_training_cell(cells)["strategy"] == "a"
    modified = deepcopy(cells)
    modified[0]["test"] = None
    assert select_training_cell(modified)["strategy"] == "a"
    assert not qualifies(cells[0]["test"]["12"])


def test_thresholds_and_abstention():
    for changes in (dict(n=99), dict(days=29), dict(mean_bps=0), dict(profit_factor=None),
                    dict(daily_positive=.59), dict(sharpe_ratio=None), dict(drawdown=.201)):
        bad = metric(**changes)
        assert not qualifies(bad)
        assert select_training_cell([cell("x", bad, metric())]) is None
    assert qualifies(metric())
