"""Optional CPU PyTorch sequence research. No orders, sizing, or execution authority.

Uses existing canonical GRU, LSTM and CNN architecture keys. Long GRU refers
to a bounded historical window, not a separate duplicate architecture.
LoRA adapts a frozen projection only; it does not train an execution policy.
DQN and quantum_hybrid remain catalogue-only in this backend.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from copy import deepcopy
from hashlib import sha256
from math import isfinite
from statistics import mean
from threading import Lock
from itertools import islice
import struct
from .hardware_profile import detect, budget
from .neural_ecosystem import (
    ModelCard, ModelStage, NeuralModelRegistry, resolve_architecture_key,
)

_TRAIN_LOCK = Lock()


class SequenceBackendUnavailable(RuntimeError):
    pass


def _torch():
    try:
        import torch
    except (ImportError, OSError) as exc:
        raise SequenceBackendUnavailable(
            "Optional verified CPU PyTorch runtime is not installed"
        ) from exc
    return torch


def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone-aware feature/label times required")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class SequenceConfig:
    architecture: str = "gru"
    window: int = 64
    feature_count: int = 4
    hidden_size: int = 16
    epochs: int = 4
    batch_size: int = 32
    learning_rate: float = .001
    seed: int = 17
    lora_rank: int = 2

    def __post_init__(self):
        key = resolve_architecture_key(self.architecture)
        if key not in {"gru", "lstm", "cnn"}:
            raise ValueError("architecture has no implemented sequence backend")
        object.__setattr__(self, "architecture", key)
        for value, minimum, maximum in (
            (self.window, 2, 512), (self.feature_count, 1, 32),
            (self.hidden_size, 4, 64), (self.epochs, 1, 12),
            (self.batch_size, 1, 64), (self.lora_rank, 1, min(8, self.hidden_size)),
            (self.seed, 0, 2**31-1),
        ):
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError("invalid bounded sequence configuration")
        if not isfinite(self.learning_rate) or not 0 < self.learning_rate <= .01:
            raise ValueError("invalid learning rate")


@dataclass(frozen=True)
class SequenceExample:
    """Rows are feature values already observed at their stated times.

    The caller must derive them from validated point-in-time data. This
    backend checks declared chronology but cannot verify external provenance.
    Labels are scalar realized targets observed only at label_available_at.
    """
    features: tuple[tuple[float, ...], ...]
    feature_available_at: tuple[datetime, ...]
    label: float
    label_available_at: datetime


@dataclass
class FittedSequence:
    """In-memory research model only. No automatic persistence or promotion."""
    model: object
    config: SequenceConfig
    center: object
    scale: object
    baseline_prediction: float
    trained_through: datetime
    card: ModelCard
    execution_authorized: bool = False


def _validate(examples, config, cutoff, *, after=None):
    rows = tuple(islice(examples, 8193))
    if not 2 <= len(rows) <= 8192:
        raise ValueError("require 2 to 8192 bounded examples")
    cutoff = _utc(cutoff)
    last = None
    for row in rows:
        if not isinstance(row, SequenceExample):
            raise TypeError("SequenceExample required")
        if len(row.features) != config.window or len(row.feature_available_at) != config.window:
            raise ValueError("window shape mismatch")
        times = tuple(_utc(t) for t in row.feature_available_at)
        if any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("features must be strictly chronological")
        if last is not None and last >= times[-1]:
            raise ValueError("examples must be strictly chronological")
        if after is not None and times[-1] <= _utc(after):
            raise ValueError("purge failed: example decision does not follow prior label maturity")
        maturity = _utc(row.label_available_at)
        if not times[-1] < maturity <= cutoff:
            raise ValueError("label unavailable at cutoff or not strictly after features")
        if not isfinite(row.label):
            raise ValueError("non-finite target")
        for values in row.features:
            if len(values) != config.feature_count or any(not isfinite(v) for v in values):
                raise ValueError("feature shape mismatch or non-finite feature")
        last = times[-1]
    return rows


def _resource_check(count, config):
    r = budget(detect())
    # Advisory conservative estimate: source tuples, tensor copies, activations,
    # optimizer workspace. No claim of OS-enforced quota.
    estimate = count * config.window * config.feature_count * 80
    estimate += config.batch_size * config.window * config.hidden_size * 128
    estimate += 64 * 1024 * 1024
    if not r["training_allowed"] or estimate > r["memory_bytes"]:
        raise SequenceBackendUnavailable("CPU resource guard deferred sequence training")
    return r


def _data_digest(rows):
    h = sha256()
    for row in rows:
        for ts, values in zip(row.feature_available_at, row.features):
            h.update(_utc(ts).isoformat().encode())
            h.update(struct.pack("<" + "d" * len(values), *values))
        h.update(_utc(row.label_available_at).isoformat().encode())
        h.update(struct.pack("<d", row.label))
    return h.hexdigest()


def _weights_digest(model, center, scale, baseline):
    h = sha256()
    for key, value in sorted(model.state_dict().items()):
        h.update(key.encode())
        h.update(str(tuple(value.shape)).encode())
        h.update(value.detach().cpu().contiguous().numpy().tobytes())
    for value in (center, scale):
        h.update(value.detach().cpu().contiguous().numpy().tobytes())
    h.update(struct.pack("<d", baseline))
    return h.hexdigest()


def _network(torch, config):
    nn = torch.nn
    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.kind = config.architecture
            h = config.hidden_size
            if self.kind == "gru":
                self.encoder = nn.GRU(config.feature_count, h, batch_first=True)
            elif self.kind == "lstm":
                self.encoder = nn.LSTM(config.feature_count, h, batch_first=True)
            else:
                # Unpadded convolution, read only the last available output.
                self.encoder = nn.Sequential(
                    nn.Conv1d(config.feature_count, h, kernel_size=2), nn.ReLU()
                )
            self.projection = nn.Linear(h, h)
            self.activation = nn.ReLU()
            self.head = nn.Linear(h, 1)
            self.adapter_a = None
            self.adapter_b = None

        def forward(self, x):
            if self.kind == "cnn":
                z = self.encoder(x.transpose(1, 2))[:, :, -1]
            else:
                z = self.encoder(x)[0][:, -1]
            p = self.projection(z)
            if self.adapter_a is not None:
                p = p + self.adapter_b(self.adapter_a(z)) / self.adapter_a.out_features
            return self.head(self.activation(p)).squeeze(-1)

        def freeze_and_attach(self):
            for p in self.parameters():
                p.requires_grad_(False)
            h = config.hidden_size
            rank = config.lora_rank
            self.adapter_a = nn.Linear(h, rank, bias=False)
            self.adapter_b = nn.Linear(rank, h, bias=False)
            nn.init.zeros_(self.adapter_b.weight)
    return Net().cpu()


def _arrays(torch, rows):
    x = torch.tensor([row.features for row in rows], dtype=torch.float32, device="cpu")
    y = torch.tensor([row.label for row in rows], dtype=torch.float32, device="cpu")
    if not torch.isfinite(x).all() or not torch.isfinite(y).all():
        raise ValueError("input exceeds finite CPU float32 range")
    return x, y


def _fit(torch, model, x, y, center, scale, config, r):
    x = (x - center) / scale
    if not torch.isfinite(x).all():
        raise ValueError("non-finite standardized features")
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.Adam(params, lr=config.learning_rate)
    size = min(config.batch_size, r["batch_size"])
    model.train()
    for _ in range(config.epochs):
        fresh = _resource_check(len(y), config)
        if fresh["workers"] < r["workers"]:
            raise SequenceBackendUnavailable("CPU worker budget decreased; defer training")
        size = min(size, fresh["batch_size"])
        for i in range(0, len(y), size):
            opt.zero_grad()
            pred = model(x[i:i+size])
            loss = torch.nn.functional.mse_loss(pred, y[i:i+size])
            if not torch.isfinite(loss):
                raise ValueError("non-finite training loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True)
            opt.step()
    model.eval()
    if any(not torch.isfinite(p).all() for p in model.parameters()):
        raise ValueError("non-finite weights")


def fit_sequence(examples, config, *, cutoff, model_id, version,
                 feature_schema_version, registry: NeuralModelRegistry | None = None):
    """Fit base on mature targets only; never validates or approves trading."""
    rows = _validate(examples, config, cutoff)
    if not _TRAIN_LOCK.acquire(blocking=False):
        raise SequenceBackendUnavailable("sequence training busy")
    try:
        r = _resource_check(len(rows), config)
        torch = _torch()
        old_threads = torch.get_num_threads()
        try:
            torch.set_num_threads(r["workers"])
            with torch.random.fork_rng(devices=[]):
                torch.manual_seed(config.seed)
                x, y = _arrays(torch, rows)
                center = x.mean(dim=(0,1))
                scale = x.std(dim=(0,1), correction=0).clamp_min(1e-6)
                model = _network(torch, config)
                _fit(torch, model, x, y, center, scale, config, r)
        finally:
            torch.set_num_threads(old_threads)
        baseline = mean(row.label for row in rows)
        card = ModelCard(model_id, config.architecture, version, ModelStage.TRAINED,
                         feature_schema_version, _data_digest(rows), _weights_digest(model, center, scale, baseline),
                         notes="CPU sequence research; no execution authority")
        if registry is not None:
            registry.register(card)
        return FittedSequence(model, config, center, scale, baseline,
                              max(_utc(row.label_available_at) for row in rows), card)
    finally:
        _TRAIN_LOCK.release()


def fit_lora(base, examples, *, cutoff, model_id, version,
             registry: NeuralModelRegistry | None = None):
    """Attach a low-rank projection update; base, scaler and head remain frozen."""
    if base.model.adapter_a is not None:
        raise ValueError("LoRA base must be an unadapted trained model")
    if _weights_digest(base.model, base.center, base.scale, base.baseline_prediction) != base.card.weights_digest:
        raise ValueError("base weight digest mismatch")
    rows = _validate(examples, base.config, cutoff, after=base.trained_through)
    if not _TRAIN_LOCK.acquire(blocking=False):
        raise SequenceBackendUnavailable("sequence training busy")
    try:
        r = _resource_check(len(rows), base.config)
        torch = _torch()
        old_threads = torch.get_num_threads()
        try:
            torch.set_num_threads(r["workers"])
            with torch.random.fork_rng(devices=[]):
                torch.manual_seed(base.config.seed)
                model = deepcopy(base.model).cpu()
                model.freeze_and_attach()
                x, y = _arrays(torch, rows)
                _fit(torch, model, x, y, base.center, base.scale, base.config, r)
        finally:
            torch.set_num_threads(old_threads)
        card = ModelCard(model_id, base.card.architecture_key, version, ModelStage.TRAINED,
                         base.card.feature_schema_version, _data_digest(rows),
                         _weights_digest(model, base.center, base.scale, base.baseline_prediction), notes="Frozen-base LoRA research challenger")
        if registry is not None:
            registry.register(base.card)
            registry.register(card)
            registry.link(card.model_id, base.card.model_id, "challenger_of")
        return FittedSequence(model, base.config, base.center.clone(), base.scale.clone(),
                              base.baseline_prediction,
                              max(_utc(row.label_available_at) for row in rows), card)
    finally:
        _TRAIN_LOCK.release()


def evaluate_sequence(fitted, examples, *, cutoff):
    """One chronological, purged evaluation against frozen development mean.

    The caller must keep final holdout selection separate from tuning.
    No model promotion and no trading authorization are emitted.
    """
    rows = _validate(examples, fitted.config, cutoff, after=fitted.trained_through)
    if _weights_digest(fitted.model, fitted.center, fitted.scale, fitted.baseline_prediction) != fitted.card.weights_digest:
        raise ValueError("weight digest mismatch")
    if not _TRAIN_LOCK.acquire(blocking=False):
        raise SequenceBackendUnavailable("sequence backend busy")
    try:
        r = _resource_check(len(rows), fitted.config)
        torch = _torch()
        old_threads = torch.get_num_threads()
        try:
            torch.set_num_threads(r["workers"])
            with torch.no_grad():
                x, y = _arrays(torch, rows)
                preds=[]
                size = min(fitted.config.batch_size, r["batch_size"])
                fitted.model.eval()
                for i in range(0, len(y), size):
                    preds.extend(fitted.model((x[i:i+size]-fitted.center)/fitted.scale).tolist())
        finally:
            torch.set_num_threads(old_threads)
    finally:
        _TRAIN_LOCK.release()
    if not all(isfinite(x) for x in preds):
        raise ValueError("non-finite prediction")
    actual = [row.label for row in rows]
    return dict(n=len(rows), mae=mean(abs(p-y) for p,y in zip(preds,actual)),
                baseline_mae=mean(abs(fitted.baseline_prediction-y) for y in actual),
                mse=mean((p-y)**2 for p,y in zip(preds,actual)),
                dataset_digest=_data_digest(rows), execution_authorized=False,
                research_only=True)
