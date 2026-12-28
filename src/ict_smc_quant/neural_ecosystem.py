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

# Expanded canonical catalogue additions. Existing equivalent keys are reused above.
_EXPANDED_ARCHITECTURES = (
    ArchitectureSpec("perceptron", "Perceptron", "feedforward", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("fnn", "Feedforward Neural Network", "feedforward", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("rbfn", "Radial Basis Function Network", "feedforward", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("elm", "Extreme Learning Machine", "feedforward", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("kan", "Kolmogorov-Arnold Network", "feedforward", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("highway_network", "Highway Network", "feedforward", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("densenet", "DenseNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("fractalnet", "FractalNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("senet", "Squeeze-and-Excitation Network", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("resnext", "ResNeXt", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("wideresnet", "Wide Residual Network", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("mobilenet", "MobileNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("shufflenet", "ShuffleNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("efficientnet", "EfficientNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("convnext", "ConvNeXt", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("cnn", "Convolutional Neural Network", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("lenet", "LeNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("alexnet", "AlexNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("vggnet", "VGGNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("googlenet", "GoogLeNet / Inception", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("nin", "Network in Network", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("xception", "Xception", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("unet", "U-Net", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("segnet", "SegNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("mask_rcnn", "Mask R-CNN", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("faster_rcnn", "Faster R-CNN", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("rcnn", "R-CNN", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("yolo", "YOLO", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("ssd", "Single Shot MultiBox Detector", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("retinanet", "RetinaNet", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("capsnet", "Capsule Network", "convolutional", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("vit", "Vision Transformer", "vision_transformer", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("swin_transformer", "Swin Transformer", "vision_transformer", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("deit", "Data-efficient Image Transformer", "vision_transformer", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("detr", "Detection Transformer", "vision_transformer", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("sam", "Segment Anything Model", "vision_transformer", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("stn", "Spatial Transformer Network", "vision_transformer", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("rnn", "Recurrent Neural Network", "recurrent", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("birnn", "Bidirectional RNN", "recurrent", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("peephole_lstm", "Peephole LSTM", "recurrent", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("indrnn", "Independently Recurrent Neural Network", "recurrent", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("esn", "Echo State Network", "reservoir", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("lsm", "Liquid State Machine", "spiking", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("tdnn", "Time Delay Neural Network", "temporal", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("ntm", "Neural Turing Machine", "memory_augmented", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("dnc", "Differentiable Neural Computer", "memory_augmented", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("s4", "Structured State Space Sequence Model", "state_space", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("mamba", "Mamba Selective State Space Model", "state_space", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("rwkv", "RWKV", "state_space", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("hyena", "Hyena Hierarchy", "state_space", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("retnet", "Retentive Network", "state_space", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("xlstm", "xLSTM", "recurrent", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("transformer", "Transformer", "attention", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("gpt", "Generative Pre-trained Transformer", "language", ModelRole.TEXT_INTELLIGENCE, ("time_series",), ("timestamped_text",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("roberta", "RoBERTa", "language", ModelRole.TEXT_INTELLIGENCE, ("time_series",), ("timestamped_text",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("xlnet", "XLNet", "language", ModelRole.TEXT_INTELLIGENCE, ("time_series",), ("timestamped_text",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("reformer", "Reformer", "attention", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("linformer", "Linformer", "attention", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("switch_transformer", "Switch Transformer", "attention", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("moe_transformer", "Mixture of Experts Transformer", "ensemble", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("perceiver", "Perceiver", "attention", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("perceiver_io", "Perceiver IO", "attention", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("sparse_autoencoder", "Sparse Autoencoder", "generative", ModelRole.ANOMALY, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("contractive_autoencoder", "Contractive Autoencoder", "generative", ModelRole.ANOMALY, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("beta_vae", "Beta-VAE", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("vq_vae", "Vector Quantized VAE", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("mae", "Masked Autoencoder", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("dcgan", "Deep Convolutional GAN", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("wgan", "Wasserstein GAN", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("cgan", "Conditional GAN", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("stylegan", "StyleGAN", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("cyclegan", "CycleGAN", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("pix2pix", "Pix2Pix", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("biggan", "BigGAN", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("ddpm", "Denoising Diffusion Probabilistic Model", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("ldm", "Latent Diffusion Model", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("dit", "Diffusion Transformer", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("score_based", "Score-Based Generative Model", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("consistency_model", "Consistency Model", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("flow_matching", "Flow Matching Network", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("normalizing_flow", "Normalizing Flow", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("realnvp", "RealNVP", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("glow", "Glow", "generative", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("ebm", "Energy-Based Model", "energy_based", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("boltzmann_machine", "Boltzmann Machine", "energy_based", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("rbm", "Restricted Boltzmann Machine", "energy_based", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("dbn", "Deep Belief Network", "energy_based", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("dbm", "Deep Boltzmann Machine", "energy_based", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("art", "Adaptive Resonance Theory Network", "unsupervised", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("lvq", "Learning Vector Quantization", "unsupervised", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("gnn", "Graph Neural Network", "graph", ModelRole.GRAPH_REASONING, ("time_series",), ("temporal_graph_reasoning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("gcn", "Graph Convolutional Network", "graph", ModelRole.GRAPH_REASONING, ("time_series",), ("temporal_graph_reasoning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("gin", "Graph Isomorphism Network", "graph", ModelRole.GRAPH_REASONING, ("time_series",), ("temporal_graph_reasoning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("mpnn", "Message Passing Neural Network", "graph", ModelRole.GRAPH_REASONING, ("time_series",), ("temporal_graph_reasoning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("siamese", "Siamese Neural Network", "metric_learning", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("triplet", "Triplet Network", "metric_learning", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("pinn", "Physics-Informed Neural Network", "scientific", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("neural_ode", "Neural Ordinary Differential Equation", "scientific", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("hopfield", "Hopfield Network", "associative_memory", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("modern_hopfield", "Modern Hopfield Network", "associative_memory", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("snn", "Spiking Neural Network", "spiking", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("bnn", "Bayesian Neural Network", "bayesian", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("actor_critic", "Actor-Critic Network", "reinforcement_learning", ModelRole.EXECUTION_RESEARCH, ("time_series",), ("simulator_policy_research",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("nerf", "Neural Radiance Field", "spatial", ModelRole.REPRESENTATION, ("time_series",), ("representation_learning",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("pointnet", "PointNet", "spatial", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("pointnet2", "PointNet++", "spatial", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("deep_sets", "Deep Sets", "set_learning", ModelRole.CLASSIFICATION, ("time_series",), ("classification",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
    ArchitectureSpec("neural_process", "Neural Process", "probabilistic", ModelRole.FORECAST, ("time_series",), ("forecasting",), ("catalogued architecture; numerical implementation and training are not implied",), 2),
)
_ARCHITECTURES = _ARCHITECTURES + _EXPANDED_ARCHITECTURES

# Quantitative-trading specialists absent from the general architecture list.
# These are unique canonical entries; existing TCN/WaveNet/TFT/GAT/GCN/LSTM/GRU,
# Perceiver, VAE/DAE, GAN/diffusion, BNN, PPO/SAC and DQN entries are reused.
_QUANT_SPECIALISTS = (
    ArchitectureSpec("logistic_regression", "Logistic Regression", "classical_ml", ModelRole.CLASSIFICATION, ("tabular_features",), ("binary_net_outcome_prediction",)),
    ArchitectureSpec("random_forest_classifier", "Random Forest Classifier", "classical_ml", ModelRole.CLASSIFICATION, ("tabular_features",), ("binary_net_outcome_prediction",)),
    ArchitectureSpec("extra_trees_classifier", "Extremely Randomized Trees Classifier", "classical_ml", ModelRole.CLASSIFICATION, ("tabular_features",), ("diversified_tree_challenger",)),
    ArchitectureSpec("gradient_boosting_classifier", "Gradient Boosting Classifier", "classical_ml", ModelRole.CLASSIFICATION, ("tabular_features",), ("sequential_residual_challenger",)),
    ArchitectureSpec("nbeats", "N-BEATS", "forecast_decomposition", ModelRole.FORECAST, ("time_series",), ("interpretable_trend_and_seasonality_forecasting",), ("point-in-time windows and scale-aware walk-forward evaluation",), 1),
    ArchitectureSpec("nhits", "N-HiTS", "forecast_decomposition", ModelRole.FORECAST, ("time_series",), ("multi_scale_hierarchical_forecasting",), ("point-in-time windows and scale-aware walk-forward evaluation",), 1),
    ArchitectureSpec("deeplob", "DeepLOB (CNN-LSTM)", "lob_microstructure", ModelRole.CLASSIFICATION, ("level2_order_book", "order_flow_sequence"), ("order_book_imbalance_and_short_horizon_midprice_classification",), ("requires timestamped L2/L3 snapshots, event sequencing, queue-aware costs and venue-specific data",), 2),
    ArchitectureSpec("cnn_soft_attention", "CNN with Soft Attention", "lob_microstructure", ModelRole.CLASSIFICATION, ("level2_order_book", "time_series"), ("local_microstructure_pattern_attention",), ("causal attention mask and measured hardware latency required",), 2),
    ArchitectureSpec("dueling_dqn", "Dueling Double DQN", "reinforcement_learning", ModelRole.EXECUTION_RESEARCH, ("simulator_state",), ("discrete_execution_action_research",), ("paper-simulator-only; calibrated queue position, fills, fees and slippage required",), 4),
    ArchitectureSpec("timegan", "TimeGAN", "generative", ModelRole.REPRESENTATION, ("time_series",), ("synthetic_market_path_research",), ("synthetic paths must be segregated from observed evidence and used only for stress research",), 4),
)
_ARCHITECTURES = _ARCHITECTURES + _QUANT_SPECIALISTS

# Display-name aliases point to canonical keys; aliases are not duplicate registry entries.
ARCHITECTURE_ALIASES: Mapping[str, str] = MappingProxyType({
    "feedforward_neural_network": "mlp", "convolutional_neural_network": "cnn",
    "long_short_term_memory": "lstm", "gated_recurrent_unit": "gru",
    "long_gru": "gru", "qnn": "quantum_hybrid", "quantum_neural_network": "quantum_hybrid",
    "bidirectional_gru": "bidirectional_gru", "wave_net": "wavenet",
    "bert_family": "bert", "text_to_text_transformer": "t5",
    "self_organizing_map": "som", "graph_attention_network": "gat",
    "graph_sample_and_aggregate": "graphsage", "deep_q_network": "dqn",
    "mixture_of_experts": "mixture_experts", "variational_autoencoder": "vae",
    "denoising_diffusion": "diffusion_ts",
})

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

    # These edges represent a deliberate computation/training dependency.
    # Comparisons and challenger relations are informational, not schedules.
    DEPENDENCY_RELATIONS = frozenset({"ensemble_member","feeds_features_to","teacher_for","distills_to"})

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
        if relation in self.DEPENDENCY_RELATIONS:
            # Validate before mutation, including mixed dependency edge kinds.
            self._dependency_order(self._links | {link})
        self._links.add(link)
        return link

    def _dependency_order(self, links, targets=None):
        nodes=set(self._models)
        incoming={n:set() for n in nodes}
        for link in links:
            if link.relation in self.DEPENDENCY_RELATIONS:
                incoming[link.target_model_id].add(link.source_model_id)
        if targets is not None:
            keep=set(targets)
            if not keep<=nodes:raise ValueError("unknown dependency target")
            pending=list(keep)
            while pending:
                for parent in incoming[pending.pop()]-keep:
                    keep.add(parent);pending.append(parent)
            nodes=keep
        indegree={n:incoming[n]&nodes for n in nodes}
        order=[]
        while indegree:
            ready=sorted(n for n,deps in indegree.items() if not deps)
            if not ready:raise ValueError("model dependency cycle")
            order.append(tuple(ready))
            for n in ready:del indegree[n]
            for deps in indegree.values():deps.difference_update(ready)
        return tuple(order)

    def dependency_plan(self, targets=None):
        """Topological parallelizable layers. No scheduling or execution authority.

        Shared inputs can still make independent nodes statistically correlated.
        """
        if isinstance(targets,str):targets=(targets,)
        return self._dependency_order(self._links,targets)

    def links(self, model_id: str | None = None) -> tuple[ModelLink, ...]:
        values = self._links
        if model_id is not None:
            values = {x for x in values if x.source_model_id == model_id or x.target_model_id == model_id}
        return tuple(sorted(values, key=lambda x: (x.source_model_id, x.target_model_id, x.relation)))

    def architecture_catalogue(self) -> tuple[ArchitectureSpec, ...]:
        return tuple(ARCHITECTURES[k] for k in sorted(ARCHITECTURES))


@dataclass(frozen=True, slots=True)
class ArchitectureLink:
    """Canonical architecture-to-family edge; does not instantiate a model."""
    source_key: str
    target_key: str
    relation: str = "member_of"


def resolve_architecture_key(key_or_alias: str) -> str:
    """Resolve a canonical key or display alias without creating duplicate entries."""
    key = key_or_alias.strip().lower()
    resolved = ARCHITECTURE_ALIASES.get(key, key)
    if resolved not in ARCHITECTURES:
        raise KeyError(key_or_alias)
    return resolved


def architecture_links() -> tuple[ArchitectureLink, ...]:
    """Return one deterministic family-membership edge for every canonical entry."""
    return tuple(
        ArchitectureLink(spec.key, f"family:{spec.family}")
        for spec in sorted(ARCHITECTURES.values(), key=lambda item: item.key)
    )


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
