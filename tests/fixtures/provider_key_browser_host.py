"""Loopback fixture for UI only: no real keychain, broker, or external network."""
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from ict_smc_quant.broker_manager import BrokerManagerState, make_handler
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.secret_broker import provider_key_broker, FINANCIAL_DATASETS_ENV
from ict_smc_quant import mcp_gateway
import os


class FixtureVault:
    def __init__(self):
        self.values = {}
    def find_secret(self, ref):
        return self.values.get(ref)
    def store_secret(self, ref, value):
        self.values[ref] = value
    def delete_secret(self, ref):
        self.values.pop(ref, None)


async def mock_discovery(broker, *, approved=False):
    assert approved is True
    assert broker.resolve(trusted_adapter="financial-datasets-mcp",
                          provider="financial-datasets",
                          scope="market_data") == "fixture-browser-only"
    return {"tools": [{"name": "fixture-tool"}], "execution_authorized": False}


if __name__ == "__main__":
    os.environ.pop(FINANCIAL_DATASETS_ENV, None)
    mcp_gateway.discover_financial_datasets = mock_discovery
    with TemporaryDirectory() as tmp:
        state = BrokerManagerState(TelemetryStore(Path(tmp) / "telemetry.sqlite3"))
        state.provider_keys = provider_key_broker(FixtureVault())
        server = ThreadingHTTPServer(("127.0.0.1", 8765), make_handler(state))
        try:
            server.serve_forever()
        finally:
            server.server_close()
            state.tasks.close()
