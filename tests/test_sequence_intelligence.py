from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.sequence_intelligence import (
    CausalKVCache,
    LabelWindow,
    SEQUENCE_CONCEPTS,
    SequenceToken,
    brier_score,
    build_causal_sequence,
    cross_entropy_loss,
    expected_calibration_error,
    feed_forward,
    hash_embedding,
    layer_norm,
    multi_head_causal_attention,
    next_state_distribution,
    perplexity_from_cross_entropy,
    positional_time_encoding,
    project_qkv,
    purged_walk_forward_split,
    residual_add,
    scaled_dot_product_attention,
    sgd_weight_decay_step,
    softmax,
    tokenize_market_bar,
    tokenize_news_text,
    tokenize_setup_candidate,
    top_k_filter,
    top_p_filter,
)

UTC = timezone.utc
BASE = datetime(2025, 1, 1, tzinfo=UTC)


def make_bar(**overrides):
    values = dict(
        instrument="BTCUSDT", venue="BINANCE_FUTURES", timeframe="M5",
        timestamp=BASE, received_at=BASE + timedelta(seconds=1),
        open=100.0, high=102.0, low=99.0, close=101.0,
        volume=12.5, volume_type="exchange_traded", is_closed=True,
        source_id="fixture:bar-1",
    )
    values.update(overrides)
    return MarketBar(**values)


def token(value, position=0, at=BASE, available=None, kind="state"):
    return SequenceToken(kind, value, at, available or at, position, "fixture")


def test_concept_registry_covers_all_twenty_patterns_without_claiming_a_model():
    assert len(SEQUENCE_CONCEPTS) == 20
    assert [item.number for item in SEQUENCE_CONCEPTS] == list(range(1, 21))
    assert "no trained predictor" in SEQUENCE_CONCEPTS[11].implementation.lower()
    assert "deferred" in SEQUENCE_CONCEPTS[1].implementation.lower()


def test_market_bar_tokenization_is_closed_bar_and_receipt_time_safe():
    bar = make_bar()
    tokens = tokenize_market_bar(bar, BASE + timedelta(seconds=1))
    assert len(tokens) == 7
    assert {item.kind for item in tokens} >= {"instrument", "bar_direction", "ohlc", "volume"}
    assert all(item.available_at <= BASE + timedelta(seconds=1) for item in tokens)
    assert tokenize_market_bar(
        make_bar(received_at=BASE + timedelta(seconds=3)),
        BASE + timedelta(seconds=2),
    ) == ()
    with pytest.raises(ValueError):
        tokenize_market_bar(make_bar(is_closed=False), BASE + timedelta(seconds=1))


def test_news_tokenization_requires_publication_and_availability_before_cutoff():
    published = BASE
    available = BASE + timedelta(seconds=2)
    tokens = tokenize_news_text(
        "BTC rises sharply!", published, available,
        BASE + timedelta(seconds=2), "wire:001",
    )
    assert [item.value for item in tokens] == ["btc", "rises", "sharply", "!"]
    assert all(item.source_id == "wire:001" for item in tokens)
    assert tokenize_news_text(
        "future headline", published, available,
        BASE + timedelta(seconds=1), "wire:001",
    ) == ()
    with pytest.raises(ValueError):
        tokenize_news_text("bad", available, published, available, "wire:001")


def test_setup_candidate_tokenization_is_evidence_only_and_causal():
    candidate = SimpleNamespace(
        detected_at=BASE, setup_type="erl_sweep_reversal", direction="bullish",
        rule_version="deterministic-v1", evidence_score=75, setup_id="setup-1",
    )
    tokens = tokenize_setup_candidate(candidate, BASE)
    assert {item.kind for item in tokens} == {
        "setup_type", "setup_direction", "setup_rule_version", "setup_evidence_score"
    }
    assert tokenize_setup_candidate(candidate, BASE - timedelta(seconds=1)) == ()


def test_causal_sequence_filters_future_tokens_and_reindexes():
    later = token("later", 9, BASE + timedelta(minutes=2))
    earlier = token("earlier", 4, BASE)
    unavailable = token("unavailable", 1, BASE, BASE + timedelta(minutes=3))
    result = build_causal_sequence([later, unavailable, earlier], BASE + timedelta(minutes=1))
    assert [item.value for item in result] == ["earlier"]
    assert [item.position for item in result] == [0]


def test_hash_embedding_is_deterministic_normalized_and_seeded():
    item = token("bullish")
    first = hash_embedding(item, 16, 7)
    assert first == hash_embedding(item, 16, 7)
    assert first != hash_embedding(item, 16, 8)
    assert len(first) == 16
    assert sum(value * value for value in first) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        hash_embedding(item, 0)


def test_positional_time_encoding_is_deterministic_and_time_sensitive():
    first = positional_time_encoding(2, BASE + timedelta(minutes=5), BASE, 8)
    second = positional_time_encoding(2, BASE + timedelta(minutes=10), BASE, 8)
    assert len(first) == 8
    assert first != second
    assert first == positional_time_encoding(2, BASE + timedelta(minutes=5), BASE, 8)
    with pytest.raises(ValueError):
        positional_time_encoding(0, BASE - timedelta(seconds=1), BASE, 4)


def test_qkv_projection_validates_shapes():
    result = project_qkv(
        (1.0, 2.0),
        ((1.0, 0.0), (0.0, 1.0)),
        ((2.0, 0.0), (0.0, 2.0)),
        ((1.0, 1.0),),
    )
    assert result.query == (1.0, 2.0)
    assert result.key == (2.0, 4.0)
    assert result.value == (3.0,)
    with pytest.raises(ValueError):
        project_qkv((1.0, 2.0), ((1.0,),), ((1.0, 2.0),), ((1.0, 2.0),))


def test_scaled_dot_product_attention_masks_future_keys():
    query_time = BASE + timedelta(minutes=1)
    result = scaled_dot_product_attention(
        (1.0, 0.0),
        ((1.0, 0.0), (1.0, 0.0), (0.0, 1.0)),
        ((10.0, 0.0), (0.0, 10.0), (999.0, 999.0)),
        (BASE, query_time, query_time + timedelta(minutes=1)),
        query_time,
    )
    assert result.weights == pytest.approx((0.5, 0.5, 0.0))
    assert result.context == pytest.approx((5.0, 5.0))
    with pytest.raises(ValueError):
        scaled_dot_product_attention(
            (1.0,), ((1.0,),), ((1.0,),),
            (BASE + timedelta(days=1),), BASE,
        )


def test_multihead_attention_keeps_independent_contexts():
    result = multi_head_causal_attention(
        ((1.0, 0.0), (0.0, 1.0)),
        (
            ((1.0, 0.0), (0.0, 1.0)),
            ((1.0, 0.0), (0.0, 1.0)),
        ),
        (
            ((2.0,), (4.0,)),
            ((8.0,), (6.0,)),
        ),
        (BASE, BASE + timedelta(minutes=1)),
        BASE + timedelta(minutes=1),
    )
    assert len(result.context) == 2
    assert len(result.head_weights) == 2
    assert result.context[0] != result.context[1]


def test_feed_forward_residual_and_layer_norm_primitives():
    output = feed_forward(
        (1.0, -1.0),
        ((1.0, 0.0), (0.0, 1.0)),
        (0.0, 0.0),
        ((2.0, 1.0),),
        (0.5,),
    )
    assert output == pytest.approx((2.5,))
    assert residual_add((1.0, 2.0), (3.0, 4.0)) == (4.0, 6.0)
    normalized = layer_norm((1.0, 2.0, 3.0))
    assert sum(normalized) == pytest.approx(0.0, abs=1e-8)
    assert sum(value * value for value in normalized) == pytest.approx(3.0, rel=1e-4)
    with pytest.raises(ValueError):
        residual_add((1.0,), (1.0, 2.0))


def test_softmax_temperature_loss_and_perplexity_are_stable():
    probs = softmax((1000.0, 1001.0, 999.0), temperature=1.0)
    assert sum(probs) == pytest.approx(1.0)
    assert softmax((1.0, 2.0), temperature=0.5)[1] > softmax((1.0, 2.0), temperature=2.0)[1]
    loss = cross_entropy_loss((2.0, 0.0), 0)
    assert loss >= 0
    assert perplexity_from_cross_entropy(loss) >= 1.0
    with pytest.raises(ValueError):
        softmax((1.0, 2.0), temperature=0.0)


def test_next_state_distribution_is_only_a_logit_adapter():
    result = next_state_distribution(("range", "trend"), (0.0, 1.0))
    assert result[1][0] == "trend"
    assert sum(probability for _, probability in result) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        next_state_distribution(("range", "trend"), (1.0,))


def test_sgd_weight_decay_is_deterministic():
    updated = sgd_weight_decay_step((1.0, 2.0), (0.5, -0.5), 0.1, 0.01)
    assert updated == pytest.approx((0.949, 2.048))
    assert sgd_weight_decay_step((1.0,), (0.0,), 0.1, 0.1) == pytest.approx((0.99,))


def test_top_k_and_top_p_filtering_renormalize_candidates():
    top_k = top_k_filter((0.6, 0.3, 0.1), 2)
    assert [index for index, _ in top_k] == [0, 1]
    assert [probability for _, probability in top_k] == pytest.approx((2/3, 1/3))
    selected = top_p_filter((0.6, 0.3, 0.1), 0.7)
    assert [index for index, _ in selected] == [0, 1]
    assert sum(probability for _, probability in selected) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        top_p_filter((0.6, 0.4), 0.0)


def test_calibration_metrics_report_scores_not_calibrated_claims():
    assert brier_score((0.8, 0.2), 0) == pytest.approx(0.08)
    ece = expected_calibration_error(((0.8, 0.2), (0.3, 0.7)), (0, 1), bins=5)
    assert ece == pytest.approx(0.25)
    with pytest.raises(ValueError):
        expected_calibration_error((), ())


def test_kv_cache_is_append_only_and_timestamp_safe():
    cache = CausalKVCache()
    cache.append(0, BASE, (1.0, 2.0), (3.0,))
    cache.append(1, BASE + timedelta(minutes=1), (4.0, 5.0), (6.0,))
    assert cache.read(BASE).positions == (0,)
    assert cache.read(BASE + timedelta(minutes=1)).positions == (0, 1)
    with pytest.raises(ValueError):
        cache.append(3, BASE + timedelta(minutes=2), (7.0, 8.0), (9.0,))
    with pytest.raises(ValueError):
        cache.append(2, BASE - timedelta(minutes=1), (7.0, 8.0), (9.0,))
    cache.clear()
    assert cache.read(BASE).positions == ()


def test_purged_walk_forward_split_removes_overlapping_labels_and_embargo():
    samples = [
        LabelWindow(BASE + timedelta(days=i), BASE + timedelta(days=i + 1))
        for i in range(10)
    ]
    fold = purged_walk_forward_split(
        samples,
        BASE + timedelta(days=4),
        BASE + timedelta(days=8),
        BASE + timedelta(days=10),
        embargo=timedelta(days=1),
    )
    assert fold.train_indices == (0, 1)
    assert fold.purged_train_indices == (2, 3)
    assert fold.validation_indices == (4, 5)
    assert fold.purged_validation_indices == (6, 7)
    assert fold.test_indices == (8, 9)
    assert all(samples[i].label_end_time < BASE + timedelta(days=3)
               for i in fold.train_indices)
    assert all(samples[i].label_end_time < BASE + timedelta(days=7)
               for i in fold.validation_indices)


def test_temporal_split_rejects_invalid_boundaries_and_empty_blocks():
    samples = [LabelWindow(BASE + timedelta(days=i), BASE + timedelta(days=i))
               for i in range(3)]
    with pytest.raises(ValueError):
        purged_walk_forward_split(
            samples, BASE + timedelta(days=2), BASE + timedelta(days=1),
            BASE + timedelta(days=3),
        )
    with pytest.raises(ValueError):
        purged_walk_forward_split(
            samples, BASE + timedelta(days=1), BASE + timedelta(days=2),
            BASE + timedelta(days=3), embargo=timedelta(days=1),
        )


def test_extreme_temperature_softmax_and_uncapped_cross_entropy():
    from ict_smc_quant.sequence_intelligence import softmax_entropy
    import math
    p=softmax((1e308,-1e308),temperature=1e308)
    assert p[0]==pytest.approx(1/(1+math.exp(-2)))
    assert softmax((1e308,1e308),temperature=1e-300)==(.5,.5)
    assert softmax((1e308,-1e308),temperature=1e-300)==(1.,0.)
    assert cross_entropy_loss((1000.,-1000.),1)==pytest.approx(2000.)
    with pytest.raises(ValueError):cross_entropy_loss((1e308,-1e308),1,temperature=1e-300)
    with pytest.raises(ValueError):cross_entropy_loss((0.,1.),True)
    assert softmax_entropy((1000.,-1000.))["normalized_entropy"]==0


def test_probability_entropy_and_model_disagreement():
    from ict_smc_quant.sequence_intelligence import normalized_entropy, ensemble_entropy, binary_entropy_summary
    assert normalized_entropy((.5,.5))==pytest.approx(1)
    assert normalized_entropy((1,0))==0
    assert normalized_entropy((1,))==0
    assert ensemble_entropy(((1,0),(0,1)))["normalized_js_disagreement"]==pytest.approx(1)
    assert ensemble_entropy(((.5,.5),(.5,.5)))["normalized_js_disagreement"]==0
    assert binary_entropy_summary([.5,1.])["mean_normalized_entropy"]==pytest.approx(.5)
    for p in ((.4,.4),(-.1,1.1),(float("nan"),1)):
        with pytest.raises(ValueError):normalized_entropy(p)
