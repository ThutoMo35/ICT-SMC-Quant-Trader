"""Internal causal sequence primitives for research-only model experiments.

This module is deliberately not a trained transformer or a trading strategy.
It provides deterministic, timestamp-safe building blocks. Hash embeddings are
plumbing fixtures, not semantic representations; learned training, fitted
calibration and a production inference service remain separate work.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from hashlib import blake2b
from math import cos, exp, fsum, isfinite, log, sin, sqrt
import re
from typing import Iterable, Sequence

from .contracts import MarketBar

Vector = tuple[float, ...]
Matrix = tuple[Vector, ...]


def _utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset().total_seconds() != 0:
        raise ValueError(f"{field_name} must be expressed in UTC")


def _vector(values: Sequence[float], field_name: str) -> Vector:
    result = tuple(float(value) for value in values)
    if not result or not all(isfinite(value) for value in result):
        raise ValueError(f"{field_name} must be a non-empty finite vector")
    return result


def _matrix(values: Sequence[Sequence[float]], field_name: str) -> Matrix:
    result = tuple(_vector(row, field_name) for row in values)
    if not result:
        raise ValueError(f"{field_name} must contain at least one row")
    width = len(result[0])
    if any(len(row) != width for row in result):
        raise ValueError(f"{field_name} rows must have equal width")
    return result


@dataclass(frozen=True, slots=True)
class SequenceToken:
    kind: str
    value: str
    event_time: datetime
    available_at: datetime
    position: int
    source_id: str | None = None

    def __post_init__(self) -> None:
        if not self.kind.strip() or not self.value.strip():
            raise ValueError("token kind and value are required")
        _utc(self.event_time, "event_time")
        _utc(self.available_at, "available_at")
        if self.available_at < self.event_time:
            raise ValueError("available_at cannot precede event_time")
        if self.position < 0:
            raise ValueError("position cannot be negative")


@dataclass(frozen=True, slots=True)
class QKV:
    query: Vector
    key: Vector
    value: Vector


@dataclass(frozen=True, slots=True)
class AttentionResult:
    context: Vector
    weights: Vector


@dataclass(frozen=True, slots=True)
class MultiHeadAttentionResult:
    context: Vector
    head_weights: tuple[Vector, ...]


@dataclass(frozen=True, slots=True)
class KVCacheSnapshot:
    keys: tuple[Vector, ...]
    values: tuple[Vector, ...]
    timestamps: tuple[datetime, ...]
    positions: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class LabelWindow:
    prediction_time: datetime
    label_end_time: datetime

    def __post_init__(self) -> None:
        _utc(self.prediction_time, "prediction_time")
        _utc(self.label_end_time, "label_end_time")
        if self.label_end_time < self.prediction_time:
            raise ValueError("label_end_time cannot precede prediction_time")


@dataclass(frozen=True, slots=True)
class TemporalFold:
    train_indices: tuple[int, ...]
    validation_indices: tuple[int, ...]
    test_indices: tuple[int, ...]
    purged_train_indices: tuple[int, ...]
    purged_validation_indices: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ConceptStatus:
    number: int
    concept: str
    implementation: str


SEQUENCE_CONCEPTS = (
    ConceptStatus(1, "tokenization", "Closed-bar and timestamped news tokenizers implemented"),
    ConceptStatus(2, "embeddings", "Deterministic hash embedding for plumbing only; learned embedding deferred"),
    ConceptStatus(3, "positional and time encoding", "Deterministic sinusoidal position/time encoding implemented"),
    ConceptStatus(4, "query-key-value representations", "Linear Q/K/V projection primitive implemented"),
    ConceptStatus(5, "scaled dot-product attention", "Scaled attention primitive implemented"),
    ConceptStatus(6, "causal masking", "Timestamp-based future-key mask enforced by attention"),
    ConceptStatus(7, "multi-head attention", "Independent causal heads and concatenation implemented"),
    ConceptStatus(8, "feed-forward processing", "Two-layer ReLU feed-forward primitive implemented"),
    ConceptStatus(9, "residual pathways", "Residual addition primitive implemented"),
    ConceptStatus(10, "normalization", "Layer normalization primitive implemented"),
    ConceptStatus(11, "softmax and calibration", "Stable log-softmax, categorical entropy and scoring metrics; fitted calibrator deferred"),
    ConceptStatus(12, "next-event or next-state prediction", "Logit-to-state distribution adapter only; no trained predictor"),
    ConceptStatus(13, "supervised loss", "Numerically stable categorical cross-entropy primitive implemented"),
    ConceptStatus(14, "sequence uncertainty diagnostics", "Perplexity diagnostic implemented"),
    ConceptStatus(15, "gradient optimization", "Deterministic SGD update primitive; training loop deferred"),
    ConceptStatus(16, "weight decay", "L2 weight-decay term included in SGD update primitive"),
    ConceptStatus(17, "temperature controls", "Positive inference temperature supported"),
    ConceptStatus(18, "top-k filtering", "Probability-preserving top-k candidate filter implemented"),
    ConceptStatus(19, "top-p filtering", "Probability-preserving nucleus candidate filter implemented"),
    ConceptStatus(20, "KV caching", "Append-only, timestamp-checked key/value cache implemented"),
)


def tokenize_market_bar(
    bar: MarketBar, decision_time: datetime, position_start: int = 0
) -> tuple[SequenceToken, ...]:
    """Tokenize one closed bar only after both event and receipt times are known."""
    _utc(decision_time, "decision_time")
    if not bar.is_closed:
        raise ValueError("only closed bars can be tokenized")
    if bar.timestamp > decision_time or bar.received_at > decision_time:
        return ()
    direction = "bullish" if bar.close > bar.open else "bearish" if bar.close < bar.open else "doji"
    fields = (
        ("instrument", bar.instrument),
        ("venue", bar.venue),
        ("timeframe", bar.timeframe),
        ("bar_direction", direction),
        ("volume_type", bar.volume_type),
        ("ohlc", ",".join(format(value, ".12g") for value in
                          (bar.open, bar.high, bar.low, bar.close))),
        ("volume", format(bar.volume, ".12g")),
    )
    return tuple(
        SequenceToken(kind, value, bar.timestamp, bar.received_at,
                      position_start + index, bar.source_id)
        for index, (kind, value) in enumerate(fields)
    )


def tokenize_news_text(
    text: str,
    published_at: datetime,
    available_at: datetime,
    decision_time: datetime,
    source_id: str,
    position_start: int = 0,
) -> tuple[SequenceToken, ...]:
    """Create lexical news tokens only when publication and receipt precede cutoff."""
    _utc(published_at, "published_at")
    _utc(available_at, "available_at")
    _utc(decision_time, "decision_time")
    if not source_id.strip():
        raise ValueError("source_id is required for news provenance")
    if available_at < published_at:
        raise ValueError("available_at cannot precede published_at")
    if published_at > decision_time or available_at > decision_time:
        return ()
    lexemes = re.findall(r"[\w]+|[^\w\s]", text.casefold(), flags=re.UNICODE)
    return tuple(
        SequenceToken("news_lexeme", lexeme, published_at, available_at,
                      position_start + index, source_id)
        for index, lexeme in enumerate(lexemes)
    )


def tokenize_setup_candidate(
    candidate: object, decision_time: datetime, position_start: int = 0
) -> tuple[SequenceToken, ...]:
    """Tokenize an already-detected setup as evidence, never as an order."""
    _utc(decision_time, "decision_time")
    detected_at = getattr(candidate, "detected_at")
    _utc(detected_at, "candidate.detected_at")
    if detected_at > decision_time:
        return ()
    fields = (
        ("setup_type", str(getattr(candidate, "setup_type"))),
        ("setup_direction", str(getattr(candidate, "direction"))),
        ("setup_rule_version", str(getattr(candidate, "rule_version"))),
        ("setup_evidence_score", str(getattr(candidate, "evidence_score"))),
    )
    return tuple(
        SequenceToken(kind, value, detected_at, detected_at,
                      position_start + index, str(getattr(candidate, "setup_id", "")) or None)
        for index, (kind, value) in enumerate(fields)
    )


def build_causal_sequence(
    tokens: Iterable[SequenceToken], decision_time: datetime
) -> tuple[SequenceToken, ...]:
    """Drop unavailable/future tokens, order by event/availability, and re-index."""
    _utc(decision_time, "decision_time")
    eligible = [
        token for token in tokens
        if token.event_time <= decision_time and token.available_at <= decision_time
    ]
    eligible.sort(key=lambda token: (token.event_time, token.available_at, token.position))
    return tuple(replace(token, position=index) for index, token in enumerate(eligible))


def hash_embedding(token: SequenceToken, dimensions: int = 32, seed: int = 0) -> Vector:
    """Stable non-semantic hash vector; suitable for wiring tests, not model claims."""
    if dimensions < 1:
        raise ValueError("dimensions must be positive")
    if not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    payload = f"{seed}|{token.kind}|{token.value}".encode("utf-8")
    values: list[float] = []
    counter = 0
    while len(values) < dimensions:
        digest = blake2b(payload + counter.to_bytes(4, "big"),
                         digest_size=32, person=b"ictsmc-seq-v1").digest()
        values.extend((byte / 127.5) - 1.0 for byte in digest)
        counter += 1
    selected = values[:dimensions]
    norm = sqrt(sum(value * value for value in selected))
    if norm == 0:
        return tuple(0.0 for _ in selected)
    return tuple(value / norm for value in selected)


def positional_time_encoding(
    position: int,
    event_time: datetime,
    origin_time: datetime,
    dimensions: int,
    seconds_per_unit: float = 60.0,
) -> Vector:
    """Encode sequence position plus elapsed event time with sinusoidal channels."""
    _utc(event_time, "event_time")
    _utc(origin_time, "origin_time")
    if position < 0 or dimensions < 1:
        raise ValueError("position must be non-negative and dimensions positive")
    if event_time < origin_time:
        raise ValueError("event_time cannot precede origin_time")
    if not isfinite(seconds_per_unit) or seconds_per_unit <= 0:
        raise ValueError("seconds_per_unit must be positive and finite")
    elapsed_units = (event_time - origin_time).total_seconds() / seconds_per_unit
    offset = float(position) + elapsed_units
    output = []
    for index in range(dimensions):
        pair = index // 2
        angle = offset / (10000.0 ** (2.0 * pair / dimensions))
        output.append(sin(angle) if index % 2 == 0 else cos(angle))
    return tuple(output)


def project_qkv(
    vector: Sequence[float],
    query_weights: Sequence[Sequence[float]],
    key_weights: Sequence[Sequence[float]],
    value_weights: Sequence[Sequence[float]],
) -> QKV:
    """Apply caller-supplied linear projections; no weights are learned here."""
    x = _vector(vector, "input")
    matrices = (
        _matrix(query_weights, "query_weights"),
        _matrix(key_weights, "key_weights"),
        _matrix(value_weights, "value_weights"),
    )
    projected = []
    for matrix in matrices:
        if any(len(row) != len(x) for row in matrix):
            raise ValueError("projection matrix input width must match vector")
        projected.append(tuple(sum(a * b for a, b in zip(row, x)) for row in matrix))
    return QKV(*projected)


def _log_softmax(logits: Sequence[float], temperature: float = 1.0) -> Vector:
    """Center before dividing; preserve representable extreme log losses."""
    values = _vector(logits, "logits")
    if not isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be positive and finite")
    peak=max(values)
    scaled=[]
    for value in values:
        delta=value-peak
        # If subtraction overflowed, large temperatures can still make the
        # difference representable. A negative infinity is an exact limiting
        # zero-probability case, not a NaN or an invented finite loss.
        scaled.append(delta/temperature if isfinite(delta) else value/temperature-peak/temperature)
    log_z=log(fsum(exp(v) for v in scaled))
    return tuple(v-log_z for v in scaled)


def softmax(logits: Sequence[float], temperature: float = 1.0) -> Vector:
    """Stable categorical probabilities; temperature is not calibration."""
    logs=_log_softmax(logits,temperature)
    return tuple(exp(value) for value in logs)


def probability_entropy(probabilities: Sequence[float]) -> float:
    """Shannon entropy in nats of an explicitly valid categorical simplex."""
    values=_vector(probabilities,"probabilities")
    if any(p<0 or p>1 for p in values) or abs(fsum(values)-1)>1e-9:
        raise ValueError("invalid probability simplex")
    return max(0.,-fsum(p*log(p) for p in values if p>0))


def normalized_entropy(probabilities: Sequence[float]) -> float:
    values=tuple(probabilities)
    entropy=probability_entropy(values)
    return min(1.,entropy/log(len(values))) if len(values)>1 else 0.


def softmax_entropy(logits: Sequence[float], temperature: float = 1.0) -> dict:
    """Uncertainty diagnostic from explicit logits (not expected-return scores)."""
    p=softmax(logits,temperature)
    return dict(probabilities=p,entropy_nats=probability_entropy(p),
                normalized_entropy=normalized_entropy(p),maximum_probability=max(p),
                calibration_verified=False,execution_authorized=False)


def binary_entropy_summary(probabilities_positive) -> dict:
    """Mean binary predictive entropy for already materialized probabilities."""
    p=_vector(probabilities_positive,"positive class probabilities")
    values=[normalized_entropy((1-v,v)) for v in p]
    return dict(n=len(values),mean_normalized_entropy=fsum(values)/len(values),
                mean_entropy_nats=log(2)*fsum(values)/len(values),
                calibration_verified=False,execution_authorized=False)


def ensemble_entropy(probabilities) -> dict:
    """Equal-member mixture entropy and Jensen-Shannon disagreement diagnostic."""
    rows=tuple(tuple(row) for row in probabilities)
    if not rows or any(len(row)!=len(rows[0]) for row in rows):
        raise ValueError("aligned probability rows required")
    values=[normalized_entropy(row) for row in rows]
    p=tuple(fsum(column)/len(rows) for column in zip(*rows))
    mixture=normalized_entropy(p)
    individual=fsum(values)/len(rows)
    return dict(mean_distribution=p,mixture_normalized_entropy=mixture,
                mean_member_normalized_entropy=individual,
                normalized_js_disagreement=max(0.,min(1.,mixture-individual)),
                member_count=len(rows),calibration_verified=False,execution_authorized=False)


def scaled_dot_product_attention(
    query: Sequence[float],
    keys: Sequence[Sequence[float]],
    values: Sequence[Sequence[float]],
    key_times: Sequence[datetime],
    query_time: datetime,
    temperature: float = 1.0,
) -> AttentionResult:
    """Always-causal attention: keys after query_time receive exactly zero weight."""
    q = _vector(query, "query")
    k_rows = tuple(_vector(row, "keys") for row in keys)
    v_rows = tuple(_vector(row, "values") for row in values)
    _utc(query_time, "query_time")
    if not k_rows or len(k_rows) != len(v_rows) or len(k_rows) != len(key_times):
        raise ValueError("keys, values and key_times must have equal non-zero length")
    if any(len(row) != len(q) for row in k_rows):
        raise ValueError("query and key dimensions must match")
    value_width = len(v_rows[0])
    if any(len(row) != value_width for row in v_rows):
        raise ValueError("value dimensions must be consistent")
    if not isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be positive and finite")
    allowed = []
    scores = []
    for index, key_time in enumerate(key_times):
        _utc(key_time, f"key_times[{index}]")
        if key_time <= query_time:
            allowed.append(index)
            scores.append(sum(a * b for a, b in zip(q, k_rows[index])) /
                          (sqrt(len(q)) * temperature))
    if not allowed:
        raise ValueError("causal attention has no key available at query_time")
    valid_weights = softmax(scores)
    weights = [0.0] * len(k_rows)
    for index, weight in zip(allowed, valid_weights):
        weights[index] = weight
    context = tuple(
        sum(weights[row] * v_rows[row][column] for row in range(len(v_rows)))
        for column in range(value_width)
    )
    return AttentionResult(context, tuple(weights))


def multi_head_causal_attention(
    query_heads: Sequence[Sequence[float]],
    key_heads: Sequence[Sequence[Sequence[float]]],
    value_heads: Sequence[Sequence[Sequence[float]]],
    key_times: Sequence[datetime],
    query_time: datetime,
    temperature: float = 1.0,
) -> MultiHeadAttentionResult:
    """Run independent causal attention heads and concatenate their contexts."""
    if not query_heads or len(query_heads) != len(key_heads) or len(query_heads) != len(value_heads):
        raise ValueError("query, key and value head counts must match and be non-zero")
    results = tuple(
        scaled_dot_product_attention(query, keys, values, key_times, query_time, temperature)
        for query, keys, values in zip(query_heads, key_heads, value_heads)
    )
    context = tuple(value for result in results for value in result.context)
    return MultiHeadAttentionResult(context, tuple(result.weights for result in results))


def feed_forward(
    vector: Sequence[float],
    first_weights: Sequence[Sequence[float]],
    first_bias: Sequence[float],
    second_weights: Sequence[Sequence[float]],
    second_bias: Sequence[float],
) -> Vector:
    """Two-layer affine/ReLU/affine feed-forward transformation."""
    x = _vector(vector, "input")
    w1 = _matrix(first_weights, "first_weights")
    b1 = _vector(first_bias, "first_bias")
    w2 = _matrix(second_weights, "second_weights")
    b2 = _vector(second_bias, "second_bias")
    if len(w1) != len(b1) or any(len(row) != len(x) for row in w1):
        raise ValueError("first layer dimensions do not align")
    hidden = tuple(max(0.0, sum(a * b for a, b in zip(row, x)) + bias)
                   for row, bias in zip(w1, b1))
    if len(w2) != len(b2) or any(len(row) != len(hidden) for row in w2):
        raise ValueError("second layer dimensions do not align")
    return tuple(sum(a * b for a, b in zip(row, hidden)) + bias
                 for row, bias in zip(w2, b2))


def residual_add(left: Sequence[float], right: Sequence[float]) -> Vector:
    a, b = _vector(left, "left"), _vector(right, "right")
    if len(a) != len(b):
        raise ValueError("residual vectors must have equal dimensions")
    return tuple(x + y for x, y in zip(a, b))


def layer_norm(
    vector: Sequence[float],
    gamma: Sequence[float] | None = None,
    beta: Sequence[float] | None = None,
    epsilon: float = 1e-5,
) -> Vector:
    """Normalize one feature vector; caller may provide learned affine parameters."""
    x = _vector(vector, "input")
    if not isfinite(epsilon) or epsilon <= 0:
        raise ValueError("epsilon must be positive and finite")
    scale = _vector(gamma, "gamma") if gamma is not None else tuple(1.0 for _ in x)
    shift = _vector(beta, "beta") if beta is not None else tuple(0.0 for _ in x)
    if len(scale) != len(x) or len(shift) != len(x):
        raise ValueError("gamma and beta dimensions must match input")
    average = sum(x) / len(x)
    variance = sum((value - average) ** 2 for value in x) / len(x)
    return tuple(((value - average) / sqrt(variance + epsilon)) * g + b
                 for value, g, b in zip(x, scale, shift))


def next_state_distribution(
    state_labels: Sequence[str], logits: Sequence[float], temperature: float = 1.0
) -> tuple[tuple[str, float], ...]:
    """Map externally supplied logits to probabilities; this does not predict logits."""
    if len(state_labels) != len(logits) or not state_labels:
        raise ValueError("state labels and logits must have equal non-zero length")
    if any(not label.strip() for label in state_labels) or len(set(state_labels)) != len(state_labels):
        raise ValueError("state labels must be non-empty and unique")
    return tuple(zip(state_labels, softmax(logits, temperature)))


def cross_entropy_loss(
    logits: Sequence[float], target_index: int, temperature: float = 1.0
) -> float:
    logs = _log_softmax(logits, temperature)
    if type(target_index) is not int or not 0 <= target_index < len(logs):
        raise ValueError("target_index is outside logits")
    loss=-logs[target_index]
    if not isfinite(loss):
        raise ValueError("cross-entropy outside finite representation")
    return loss


def perplexity_from_cross_entropy(loss: float) -> float:
    if not isfinite(loss) or loss < 0:
        raise ValueError("cross-entropy loss must be finite and non-negative")
    try:
        return exp(loss)
    except OverflowError as exc:
        raise ValueError("loss is too large for finite perplexity") from exc


def sgd_weight_decay_step(
    parameters: Sequence[float],
    gradients: Sequence[float],
    learning_rate: float,
    weight_decay: float = 0.0,
) -> Vector:
    """One deterministic SGD/L2 update; not a complete training loop."""
    params, grads = _vector(parameters, "parameters"), _vector(gradients, "gradients")
    if len(params) != len(grads):
        raise ValueError("parameters and gradients must have equal length")
    if not isfinite(learning_rate) or learning_rate <= 0:
        raise ValueError("learning_rate must be positive and finite")
    if not isfinite(weight_decay) or weight_decay < 0:
        raise ValueError("weight_decay must be non-negative and finite")
    return tuple(parameter - learning_rate * (gradient + weight_decay * parameter)
                 for parameter, gradient in zip(params, grads))


def _normalise_probabilities(probabilities: Sequence[float]) -> Vector:
    values = _vector(probabilities, "probabilities")
    if any(value < 0 for value in values):
        raise ValueError("probabilities cannot be negative")
    total = sum(values)
    if total <= 0:
        raise ValueError("probabilities must have a positive sum")
    return tuple(value / total for value in values)


def top_k_filter(probabilities: Sequence[float], k: int) -> tuple[tuple[int, float], ...]:
    values = _normalise_probabilities(probabilities)
    if k < 1:
        raise ValueError("k must be at least one")
    selected = sorted(range(len(values)), key=lambda index: (-values[index], index))[:k]
    total = sum(values[index] for index in selected)
    return tuple((index, values[index] / total) for index in selected)


def top_p_filter(probabilities: Sequence[float], p: float) -> tuple[tuple[int, float], ...]:
    values = _normalise_probabilities(probabilities)
    if not isfinite(p) or not 0 < p <= 1:
        raise ValueError("p must be in (0, 1]")
    ordered = sorted(range(len(values)), key=lambda index: (-values[index], index))
    selected = []
    cumulative = 0.0
    for index in ordered:
        selected.append(index)
        cumulative += values[index]
        if cumulative >= p:
            break
    total = sum(values[index] for index in selected)
    return tuple((index, values[index] / total) for index in selected)


def brier_score(probabilities: Sequence[float], target_index: int) -> float:
    values = _normalise_probabilities(probabilities)
    if not 0 <= target_index < len(values):
        raise ValueError("target_index is outside probabilities")
    return sum((probability - (1.0 if index == target_index else 0.0)) ** 2
               for index, probability in enumerate(values))


def expected_calibration_error(
    probability_vectors: Sequence[Sequence[float]],
    target_indices: Sequence[int],
    bins: int = 10,
) -> float:
    """Top-label ECE; use a validation/calibration set, never the final test set."""
    if not probability_vectors or len(probability_vectors) != len(target_indices):
        raise ValueError("probability_vectors and target_indices must have equal non-zero length")
    if bins < 1:
        raise ValueError("bins must be positive")
    rows = []
    for probabilities, target in zip(probability_vectors, target_indices):
        values = _normalise_probabilities(probabilities)
        if not 0 <= target < len(values):
            raise ValueError("target index is outside probabilities")
        predicted = max(range(len(values)), key=lambda index: (values[index], -index))
        rows.append((max(values), float(predicted == target)))
    error = 0.0
    for bucket in range(bins):
        lower = bucket / bins
        upper = (bucket + 1) / bins
        members = [row for row in rows
                   if lower <= row[0] < upper or (bucket == bins - 1 and row[0] == 1.0)]
        if members:
            confidence = sum(row[0] for row in members) / len(members)
            accuracy = sum(row[1] for row in members) / len(members)
            error += (len(members) / len(rows)) * abs(accuracy - confidence)
    return error


class CausalKVCache:
    """Append-only single-stream cache; entries cannot be backdated or overwritten."""

    def __init__(self) -> None:
        self._keys: list[Vector] = []
        self._values: list[Vector] = []
        self._timestamps: list[datetime] = []
        self._key_width: int | None = None
        self._value_width: int | None = None

    def append(
        self, position: int, timestamp: datetime,
        key: Sequence[float], value: Sequence[float],
    ) -> None:
        _utc(timestamp, "timestamp")
        k, v = _vector(key, "key"), _vector(value, "value")
        if position != len(self._keys):
            raise ValueError("cache positions must be appended contiguously")
        if self._timestamps and timestamp < self._timestamps[-1]:
            raise ValueError("cache timestamps must be non-decreasing")
        if self._key_width is not None and len(k) != self._key_width:
            raise ValueError("key width cannot change within a cache")
        if self._value_width is not None and len(v) != self._value_width:
            raise ValueError("value width cannot change within a cache")
        self._key_width, self._value_width = len(k), len(v)
        self._keys.append(k)
        self._values.append(v)
        self._timestamps.append(timestamp)

    def read(self, query_time: datetime) -> KVCacheSnapshot:
        _utc(query_time, "query_time")
        indices = [index for index, timestamp in enumerate(self._timestamps)
                   if timestamp <= query_time]
        return KVCacheSnapshot(
            tuple(self._keys[index] for index in indices),
            tuple(self._values[index] for index in indices),
            tuple(self._timestamps[index] for index in indices),
            tuple(indices),
        )

    def clear(self) -> None:
        self._keys.clear()
        self._values.clear()
        self._timestamps.clear()
        self._key_width = self._value_width = None


def sample_time_before_embargo(sample: LabelWindow, boundary: datetime) -> bool:
    return sample.prediction_time < boundary and sample.label_end_time < boundary


def purged_walk_forward_split(
    samples: Sequence[LabelWindow],
    validation_start: datetime,
    test_start: datetime,
    test_end: datetime,
    embargo: timedelta = timedelta(0),
) -> TemporalFold:
    """Build one chronological train/validation/test fold with label purging.

    Samples whose label ends at or beyond the next boundary minus embargo are
    excluded. Call with later cutoffs to construct successive walk-forward folds.
    The final test block must be held untouched until model selection is complete.
    """
    _utc(validation_start, "validation_start")
    _utc(test_start, "test_start")
    _utc(test_end, "test_end")
    if not samples:
        raise ValueError("samples are required")
    if not validation_start < test_start < test_end:
        raise ValueError("require validation_start < test_start < test_end")
    if not isinstance(embargo, timedelta) or embargo < timedelta(0):
        raise ValueError("embargo must be a non-negative timedelta")
    if any(samples[i].prediction_time > samples[i + 1].prediction_time
           for i in range(len(samples) - 1)):
        raise ValueError("samples must be ordered by prediction_time")

    train_boundary = validation_start - embargo
    test_boundary = test_start - embargo
    train_candidates = [i for i, sample in enumerate(samples)
                        if sample.prediction_time < validation_start]
    train = [i for i in train_candidates
             if samples[i].label_end_time < train_boundary]
    train_set = set(train)
    purged_train = [i for i in train_candidates if i not in train_set]

    validation_candidates = [
        i for i, sample in enumerate(samples)
        if validation_start <= sample.prediction_time < test_start
    ]
    validation = [
        i for i in validation_candidates
        if sample_time_before_embargo(samples[i], test_boundary)
    ]
    validation_set = set(validation)
    purged_validation = [i for i in validation_candidates if i not in validation_set]

    test = [i for i, sample in enumerate(samples)
            if test_start <= sample.prediction_time < test_end]
    if not train or not validation or not test:
        raise ValueError("split must contain non-empty train, validation and test blocks")
    return TemporalFold(tuple(train), tuple(validation), tuple(test),
                        tuple(purged_train), tuple(purged_validation))
