"""Research-only ICT/SMC scanning, forecasting and read-only broker interfaces."""
from .broker_connection import (
    BrokerConnectionConfig, BrokerHandshakeService, ConnectionState,
    MetaTrader5ReadOnlyAdapter, MT4ReadOnlyBridgeAdapter, OSKeyringSecretProvider, TerminalKind, locate_broker,
)
from .contracts import ForecastRecord, MarketBar, SetupCandidate
from .crt_orb import CRTConfig, ORBConfig, scan_crt, scan_orb
from .forecast import forecast_baselines
from .scanner import ScannerConfig, scan_bars

__all__ = [
    "BrokerConnectionConfig", "BrokerHandshakeService", "ConnectionState",
    "MetaTrader5ReadOnlyAdapter", "MT4ReadOnlyBridgeAdapter", "OSKeyringSecretProvider", "TerminalKind",
    "locate_broker", "ForecastRecord", "MarketBar", "SetupCandidate",
    "CRTConfig", "ORBConfig", "scan_crt", "scan_orb", "forecast_baselines",
    "ScannerConfig", "scan_bars",
]
