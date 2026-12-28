from ict_smc_quant.strategy_registry import catalogue_summary,catalogue_lookup,catalogue_index,FAMILIES
from scripts.import_strategy_catalogue import import_records
import pytest

def test_complete_packaged_index_deduplicated_no_execution_authority():
    s=catalogue_summary();index=catalogue_index()
    assert (s["source_rows"],s["unique_concepts"],s["source_duplicates"])==(2505,1900,605)
    assert len({x["id"] for x in index})==1900
    assert sum(s["maturity"].values())==1900
    assert not s["execution_authorized"] and not s["promotion_allowed"]
    assert len(FAMILIES)==18 # source catalogue is not a second active registry
    fvg=catalogue_lookup("Fair Value Gap")[0]
    assert fvg["component"]=="entry_context.entry_context"
    assert not fvg["source_claims_verified"] and not fvg["execution_authorized"]
    fvg["name"]="tampered";assert catalogue_lookup("Fair Value Gap")[0]["name"]!="tampered"
    theorem=next(x for x in catalogue_lookup("Girsanov") if x["name"]=="Girsanov’s Theorem")
    assert theorem["role"]=="theorem_or_model" and len(theorem["source_refs"])==2
    assert all(x["maturity"]=="excluded_from_execution" for x in catalogue_lookup("sports betting"))

def test_import_merges_exact_duplicate_rejects_conflicting_definition():
    a=dict(source="a",group=3,item=1,name="A",description="example")
    b=dict(a,source="b")
    s=import_records([a,b])
    assert s["distinct_named_concepts"]==1 and len(s["entries"][0]["source_refs"])==2
    with pytest.raises(ValueError):import_records([a,dict(b,description="different")])

def test_architecture_duplicates_are_one_identity_with_definitions():
    p=catalogue_lookup("Probability of Backtest Overfitting")
    assert len(p)==1 and len(p[0]["source_refs"])==2
    assert p[0]["component"]=="validation.cscv_overfitting"
    assert p[0]["requires_definition_review"] and p[0]["definition_variants"]
    assert not p[0]["execution_authorized"]
    assert catalogue_summary()["definition_review"]==5

def test_duplicate_variant_across_two_copies_of_same_pillar():
    a=dict(source="a",group=3,item=1,name="A",description="first")
    b=dict(a,source="b",group=112,description="alternate")
    c=dict(b,source="c")
    e=import_records([a,b,c])["entries"][0]
    assert len(e["source_refs"])==3 and len(e["definition_variants"])==2
    with pytest.raises(ValueError):import_records([a,b,dict(c,description="wrong")])

def test_last_six_pillars_are_included_and_read_only():
    for name in ("Order Flow Imbalance (OFI", "Breeden-Litzenberger", "Mempool Pending Order-Flow"):
        rows=catalogue_lookup(name)
        assert rows and all(not x["execution_authorized"] for x in rows)
    for group in range(112,118):
        from ict_smc_quant.strategy_registry import _read_catalogue
        refs=[ref for e in _read_catalogue()["entries"] for ref in e["source_refs"] if ref["group"]==group]
        assert len(refs)==160 and len({x["item"] for x in refs})==80
