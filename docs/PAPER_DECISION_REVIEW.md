# Paper decision review

The unified runtime uses the frozen ICT/SMC scanner, trusted numeric forecasts and the existing
account risk book. It has no live execution path. A local review can explain an already completed
decision. It has no order tools. No API keys, hosted AI service, embeddings service or downloads are
required for review.

## Reading a decision

```python
from ict_smc_quant.paper_review import explain_decision

result = runtime.cycle(adapter, bars, now=now, forecast=forecast, rates=[],
                       proposal=proposal, target=target, horizon_bars=4,
                       version="my-paper-model-v1")
review = explain_decision(result)
print(result["trace"]["reason"], review["facts"]["decision"])
print(review["facts"].get("history"))
```

`bars` must contain a chronological series of closed M15 `MarketBar` values. Both close time and
receipt time must be available by the UTC decision. An invalid input raises before a decision is
recorded. A missing interval is a completed safety decision. Resume with a contiguous window at
a later decision time. The runtime does not infer session calendars or manufacture missing bars.

The trace identifies the bar, regime, scanner evidence IDs when scanned, model count and terminal
reason. `paper_pending` means that the risk book reserved a hypothetical limit order for at most
one minute. A later eligible bid/ask quote is still required. Every returned decision has
`execution_authorized=False`. Serialise decisions and quotes for a runtime. The book remains
responsible for reserve and fill checks across instruments.

## Updating numeric forecast adapters

A trusted local callback receives `(tuple_of_closed_bars, now)`. Return one to eight distinct
`ModelEstimate` records. Each must include a `ForecastScope` describing the terms the model
actually evaluated. The default horizon is one M15 bar. Pass the same explicit horizon to
`cycle` for other horizons. This is a prediction horizon, separate from the pending order expiry
and the protective exits.

```python
from ict_smc_quant.internal_intelligence import ForecastScope, ModelEstimate

scope = ForecastScope(proposal.side, proposal.entry, proposal.stop, target, horizon_bars=4)

def forecast(closed_bars, now):
    prediction = local_model.estimate(closed_bars, scope, as_of=now)
    return [ModelEstimate(
        model_id=prediction.model_id, instrument=prediction.instrument,
        venue=prediction.venue, available_at=prediction.available_at,
        trained_through=prediction.trained_through, gross_bps=prediction.gross_bps,
        uncertainty_bps=prediction.uncertainty_bps, version=prediction.version,
        scope=prediction.scope,
    )]
```

`local_model` stands for the operator's numeric adapter. Gross basis points are relative to the
proposed side. A positive SELL estimate means a forecast gain on a short. Keep the model's own
scope and timestamps. A generic upward price prediction cannot be reused as an expected short gain.
The runtime requires the same instrument, venue, side, entry, stop, target and horizon. Issuance
must follow training and be no earlier than the latest bar close and latest input receipt.
Unscoped estimates remain usable in standalone research. One missing, malformed, duplicate,
unavailable or mismatched member makes the paper ensemble abstain. Callback exceptions produce
a fixed reason code. Operators must separately verify dataset origin, model identity and calibration.

## Evidence and guardrails

- Scoped historical memory uses settled outcomes only. Each bucket matches instrument, venue,
  timeframe, runtime version, side, horizon, setup type and entry regime. Change the runtime version
  when the model ensemble, contract, sizing or cost policy changes. The runtime uses one account.
- From up to 128 recent cases, retrieve the 30 closest by Euclidean distance on trailing efficiency,
  normalized opening gap and normalized closing move. Prefer recent cases on ties. A resolution
  at or after the query time is excluded. The response cites observation IDs. With fewer than
  30 matches the mean is withheld. These thresholds bound the diagnostic and imply no statistical
  significance. Paper returns are measured relative to account equity at submission.
- Memory, pending orders and duplicate tracking are in-process. No restart recovery is implied.
  Memory and optional directional diagnostics never change risk limits or approve a setup.
- `explain_decision(result, model=local_selector)` optionally uses the existing orchestrator.
  The selector receives only rendered facts and a fixed query. It may return exactly
  `{"focus": "market"}` or another supplied fact ID. Every fact and its source fields remain
  visible. Unknown IDs, extra fields, arbitrary prose or exceptions fall back to the local review.
  The two calls cover retrieval and selection. The two-second budget is checked cooperatively.
  Use trusted callbacks with their own timeouts. Run optional explanations off the quote path.
- Stale data, missing intervals, warmup, unresolved volatility, a crash proxy, a gap or a jump
  withdraw pending entries for that runtime. Existing positions retain their protective exits.
  Expired reservations are released at the next quote or decision. At the breakeven trigger the
  simulator tightens to entry plus the explicit round-trip fee per unit for BUY, minus for SELL,
  once the executable mark permits it. Until then it retains gross protection. Gaps through the
  stop settle at the next executable mark. A stop cannot guarantee recovery of the fee or principal.

## Run offline checks

```bash
python -m pip install -e ".[test,parquet]"
python -m pytest -q
python scripts/synthetic_execution_replay.py
python scripts/synthetic_stress_replay.py
python scripts/evaluate_setup_memory.py --check-runtime --cost-bps 6 /path/to/EURUSDM15.csv
```

The last command accepts one or more private `SYMBOLM15.csv` files. Each headerless row contains
date (YYYY-MM-DD), time (HH:MM), open, high, low, close and two ignored fields. Files may be
ascending or descending. The relative file clock is used only for sequencing. UTC tagging makes
interval arithmetic reproducible without asserting a broker time zone. Volume remains unknown.

This screen freezes the case index at the first 80% of each series, excludes labels crossing the
split and measures the remaining 20%. New segments require 22 contiguous bars. On bars with
one unambiguous scanner direction it blocks shocks, applies the same setup ID tie break as the
runtime and scores the next open to the fourth close. It subtracts the configured round-trip
cost in basis points once. Labels never overlap within a series. The output shows all holdout
observations, observations with 30 matches, the subset whose neighbors had positive mean after
costs and results by regime. `blocked_setups` counts pre-entry shock exclusions across both periods.
This tests historical directional price moves. It cannot validate limit fills, bid/ask spreads,
liquidity, funding, position sizing, account risk or TP/SL sequencing.

`--check-runtime` also runs up to 30 evenly spaced unambiguous scanner windows per file from
the holdout. Each has 45 bars and an isolated paper account in quote currency. A neutral random
walk and historical mean are negative controls. The neutral member prevents positive consensus.
A reservation, order event or unexpected decision reason fails the check. The separate synthetic
tests exercise positive and negative fills, protective exits and a 30-run reproducibility check.
