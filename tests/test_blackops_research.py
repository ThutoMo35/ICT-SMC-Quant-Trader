import pytest
from ict_smc_quant.blackops_research import (
    orbital_proximity, shadow_expectancy, research_reward,
    differential_sharpe, path_efficiency,
)

def test_proximity():
    assert orbital_proximity(100,100,2)==1
    assert orbital_proximity(102,100,2)==pytest.approx(0.60653066)
    assert orbital_proximity(98,100,2)==orbital_proximity(102,100,2)
    with pytest.raises(ValueError):
        orbital_proximity(100,100,0)

def test_expectancy():
    assert shadow_expectancy(.6,2,1,.1,.1)["status"]=="shadow_review"
    assert shadow_expectancy(.4,1,1,.1,.1)["status"]=="abstain"
    assert not shadow_expectancy(.99,2,1,0,0)["execution_authorized"]
    with pytest.raises(ValueError):
        shadow_expectancy(float("nan"),2,1,0,0)

def test_reward():
    assert research_reward(.1,.02,1)>research_reward(.1,.04,1)
    assert research_reward(.1,.02,1)>research_reward(.1,.02,2)

def test_sharpe():
    assert differential_sharpe([.01,.02],[0,0])==pytest.approx(2.12132034)
    assert differential_sharpe([.01,.01],[0,0]) is None

def test_efficiency():
    assert path_efficiency([1,2,3])==1
    assert path_efficiency([1,2,1])==0
    assert path_efficiency([1,1])==0
