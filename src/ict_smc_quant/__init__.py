"""Research-only ICT/SMC scanning, forecasting and read-only broker interfaces."""
from .broker_connection import (
    BrokerConnectionConfig, BrokerHandshakeService, ConnectionState,
    MetaTrader5ReadOnlyAdapter, MT4ReadOnlyBridgeAdapter, OSKeyringSecretProvider, TerminalKind, locate_broker,
)
from .contracts import ForecastRecord, MarketBar, SetupCandidate
from .dataset_catalog import DatasetCatalog, DatasetIdentity, IngestionReceipt, cross_validate_tick_quotes
from .dataset_adapters import m1_bid_to_market_bars, persist_m1_bid_dataset
from .broker_policy import (BrokerRule, BrokerTermsProfile, ComplianceDecision, Permission, TermsEvidence, arbitrage_gate, assess_activity)
from .risk_metrics import (ClosedTrade, PerformanceMetrics, TradePlan, build_trade_plan, performance_metrics, probability_of_ruin)
from .risk_advanced import (
    CoverageBacktest, KellySizing, RiskAdjustedMetrics, StressResult, TailRisk,
    fractional_kelly, historical_tail_risk, risk_adjusted_metrics,
    var_coverage_backtest, weighted_stress_scenario,
)
from .crt_orb import CRTConfig, ORBConfig, scan_crt, scan_orb
from .forecast import forecast_baselines
from .research_pipeline import (
    DataQualityIssue, DataQualityReport, ResearchCycle, ResearchEvent,
    run_research_cycle, validate_market_series,
)
from .scanner import ScannerConfig, scan_bars
from .storage import CanonicalStore, SCHEMA_VERSION
from .neural_ecosystem import (ARCHITECTURES, ARCHITECTURE_ALIASES, ArchitectureLink, ArchitectureSpec, ModelCard, ModelLink, ModelRole, ModelStage, NeuralModelRegistry, architecture_links, catalogue_digest, resolve_architecture_key)
from .market_theory import (
    ExecutionSchedule, LiquidityDiagnostics, OrderFlowDiagnostics, RetailDisposition,
    SquareRootImpact, almgren_chriss_schedule, liquidity_diagnostics,
    order_flow_diagnostics, retail_disposition, square_root_market_impact,
    theory_catalogue,
)

from .self_improvement import EvaluationEvidence, GateConfig, ImprovementStage, SelfReengineeringPipeline
from .telemetry import TelemetryStore, stable_account_id

__all__ = [
    "EvaluationEvidence", "GateConfig", "ImprovementStage", "SelfReengineeringPipeline", "TelemetryStore", "stable_account_id",
    "DatasetCatalog", "DatasetIdentity", "IngestionReceipt", "cross_validate_tick_quotes",
    "m1_bid_to_market_bars", "persist_m1_bid_dataset",
    "BrokerRule", "BrokerTermsProfile", "ComplianceDecision", "Permission", "TermsEvidence", "arbitrage_gate", "assess_activity",
    "ClosedTrade", "PerformanceMetrics", "TradePlan", "build_trade_plan", "performance_metrics", "probability_of_ruin",
    "CoverageBacktest", "KellySizing", "RiskAdjustedMetrics", "StressResult", "TailRisk",
    "fractional_kelly", "historical_tail_risk", "risk_adjusted_metrics", "var_coverage_backtest", "weighted_stress_scenario",
    "BrokerConnectionConfig", "BrokerHandshakeService", "ConnectionState",
    "MetaTrader5ReadOnlyAdapter", "MT4ReadOnlyBridgeAdapter", "OSKeyringSecretProvider", "TerminalKind",
    "locate_broker", "ForecastRecord", "MarketBar", "SetupCandidate",
    "CRTConfig", "ORBConfig", "scan_crt", "scan_orb", "forecast_baselines",
    "ScannerConfig", "scan_bars",
    "ExecutionSchedule", "LiquidityDiagnostics", "OrderFlowDiagnostics", "RetailDisposition",
    "SquareRootImpact", "almgren_chriss_schedule", "liquidity_diagnostics",
    "order_flow_diagnostics", "retail_disposition", "square_root_market_impact",
    "theory_catalogue",
    "ARCHITECTURES", "ARCHITECTURE_ALIASES", "ArchitectureLink", "ArchitectureSpec", "architecture_links", "resolve_architecture_key", "ModelCard", "ModelLink", "ModelRole", "ModelStage", "NeuralModelRegistry", "catalogue_digest",
    "DataQualityIssue", "DataQualityReport", "ResearchCycle", "ResearchEvent",
    "run_research_cycle", "validate_market_series", "CanonicalStore", "SCHEMA_VERSION",
]
