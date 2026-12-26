import pytest
from ict_smc_quant.secret_broker import CredentialRef, SecretBroker
from ict_smc_quant.vector_service_catalog import rank_services

def test_boundary(monkeypatch):
    monkeypatch.setenv("ICT_SECRET_TEST","synthetic-test-value")
    broker=SecretBroker([CredentialRef("test","ICT_SECRET_TEST",frozenset({"market_data"}))],{"adapter":{("test","market_data")}})
    assert broker.resolve(trusted_adapter="adapter",provider="test",scope="market_data")=="synthetic-test-value"
    assert "synthetic-test-value" not in repr(rank_services(broker,["market_data"]))
    assert "ICT_SECRET_TEST" not in repr(broker.metadata())
    for adapter,scope in [("ai","market_data"),("adapter","trade"),("adapter","withdraw")]:
        with pytest.raises(PermissionError):
            broker.resolve(trusted_adapter=adapter,provider="test",scope=scope)
    monkeypatch.delenv("ICT_SECRET_TEST")
    with pytest.raises(PermissionError):
        broker.resolve(trusted_adapter="adapter",provider="test",scope="market_data")
