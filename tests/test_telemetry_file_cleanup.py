from ict_smc_quant.telemetry import TelemetryStore


def test_telemetry_releases_database(tmp_path):
    path = tmp_path / "telemetry.sqlite3"
    store = TelemetryStore(path)
    store.summary()
    path.unlink()
    assert not path.exists()
