from ict_smc_quant.strategy_registry import catalogue_summary,catalogue_lookup,catalogue_index,FAMILIES
from scripts.import_strategy_catalogue import import_records
import pytest

def test_complete_packaged_index_deduplicated_no_execution_authority():
    s=catalogue_summary();index=catalogue_index()
    assert (s["source_rows"],s["unique_concepts"],s["source_duplicates"])==(620,500,120)
    assert len({x["id"] for x in index})==500
    assert sum(s["maturity"].values())==500
    assert not s["execution_authorized"] and not s["promotion_allowed"]
    assert len(FAMILIES)==18 # source catalogue is not a second active registry
    fvg=catalogue_lookup("Fair Value Gap")[0]
    assert fvg["component"]=="entry_context.entry_context"
    assert not fvg["source_claims_verified"] and not fvg["execution_authorized"]
    fvg["name"]="tampered";assert catalogue_lookup("Fair Value Gap")[0]["name"]!="tampered"
    theorem=catalogue_lookup("Girsanov")[0]
    assert theorem["role"]=="theorem_or_model" and len(theorem["source_refs"])==2
    assert all(x["maturity"]=="excluded_from_execution" for x in catalogue_lookup("sports betting"))

def test_import_merges_exact_duplicate_rejects_conflicting_definition():
    a=dict(source="a",group=3,item=1,name="A",description="example")
    b=dict(a,source="b")
    s=import_records([a,b])
    assert s["distinct_named_concepts"]==1 and len(s["entries"][0]["source_refs"])==2
    with pytest.raises(ValueError):import_records([a,dict(b,description="different")])
