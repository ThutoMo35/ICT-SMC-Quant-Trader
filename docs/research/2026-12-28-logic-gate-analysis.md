# Existing-system dependency and Boolean gate evaluation

**No execution changes.** Hard risk continues to require all mandatory
independent checks; logic combinations are only offline strategy evidence
reviews. Unknown evidence stays unknown under NOT and XOR; AND/OR use
three-valued truth tables. Explicitly separate the following relationships:

| System components | Relationship | Appropriate treatment |
|---|---|---|
| Model registry base classifiers -> OOF meta | Computational dependency | Fit separately; meta consumes purged OOF outputs only |
| Scanner BOS/IRL/ERL -> candidate | Direction and event evidence | Reject conflicts, do not count labels as independent votes |
| Valid FVG -> displacement + structure break -> OB | Structural prerequisite | Same price series, OB and its confirming FVG not independent alpha |
| Confirmed swing + structural bias + valid zone -> PD | Dependent confluence | Both prerequisites needed; neutral/missing range abstains |
| PD + retracement interval -> OTE | Strict subset | OTE implies PD; PD OR OTE is redundant |
| EMA trend and MACD | Separately calculated, shared-price dependence | Compare solo, AND, OR and overlap; do not claim independence |
| Calendar, quote freshness, source validation | Independent evidence domains, still scope-bound | Separate mandatory validation where configured; missing not clear |
| Hard risk, broker account/position reconciliation, authorization | Mandatory independent controls | All explicit AND; never NOT/OR/XOR; actual governor remains sole authority |

## Actual matched limit-entry comparison

Frozen protocol before download. Verified 12 actual Binance USD-M ETHUSDT
monthly archive ZIPs: 17,376 M15 bars and 543 funding observations January–
June 2021. Existing scanner, entry_context zones, structure and PD/OTE,
EMA and MACD. Causal 128-bar prefix, one prior-confirmed valid zone per
opportunity; unfilled midpoint entry and original-zone stop + ATR buffer,
second-next-open limit activation, up to four bars to fill, 2R, stop-first,
no target on fill bar, eight-bar maximum. Same nonoverlapping baseline
episodes for all policies including abstentions. This is modeled OHLC fill
and cost/funding stress, NOT actual broker fills or bid/ask.

4737 nonconflicting scanner opportunities, 1153 unique valid limit proposals,
799 expired, 354 modeled fills. 119 entry-bar stops + 20 adverse gap stops =
39.3% of fills; 103 targets, 106 later stops, 6 time exits. No gate passed
15 predeclared screens. **July–December holdout not retrieved**; no evidence
for promotion and no threshold changes based on evaluated history.

20bp round-trip + adverse actual funding, closed risk-capped equity proxy:

| Policy | Fills | Return | Profit factor |
|---|---:|---:|---:|
| Zone-only baseline | 354 | -58.24% | .412 |
| OB only | 84 | -14.77% | .538 |
| FVG only | 270 | -51.01% | .374 |
| PD | 30 | -10.76% | .202 |
| OTE | 13 | -5.85% | .086 |
| EMA | 164 | -29.88% | .469 |
| MACD | 270 | -48.06% | .415 |
| PD AND EMA | 13 | -3.74% | .301 |
| PD OR EMA | 181 | -34.99% | .431 |
| PD XOR EMA | 165 | -30.76% | .457 |
| PD AND NOT EMA | 17 | -7.30% | .141 |
| OTE AND MACD | 9 | -4.52% | 0 |
| PD OR OTE | 30 | -10.76% | .202 |
| EMA AND MACD | 126 | -23.67% | .468 |
| EMA OR MACD | 308 | -52.28% | .422 |

PD OR OTE is **identical on every opportunity**, empirically corroborating
the logical dependency (13 OTE all within 30 PD, 5 unknown). OB and FVG
chosen zone types are mutually exclusive but their underlying formation
rules are related. EMA/MACD both pass 126; either passes 308; known Jaccard
overlap .409. PD/EMA both pass 13, known Jaccard .073; five unavailable PD
observations are not silently negative or positive. Smaller losses from
a strict gate mostly reflect abstention and are not profit evidence.

## Diagnose the actual weakness

Zone baseline already lost **19.23% gross before costs**, gross PF .795.
Median initial stop risk 42.03bp; 20bp friction represents median 0.476R;
27 proposals with modeled fills had stop risk below 20bp. Baseline net
returns also negative at 6bp (-34.61%) and 12bp (-46.04%). At 20bp,
win rate 29.66%, maximum closed drawdown 59.61%, Sharpe -11.086,
Sortino -10.237, Calmar -1.397, raw Kelly -.424. So neither simply
adding gates nor assuming cheaper fills fixes the structural entry issue.

Next: abandon this unqualified variant for activation, investigate
limit-entry fill/stop ambiguity using actual bid/ask and order lifecycle,
and enforce economic hurdle before considering any new independent
candidate. Do not tune the rejected PD/OTE holdout or loosen risk controls.
