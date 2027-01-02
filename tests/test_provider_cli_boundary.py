"""Provider discovery CLI must not expose arbitrary local/remote failures."""
import json
import sys
import warnings
from getpass import GetPassWarning
from unittest.mock import Mock

import pytest

from ict_smc_quant import broker_cli, mcp_gateway, secret_broker

PROVIDER=secret_broker.FINANCIAL_DATASETS_PROVIDER
PRIVATE="private-fixture-key-or-path"


def row(state="stored",**kw):
    result={"provider":PROVIDER,"scopes":["market_data"],"state":state,
            "storage":state,"authentication_verified":False,"execution_authorized":False}
    result.update(kw)
    return result


def setup(monkeypatch,state="stored",tty=True,reply="y"):
    b=Mock()
    b.key_status.return_value=[row(state)]
    b.save_key.side_effect=lambda provider,value:setattr(b.key_status,"return_value",[row()])
    factory=Mock(return_value=b)
    monkeypatch.setattr(secret_broker,"provider_key_broker",factory)
    monkeypatch.setattr(sys.stdin,"isatty",lambda:tty)
    hidden=Mock(return_value=PRIVATE)
    monkeypatch.setattr(broker_cli,"getpass",hidden)
    approval=Mock(return_value=reply)
    monkeypatch.setattr("builtins.input",approval)
    network=Mock(side_effect=AssertionError("unexpected provider call"))
    monkeypatch.setattr(mcp_gateway,"discover_financial_datasets",network)
    return b,factory,hidden,approval,network


def cli(monkeypatch,capsys):
    monkeypatch.setattr(sys,"argv",["ict-smc-broker","provider-key-discover"])
    try:
        with pytest.raises(SystemExit) as exc:
            broker_cli.main()
    except KeyboardInterrupt:
        pytest.fail("uncaught CLI interruption")
    captured=capsys.readouterr()
    assert PRIVATE not in captured.out+captured.err
    return exc.value.code,captured.out


@pytest.mark.parametrize("where",["factory","key_status","isatty"])
@pytest.mark.parametrize("exc",[OSError(PRIVATE),TypeError(PRIVATE),KeyboardInterrupt()])
def test_early_discovery_failure_is_sanitized(monkeypatch,capsys,where,exc):
    b,factory,hidden,approval,network=setup(monkeypatch)
    if where=="factory":factory.side_effect=exc
    elif where=="key_status":b.key_status.side_effect=exc
    else:monkeypatch.setattr(sys.stdin,"isatty",Mock(side_effect=exc))
    code,out=cli(monkeypatch,capsys)
    assert code==4 and "discovery" in out.lower()
    hidden.assert_not_called();approval.assert_not_called();network.assert_not_called()
    b.save_key.assert_not_called()


@pytest.mark.parametrize("rows",[
    [],None,{},[None],[{"provider":"wrong"}],
    [row(),row()],[row(execution_authorized=True)],
    [row(execution_authorized=0)],[row(authentication_verified=True)],
    [row(scopes=["trade"])],[row(state=None)],[row(state="something")],
])
def test_invalid_provider_state_blocks_prompt_and_network(monkeypatch,capsys,rows):
    b,_,hidden,approval,network=setup(monkeypatch)
    b.key_status.return_value=rows
    code,_=cli(monkeypatch,capsys)
    assert code==4
    hidden.assert_not_called();approval.assert_not_called();network.assert_not_called()
    b.save_key.assert_not_called()


@pytest.mark.parametrize("state",["missing","stored","environment","invalid","unavailable"])
def test_noninteractive_never_prompts_or_connects(monkeypatch,capsys,state):
    b,_,hidden,approval,network=setup(monkeypatch,state=state,tty=False)
    assert cli(monkeypatch,capsys)[0]==4
    hidden.assert_not_called();approval.assert_not_called();network.assert_not_called();b.save_key.assert_not_called()


@pytest.mark.parametrize("exc",[OSError(PRIVATE),TypeError(PRIVATE),KeyboardInterrupt(),
                                EOFError(PRIVATE),GetPassWarning(PRIVATE)])
def test_hidden_input_failure_stops_before_save(monkeypatch,capsys,exc):
    b,_,hidden,approval,network=setup(monkeypatch,state="missing")
    hidden.side_effect=exc
    assert cli(monkeypatch,capsys)[0]==4
    b.save_key.assert_not_called();approval.assert_not_called();network.assert_not_called()


def test_hidden_input_warning_never_falls_back(monkeypatch,capsys):
    b,_,hidden,approval,network=setup(monkeypatch,state="missing")
    def warn(_):
        warnings.warn(PRIVATE,GetPassWarning)
        return PRIVATE
    hidden.side_effect=warn
    assert cli(monkeypatch,capsys)[0]==4
    b.save_key.assert_not_called();approval.assert_not_called();network.assert_not_called()


@pytest.mark.parametrize("exc",[OSError(PRIVATE),TypeError(PRIVATE),KeyboardInterrupt()])
def test_save_error_does_not_connect_or_claim_success(monkeypatch,capsys,exc):
    b,_,hidden,approval,network=setup(monkeypatch,state="missing")
    b.save_key.side_effect=exc
    code,out=cli(monkeypatch,capsys)
    assert code==4 and "discovery" in out.lower()
    approval.assert_not_called();network.assert_not_called()


@pytest.mark.parametrize("state",["missing","environment","invalid","unavailable"])
def test_keychain_postsave_state_must_be_stored(monkeypatch,capsys,state):
    b,_,hidden,approval,network=setup(monkeypatch,state="missing")
    b.save_key.side_effect=lambda *a:setattr(b.key_status,"return_value",[row(state)])
    assert cli(monkeypatch,capsys)[0]==4
    approval.assert_not_called();network.assert_not_called()


@pytest.mark.parametrize("state",["missing","stored","environment"])
def test_declined_approval_never_connects(monkeypatch,capsys,state):
    b,_,hidden,approval,network=setup(monkeypatch,state=state,reply="n")
    assert cli(monkeypatch,capsys)[0]==0
    network.assert_not_called()
    if state=="missing":b.save_key.assert_called_once_with(PROVIDER,PRIVATE)
    else:b.save_key.assert_not_called();hidden.assert_not_called()


def test_state_change_during_approval_refused(monkeypatch,capsys):
    b,_,hidden,approval,network=setup(monkeypatch,state="stored")
    def approve(_):
        b.key_status.return_value=[row("environment")]
        return "y"
    approval.side_effect=approve
    assert cli(monkeypatch,capsys)[0]==4
    network.assert_not_called()


@pytest.mark.parametrize("result",[
    None,{},{"server":PROVIDER,"tools":[],"execution_authorized":True},
    {"server":PROVIDER,"tools":[],"execution_authorized":0},
    {"server":"another","tools":[],"execution_authorized":False},
    {"server":PROVIDER,"tools":"secret","execution_authorized":False},
    {"server":PROVIDER,"tools":[None],"execution_authorized":False},
    {"server":PROVIDER,"tools":[{"name":"","input_schema":{}}],"execution_authorized":False},
    {"server":PROVIDER,"tools":[{"name":"x","input_schema":None}],"execution_authorized":False},
    {"server":PROVIDER,"tools":[{"name":"x","input_schema":{}},{"name":"x","input_schema":{}}],"execution_authorized":False},
])
def test_discovery_result_never_falsely_reports_ready(monkeypatch,capsys,result):
    b,_,hidden,approval,_=setup(monkeypatch)
    async def fake(broker,*,approved):
        assert broker is b and approved is True
        return result
    monkeypatch.setattr(mcp_gateway,"discover_financial_datasets",fake)
    code,out=cli(monkeypatch,capsys)
    assert code==4 and "discovery_ready" not in out


@pytest.mark.parametrize("state",["missing","stored","environment"])
def test_explicit_approval_only_reports_bounded_summary(monkeypatch,capsys,state):
    b,_,hidden,approval,_=setup(monkeypatch,state=state)
    calls=[]
    async def fake(broker,*,approved):
        calls.append((broker,approved));return {"server":PROVIDER,"tools":[{"name":PRIVATE,"input_schema":{"description":PRIVATE}}],"execution_authorized":False}
    monkeypatch.setattr(mcp_gateway,"discover_financial_datasets",fake)
    code,out=cli(monkeypatch,capsys)
    assert code==0 and json.loads(out)=={"status":"discovery_ready","tools_advertised":1,"execution_authorized":False}
    assert calls==[(b,True)]
