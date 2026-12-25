"""Research-only ICT/SMC scanning, forecasting and read-only broker interfaces."""
from .broker_connection import (
    BrokerConnectionConfig, BrokerHandshakeService, ConnectionState,
    MetaTrader5ReadOnlyAdapter, MT4ReadOnlyBridgeAdapter, OSKeyringSecretProvider, TerminalKind, locate_broker,
)
from .contracts import ForecastRecord, MarketBar, SetupCandidate
from .broker_policy import (BrokerRule, BrokerTermsProfile, ComplianceDecision, Permission, TermsEvidence, arbitrage_gate, assess_activity)
from .risk_metrics import (ClosedTrade, PerformanceMetrics, TradePlan, build_trade_plan, performance_metrics, probability_of_ruin)
from .crt_orb import CRTConfig, ORBConfig, scan_crt, scan_orb
from .forecast import forecast_baselines
from .scanner import ScannerConfig, scan_bars
from .self_improvement import (EvaluationEvidence, GateConfig, ImprovementStage, SelfReengineeringPipeline)
from .telemetry import TelemetryStore, stable_account_id

__all__ = [
    "BrokerRule", "BrokerTermsProfile", "ComplianceDecision", "Permission", "TermsEvidence", "arbitrage_gate", "assess_activity",
    "ClosedTrade", "PerformanceMetrics", "TradePlan", "build_trade_plan", "performance_metrics", "probability_of_ruin",
    "BrokerConnectionConfig", "BrokerHandshakeService", "ConnectionState",
    "MetaTrader5ReadOnlyAdapter", "MT4ReadOnlyBridgeAdapter", "OSKeyringSecretProvider", "TerminalKind",
    "locate_broker", "ForecastRecord", "MarketBar", "SetupCandidate",
    "CRTConfig", "ORBConfig", "scan_crt", "scan_orb", "forecast_baselines",
    "ScannerConfig", "scan_bars", "EvaluationEvidence", "GateConfig",
    "ImprovementStage", "SelfReengineeringPipeline", "TelemetryStore", "stable_account_id",
]
