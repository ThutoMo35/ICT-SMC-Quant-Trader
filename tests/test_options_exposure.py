from dataclasses import replace
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
import pytest
from ict_smc_quant.options_exposure import OptionContract, OptionSnapshot, exposure_context

T=datetime(2026,12,31,tzinfo=timezone.utc)
def fixture():
    c=OptionContract("C",D("100"),T+timedelta(days=7),"call",D("100"),D(".5"),D(".02"),10)
    p=OptionContract("P",D("100"),T+timedelta(days=7),"put",D("100"),D("-.4"),D(".03"),20)
    return OptionSnapshot("XYZ","X","USD","source",T-timedelta(seconds=30),T-timedelta(seconds=20),
                          T-timedelta(days=1),T-timedelta(hours=1),D("100"),(c,p),True,"linear_quote_currency")
def context(s,**kw):
    return exposure_context(s,as_of=T,instrument="XYZ",venue="X",**kw)
def test_unsigned_oi_does_not_invent_dealer_position():
    r=context(fixture())
    assert r["status"]=="observed_chain"
    assert D(r["gross_oi_delta_notional"])==130000
    assert D(r["gross_oi_gamma_notional_per_1pct"])==8000
    assert r["signed_inventory_delta_notional"] is None and r["dealer_net_gamma"] is None
    assert not r["execution_authorized"] and len(r["by_strike_expiry"])==1
def test_signed_inventory_separate_from_open_interest():
    s=fixture()
    c,p=s.contracts
    s=replace(s,contracts=(replace(c,signed_inventory=2),replace(p,signed_inventory=-3)))
    r=context(s)
    assert D(r["signed_inventory_delta_notional"])==22000
    assert D(r["signed_inventory_gamma_notional_per_1pct"])==-500
    assert r["dealer_net_gamma"] is None
def test_partial_inventory_never_reports_net():
    s=fixture();c,p=s.contracts
    assert context(replace(s,contracts=(replace(c,signed_inventory=2),p)))["signed_inventory_delta_notional"] is None
@pytest.mark.parametrize("change",[
    {"contract_model":"inverse"},{"venue":"other"},{"instrument":"other"},{"complete":False},{"received_at":T+timedelta(seconds=1)},
    {"greeks_as_of":T-timedelta(hours=1)},{"oi_received_at":T+timedelta(seconds=1)},
    {"oi_as_of":T-timedelta(days=5)},{"underlying_price":D("NaN")},{"contracts":()},
])
def test_invalid_incomplete_stale_or_wrong_scope(change):
    r=context(replace(fixture(),**change))
    assert r["status"]=="unavailable" and r["gross_oi_gamma_notional_per_1pct"] is None
@pytest.mark.parametrize("change",[
    {"delta":D("-.1")},{"gamma":D("-1")},{"open_interest":True},{"multiplier":D("0")},
    {"expiry":T},{"signed_inventory":11},{"strike":D("Infinity")},
])
def test_invalid_contract(change):
    s=fixture();c,p=s.contracts
    assert context(replace(s,contracts=(replace(c,**change),p)))["status"]=="unavailable"
def test_duplicate_contract_or_economic_identity_rejected():
    s=fixture();c,p=s.contracts
    for q in (c,replace(c,contract_id="C2")):
        assert context(replace(s,contracts=(c,q)))["status"]=="unavailable"
