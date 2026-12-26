"""Versioned neural architecture ecosystem contracts.

This module catalogs architecture families and provides a dependency-free registry
and typed links. It does not claim that catalogued architectures are trained or
implemented as numerical networks. Training backends are separate plugins.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping


class ModelStage(str, Enum):
    CATALOGUED = "catalogued"
    CONTRACTED = "contracted"
    IMPLEMENTED = "implemented"
    TRAINED = "trained"
    VALIDATED = "validated"
    APPROVED = "approved"
    RETIRED = "retired"


class ModelRole(str, Enum):
    FORECAST = "forecast"
    CLASSIFICATION = "classification"
    ANOMALY = "anomaly"
    REPRESENTATION = "representation"
    GRAPH_REASONING = "graph_reasoning"
    TEXT_INTELLIGENCE = "text_intelligence"
    EXECUTION_RESEARCH = "execution_research"
    ENSEMBLE = "ensemble"


@dataclass(frozen=True, slots=True)
class ArchitectureSpec:
    key: str
    name: str
    family: str
    role: ModelRole
    input_modalities: tuple[str, ...]
    suitable_tasks: tuple[str, ...]
    prerequisites: tuple[str, ...] = ()
    risk_notes: tuple[str, ...] = ()
    recommended_phase: int = 1


_ARCHITECTURES = (
    ArchitectureSpec("mlp", "Multilayer Perceptron", "feedforward", ModelRole.FORECAST, ("tabular_features",), ("nonlinear_return_forecast", "direction_classification")),
    ArchitectureSpec("wide_deep", "Wide & Deep Network", "feedforward", ModelRole.FORECAST, ("tabular_features",), ("memorization_plus_generalization",)),
    ArchitectureSpec("resnet_mlp", "Residual MLP", "feedforward", ModelRole.FORECAST, ("tabular_features",), ("deep_tabular_features",)),
    ArchitectureSpec("lstm", "Long Short-Term Memory", "recurrent", ModelRole.FORECAST, ("time_series",), ("sequence_forecasting", "regime_context")),
    ArchitectureSpec("gru", "Gated Recurrent Unit", "recurrent", ModelRole.FORECAST, ("time_series",), ("sequence_forecasting",)),
    ArchitectureSpec("bidirectional_gru", "Bidirectional GRU", "recurrent", ModelRole.REPRESENTATION, ("historical_sequence",), ("offline_sequence_encoding",), ("strictly past-only inference boundary",), recommended_phase=2),
    ArchitectureSpec("seq2seq", "Sequence-to-Sequence", "encoder_decoder", ModelRole.FORECAST, ("time_series",), ("multi_horizon_forecasting",)),
    ArchitectureSpec("tcn", "Temporal Convolutional Network", "convolutional", ModelRole.FORECAST, ("time_series",), ("causal_sequence_forecasting",)),
    ArchitectureSpec("wavenet", "WaveNet-style Dilated Causal CNN", "convolutional", ModelRole.FORECAST, ("time_series",), ("multi_scale_temporal_patterns",)),
    ArchitectureSpec("inception_time", "InceptionTime", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("time_series_classification",)),
    ArchitectureSpec("resnet_1d", "1D Residual CNN", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("local_pattern_classification",)),
    ArchitectureSpec("transformer_encoder", "Transformer Encoder", "attention", ModelRole.FORECAST, ("time_series",), ("long_context_forecasting",)),
    ArchitectureSpec("temporal_fusion_transformer", "Temporal Fusion Transformer", "attention", ModelRole.FORECAST, ("multi_horizon_features",), ("multi_horizon_forecasting", "feature_interpretability")),
    ArchitectureSpec("patchtst", "PatchTST", "attention", ModelRole.FORECAST, ("time_series",), ("patch_based_forecasting",)),
    ArchitectureSpec("itransformer", "iTransformer", "attention", ModelRole.FORECAST, ("multivariate_time_series",), ("cross_variate_forecasting",)),
    ArchitectureSpec("informer", "Informer", "attention", ModelRole.FORECAST, ("long_time_series",), ("efficient_long_sequence_forecasting",)),
    ArchitectureSpec("autoformer", "Autoformer", "attention", ModelRole.FORECAST, ("long_time_series",), ("trend_seasonality_forecasting",)),
    ArchitectureSpec("timesnet", "TimesNet", "attention", ModelRole.FORECAST, ("time_series",), ("multi_period_temporal_patterns",)),
    ArchitectureSpec("cnn_lstm", "CNN-LSTM Hybrid", "hybrid", ModelRole.FORECAST, ("time_series", "depth_tensor"), ("local_plus_sequential_patterns",)),
    ArchitectureSpec("conv_transformer", "Convolution-Transformer Hybrid", "hybrid", ModelRole.FORECAST, ("time_series",), ("local_and_long_context",)),
    ArchitectureSpec("tcn_gru", "TCN-GRU Hybrid", "hybrid", ModelRole.FORECAST, ("time_series",), ("causal_multiscale_forecasting",)),
    ArchitectureSpec("autoencoder", "Autoencoder", "generative", ModelRole.ANOMALY, ("tabular_features", "time_series"), ("reconstruction_anomaly_detection",)),
    ArchitectureSpec("vae", "Variational Autoencoder", "generative", ModelRole.REPRESENTATION, ("tabular_features", "time_series"), ("latent_state_modelling",)),
    ArchitectureSpec("denoising_autoencoder", "Denoising Autoencoder", "generative", ModelRole.ANOMALY, ("tabular_features",), ("robust_representation",)),
    ArchitectureSpec("gan", "Generative Adversarial Network", "generative", ModelRole.REPRESENTATION, ("time_series",), ("synthetic_scenario_research",), ("synthetic data must never be treated as observed market evidence",), 3),
    ArchitectureSpec("diffusion_ts", "Time-Series Diffusion Model", "generative", ModelRole.REPRESENTATION, ("time_series",), ("probabilistic_scenario_generation",), ("synthetic data only; no direct trading authority",), 3),
    ArchitectureSpec("stgnn", "Spatio-Temporal Graph Neural Network", "graph", ModelRole.GRAPH_REASONING, ("temporal_event_graph",), ("cross_instrument_event_propagation",), ("requires point-in-time graph snapshots and leakage-safe edges",), 2),
    ArchitectureSpec("gat", "Graph Attention Network", "graph", ModelRole.GRAPH_REASONING, ("event_graph",), ("event_relationship_attention",), ("requires validated graph ontology and temporal cutoffs",), 2),
    ArchitectureSpec("graphsage", "GraphSAGE", "graph", ModelRole.GRAPH_REASONING, ("event_graph",), ("inductive_node_embeddings",), ("requires labelled, provenance-rich graph snapshots",), 2),
    ArchitectureSpec("hetero_gnn", "Heterogeneous Graph Neural Network", "graph", ModelRole.GRAPH_REASONING, ("typed_event_graph",), ("typed_market_entity_reasoning",), ("requires stable node and edge type contracts",), 2),
    ArchitectureSpec("bert", "BERT-family Encoder", "language", ModelRole.TEXT_INTELLIGENCE, ("timestamped_text",), ("news_and_document_classification",), ("lawful timestamped text, source provenance and publication-time controls",), 2),
    ArchitectureSpec("finbert", "Financial-domain BERT", "language", ModelRole.TEXT_INTELLIGENCE, ("timestamped_financial_text",), ("financial_sentiment_and_event_extraction",), ("sentiment is not a price target or execution instruction",), 2),
    ArchitectureSpec("longformer", "Longformer", "language", ModelRole.TEXT_INTELLIGENCE, ("long_documents",), ("long_document_context",), ("timestamped document availability and source provenance",), 3),
    ArchitectureSpec("t5", "Text-to-Text Transformer", "language", ModelRole.TEXT_INTELLIGENCE, ("timestamped_text",), ("structured_research_extraction",), ("outputs require schema validation and source citations",), 3),
    ArchitectureSpec("som", "Self-Organizing Map", "neural_unsupervised", ModelRole.CLASSIFICATION, ("tabular_features",), ("market_state_clustering",), ("clusters are descriptive, not predictive probabilities",), 2),
    ArchitectureSpec("som_autoencoder", "SOM-Autoencoder Hybrid", "hybrid", ModelRole.ANOMALY, ("tabular_features",), ("regime_and_anomaly_mapping",), ("requires stable scaling and drift monitoring",), 3),
    ArchitectureSpec("dqn", "Deep Q-Network", "reinforcement_learning", ModelRole.EXECUTION_RESEARCH, ("simulator_state",), ("discrete_action_policy_research",), ("simulator-only until realistic costs, fills and safety gates exist",), 4),
    ArchitectureSpec("double_dqn", "Double DQN", "reinforcement_learning", ModelRole.EXECUTION_RESEARCH, ("simulator_state",), ("discrete_action_policy_research",), ("simulator-only; no broker permissions",), 4),
    ArchitectureSpec("ppo", "Proximal Policy Optimization", "reinforcement_learning", ModelRole.EXECUTION_RESEARCH, ("simulator_state",), ("policy_research",), ("simulator-only; no broker permissions",), 4),
    ArchitectureSpec("sac", "Soft Actor-Critic", "reinforcement_learning", ModelRole.EXECUTION_RESEARCH, ("simulator_state",), ("continuous_action_policy_research",), ("simulator-only; no broker permissions",), 4),
    ArchitectureSpec("maddpg", "Multi-Agent DDPG", "reinforcement_learning", ModelRole.EXECUTION_RESEARCH, ("multi_agent_simulator_state",), ("multi_agent_execution_research",), ("simulator-only; multi-agent non-stationarity risk",), 4),
    ArchitectureSpec("mixture_experts", "Mixture of Experts", "ensemble", ModelRole.ENSEMBLE, ("model_forecasts", "regime_features"), ("regime_conditioned_forecast_combination",), ("gating must be trained and validated out-of-sample",), 3),
    ArchitectureSpec("stacked_ensemble", "Stacked Neural Ensemble", "ensemble", ModelRole.ENSEMBLE, ("model_forecasts",), ("forecast_stacking",), ("meta-learner requires out-of-fold base predictions",), 3),
    ArchitectureSpec("quantum_hybrid", "Hybrid Quantum-Classical Neural Network", "experimental", ModelRole.REPRESENTATION, ("tabular_features",), ("experimental_feature_mapping",), ("research-only; require reproducible classical benchmark advantage",), 4),
)

ARCHITECTURES: Mapping[str, ArchitectureSpec] = MappingProxyType({x.key: x for x in _ARCHITECTURES})


@dataclass(frozen=True, slots=True)
class ModelCard:
    model_id: str
    architecture_key: str
    version: str
    stage: ModelStage
    feature_schema_version: str
    training_dataset_digest: str | None = None
    weights_digest: str | None = None
    metrics: Mapping[str, float] = field(default_factory=dict)
    notes: str = ""

    def __post_init__(self) -> None:
        if self.architecture_key not in ARCHITECTURES:
            raise ValueError("unknown architecture_key")
        if not self.model_id.strip() or not self.version.strip() or not self.feature_schema_version.strip():
            raise ValueError("model_id, version and feature_schema_version are required")
        if self.stage in {ModelStage.TRAINED, ModelStage.VALIDATED, ModelStage.APPROVED}:
            if not self.training_dataset_digest or not self.weights_digest:
                raise ValueError("trained-or-later model stages require dataset and weights digests")
        object.__setattr__(self, "metrics", MappingProxyType(dict(self.metrics)))


@dataclass(frozen=True, slots=True)
class ModelLink:
    source_model_id: str
    target_model_id: str
    relation: str


class NeuralModelRegistry:
    """In-memory registry and directed model relationship graph; persistence is future work."""
    ALLOWED_RELATIONS = frozenset({
        "compared_with", "ensemble_member", "distills_to", "teacher_for",
        "challenger_of", "shares_encoder_with", "feeds_features_to",
    })

    def __init__(self) -> None:
        self._models: dict[str, ModelCard] = {}
        self._links: set[ModelLink] = set()

    def register(self, card: ModelCard) -> None:
        current = self._models.get(card.model_id)
        if current is not None and current != card:
            raise ValueError("model_id already registered with different immutable metadata")
        self._models[card.model_id] = card

    def get(self, model_id: str) -> ModelCard:
        return self._models[model_id]

    def list_models(self) -> tuple[ModelCard, ...]:
        return tuple(self._models[k] for k in sorted(self._models))

    def link(self, source_model_id: str, target_model_id: str, relation: str) -> ModelLink:
        if source_model_id not in self._models or target_model_id not in self._models:
            raise ValueError("both model endpoints must be registered")
        if source_model_id == target_model_id:
            raise ValueError("self-links are not allowed")
        if relation not in self.ALLOWED_RELATIONS:
            raise ValueError("unsupported model relationship")
        link = ModelLink(source_model_id, target_model_id, relation)
        self._links.add(link)
        return link

    def links(self, model_id: str | None = None) -> tuple[ModelLink, ...]:
        values = self._links
        if model_id is not None:
            values = {x for x in values if x.source_model_id == model_id or x.target_model_id == model_id}
        return tuple(sorted(values, key=lambda x: (x.source_model_id, x.target_model_id, x.relation)))

    def architecture_catalogue(self) -> tuple[ArchitectureSpec, ...]:
        return tuple(ARCHITECTURES[k] for k in sorted(ARCHITECTURES))


def catalogue_digest() -> str:
    payload = [
        {"key": x.key, "name": x.name, "family": x.family, "role": x.role.value,
         "modalities": x.input_modalities, "tasks": x.suitable_tasks,
         "prerequisites": x.prerequisites, "risk_notes": x.risk_notes,
         "phase": x.recommended_phase}
        for x in ARCHITECTURES.values()
    ]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()
