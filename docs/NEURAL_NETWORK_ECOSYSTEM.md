# Neural-network ecosystem

## Purpose and status

The ecosystem is deliberately modular. This catalogue and registry provide architecture metadata, immutable model cards, stage gates and typed model-to-model links. They do **not** implement or train every listed neural architecture. Numerical backends, data connectors, training jobs, model weights and persistent registry storage are separate implementation milestones.

Current status: architecture catalogue and in-memory registry contracts. No neural architecture is marked trained, validated or approved by this addition.

## Architecture families

The canonical catalogue now contains the expanded architecture set (125 requested names, with equivalent labels mapped to existing canonical keys rather than duplicated registry records). It groups model families and specialist variants across feed-forward, convolutional/vision, recurrent/state-space, attention/language, autoencoding/generative, energy-based, unsupervised, graph, metric-learning, scientific, associative-memory, spiking, Bayesian, reinforcement-learning, spatial/set-learning and probabilistic families. The catalogue is metadata only; model code, weights and training are not implied.

The earlier baseline entries remain canonical where they already represented the same model. Display-name aliases are resolved through `ARCHITECTURE_ALIASES`; they do not create duplicate model cards or registry entries.

The original baseline catalogue contained these architecture variants:

- Feed-forward: MLP, Wide & Deep, Residual MLP.
- Recurrent/sequence: LSTM, GRU, Bidirectional GRU, Seq2Seq.
- Convolutional/time-series: TCN, WaveNet-style causal CNN, InceptionTime, 1D ResNet.
- Attention/time-series transformers: Transformer Encoder, Temporal Fusion Transformer, PatchTST, iTransformer, Informer, Autoformer, TimesNet.
- Hybrid: CNN-LSTM, Conv-Transformer, TCN-GRU.
- Generative/representation: Autoencoder, VAE, Denoising Autoencoder, GAN, time-series diffusion.
- Graph: ST-GNN, GAT, GraphSAGE, heterogeneous GNN.
- Language: BERT, FinBERT, Longformer, T5.
- Unsupervised neural mapping: SOM, SOM-Autoencoder.
- Reinforcement learning: DQN, Double DQN, PPO, SAC, MADDPG.
- Ensembles: Mixture of Experts, stacked neural ensemble.
- Experimental: hybrid quantum-classical network.

## Expanded catalogue policy

The expanded catalogue preserves family/variant relationships and maps synonymous names to one canonical key. Application-specific vision models (detection, segmentation and image encoders) remain catalogued but are not automatically selected for market forecasting. Models requiring images, point clouds, timestamped text, event graphs, simulator state or scientific physical constraints must declare compatible input contracts before implementation. No synthetic data is promoted to observed market evidence.

## Linking model components

The NeuralModelRegistry registers immutable model cards and connects them with typed directed relationships: compared_with, ensemble_member, distills_to, teacher_for, challenger_of, shares_encoder_with, and feeds_features_to. Both endpoints must exist before a link can be created. Model IDs cannot be silently rebound to different metadata.

The registry is currently in-memory. Persistent registry storage and synchronization with the canonical market-event graph are future tasks. Every canonical architecture is also connected to exactly one typed `member_of` family edge by `architecture_links()`. Alias resolution maps equivalent labels to canonical keys without creating duplicate architecture or model-card records. The architecture catalogue itself has a stable SHA-256 digest for version tracking.

## Model lifecycle

catalogued → contracted → implemented → trained → validated → approved

A trained-or-later model card requires a training dataset digest and weights digest. This prevents a model from being labelled trained without traceable artifacts. Approval additionally requires out-of-sample validation, calibration where applicable, reproducible training, documented limitations, and governance approval; the current contract does not automatically confer approval.

## Data and evaluation requirements

All models must consume versioned, point-in-time feature contracts. No future bars, revised data unavailable at forecast time, survivorship leakage or random train/test splits across time are permitted. Use purged/embargoed walk-forward splits and an untouched holdout. Compare against naive random walk, historical mean, linear/logistic and regularized statistical baselines.

Forecast models: MAE/RMSE, directional diagnostics, interval coverage and calibration. Classification: precision/recall, balanced accuracy, Brier/log loss and calibration. Anomaly models: false-positive burden and detection delay. RL: risk-adjusted simulator results, drawdown, turnover, tail loss and sensitivity to costs. All results require confidence intervals and regime segmentation.

## Integration topology

- Shared canonical market data and versioned feature library feed eligible models.
- Forecast and anomaly models publish advisory outputs with dataset, feature, model and output digests.
- Text models consume timestamped, source-attributed documents, not future or unverified headlines.
- Graph models consume time-bounded graph snapshots with provenance and leakage-safe edges.
- Ensemble models combine only out-of-fold or otherwise leakage-safe predictions.
- RL models are simulator-only until a realistic event-driven simulator and independent risk controls have passed validation.
- HCIDM remains the reasoning authority over the unified event graph.
- The independent hard risk governor remains the sole execution-authorization authority. No model, ensemble, LLM or graph edge can authorize or submit an order.

## Implementation order

1. Persist model registry and model-to-event-graph attribution.
2. Define versioned feature tensor schemas and point-in-time dataset builder.
3. Add CPU-first MLP reference implementation and training/evaluation harness.
4. Add GRU/LSTM and TCN challengers.
5. Add calibration, drift, champion/challenger and rollback controls.
6. Add graph models after graph ontology and temporal snapshots are ready.
7. Add transformer and text models when data supports them.
8. Add generative models for scenario research only.
9. Add reinforcement learning only after realistic paper simulation.
10. Consider quantum models only if a reproducible benchmark shows advantage over classical baselines.

## Quantitative-trading architecture routing

The expanded general catalogue is supplemented by six task-specific canonical variants, without duplicating their component architectures:

| Bottleneck | Canonical route | Required evidence / boundary |
|---|---|---|
| Fast intraday price forecasting | TCN, WaveNet, N-BEATS, N-HiTS; TFT/Transformer and Mamba/S4 challengers | Causal bars/features, measured inference latency, purged walk-forward results |
| L2/L3 order-book microstructure | DeepLOB (CNN-LSTM), CNN with soft attention | Timestamped depth snapshots, event sequencing, queue/fill model and venue-specific costs |
| Cross-asset relationships | GAT, GCN, GraphSAGE, ST-GNN; Perceiver/Perceiver IO for heterogeneous modalities | Point-in-time graph edges, survivorship-safe universe, modality timestamps and provenance |
| Execution research and sizing | PPO/SAC actor-critic, DQN/Double/Dueling DQN | Event-driven paper simulator only; realistic fees, spread, latency, partial fills, queue position and market impact |
| Regime and uncertainty filtering | DAE/VAE, SOM, Bayesian neural network | Calibrated uncertainty, out-of-distribution tests, false-positive cost and drift monitoring |
| Synthetic stress research | TimeGAN, conditional GAN, diffusion | Synthetic data is clearly labelled and never substitutes for observed market evidence |

Architecture names do not imply a claimed performance advantage. Any quoted latency target (including sub-50ms) must be benchmarked on the actual hardware, batch size, data path and inference runtime; it is not assumed by this catalogue. Dropout values are tunable hyperparameters, not universal prescriptions. Log returns, volatility-scaled/normalized features and fractional-differentiated features may be evaluated, but stationarity must be tested rather than assumed.

### Model-to-pipeline assignment

Each model card should declare its bottleneck, instrument universe, venue, input depth, forecast horizon, execution mode, feature-schema digest, training-data digest and hardware/runtime profile. Models publish advisory forecasts or diagnostics only. Forecasting models do not size live positions; RL agents do not route orders; uncertainty scores do not override the hard risk governor. HCIDM retains reasoning authority over the unified event graph, and the independent fail-closed risk governor remains the sole execution authorization authority.
