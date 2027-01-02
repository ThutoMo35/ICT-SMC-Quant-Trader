"""Loopback fixture for UI only: no real keychain, broker, or external network."""
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from ict_smc_quant.broker_manager import BrokerManagerState, make_handler
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant.secret_broker import provider_key_broker, FINANCIAL_DATASETS_ENV, APIFY_ENV
from ict_smc_quant import mcp_gateway, apify_calendar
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


def mock_calendar_import(broker, run_id, *, approved=False):
    from datetime import datetime, timezone, timedelta
    assert approved is True and run_id == "fixtureRun123"
    assert broker.resolve(trusted_adapter="apify-calendar-import", provider="apify",
                          scope="market_data") == "fixture-calendar-only"
    now = datetime.now(timezone.utc)
    finished = now - timedelta(seconds=1)
    def fetch(path, token):
        assert token == "fixture-calendar-only"
        if path == apify_calendar.ACTOR_PATH:
            return {"data":{"id":"fixtureActor","username":"amdcode","name":"economic-calendar-aggregator"}}, {}
        if path == "/v2/actor-runs/fixtureRun123":
            return {"data":{"id":"fixtureRun123","actId":"fixtureActor","status":"SUCCEEDED",
                            "defaultDatasetId":"fixtureDataset","finishedAt":finished.isoformat()}}, {}
        assert path.startswith("/v2/datasets/fixtureDataset/items?")
        return [{"country":"US","category":"CPI","releaseDateTime":now.isoformat(),
                 "impactStars":3,"unit":"Index","sourceUrl":"https://fred.stlouisfed.org/release/50",
                 "actualValue":None,"firstPrintValue":None,"previousValue":None,"forecastValue":None}], {
                 "x-apify-pagination-offset":"0","x-apify-pagination-count":"1","x-apify-pagination-total":"1"}
    return original_calendar_read(broker, run_id, approved=True, get_json=fetch)


original_calendar_read = apify_calendar.read_completed_run


if __name__ == "__main__":
    os.environ.pop(FINANCIAL_DATASETS_ENV, None)
    os.environ.pop(APIFY_ENV, None)
    mcp_gateway.discover_financial_datasets = mock_discovery
    apify_calendar.read_completed_run = mock_calendar_import
    with TemporaryDirectory() as tmp:
        os.environ["ICT_SMC_DATA_DIR"] = tmp
        state = BrokerManagerState(TelemetryStore(Path(tmp) / "telemetry.sqlite3"))
        state.provider_keys = provider_key_broker(FixtureVault())
        server = ThreadingHTTPServer(("127.0.0.1", 8765), make_handler(state))
        try:
            server.serve_forever()
        finally:
            server.server_close()
            state.tasks.close()
