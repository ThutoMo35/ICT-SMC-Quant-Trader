# Milestone six — historical executable quote-path and protective-exit validation

Milestone five passed required GitHub workflows at
492d6fbdad35aeba278d281b687ec1eea0e21b34. The optional-media audit remains
failed and quarantined. No local Windows/MT5 host connected.

## Real observations, hypothetical execution

Predeclared two disjoint development dates (2024-03-11 and 2024-03-14), two
USD-M perpetuals (ETHUSDT/XRPUSDT), existing v1 scanner, 4-bar fixed horizon
and four exit/entry alternatives. Protocol hash before quote download:
611166d0261ba88e86f28777cda48d3e62f7dc259fa0aa75ee0d451ac400305c.

Dukascopy EURUSD request returned HTTP 503; the June 2024 and December 2026
Binance historical bookTicker probes returned 404. Do not invent FX spreads
or reconstruct bid/ask from OHLC. Earlier verified Binance archives were
available. Source: [Binance public data](https://github.com/binance/binance-public-data)
and exact eight checksum-verified archive paths in the JSON report.
All four matched official SHA-256 sidecars. Four matching M15 candle files
were also checksum verified and yielded 384 continuous bars within four
separate days. The source top-of-book events are exchange-send timestamps,
not observed client receipts. No cross-venue comparisons are claimed.

| Instrument/date UTC | Quote updates checked | Scanner conflict observations | Eligible episodes |
|---|---:|---:|---:|
| ETH Mar 11 | 13,182,055 | 5 | 9 |
| ETH Mar 14 | 14,732,110 | 4 | 9 |
| XRP Mar 11 | 9,297,560 | 2 | 8 |
| XRP Mar 14 | 8,049,175 | 10 | 9 |
| Total | 45,260,900 | 21 | 35 |

17,847,270 quote updates lay within the 35 non-overlapping planned trade
windows (across assets; not independent trades). Zero decreasing exchange
event times or malformed quote records observed. All episodes had entry/exit
coverage within 5 seconds and no in-window event gap over 5 seconds.

## Exact method

Actual archived best ask is used as buy entry and best bid as sell entry;
liquidation uses the opposite side. At most one directional episode every
fixed horizon (conflicting directions abstain). Entry is second-next bar
first available quote, ATR14 uses only the decision bar and preceding
closed bars. Stops are crossed using executable liquidation prices, not
filled at ideal stop prices. Target is capped at the known limit (touch is
not proof of queue fill). Break-even ratchets only after 1R and covers the
maximum 12-bp illustrative round-trip fee, and cannot undo a pre-existing
stop. The spread gate blocks if entry spread exceeds 10% of initial stop
distance. A missing or out-of-order path, or gap exceeding the explicit
5s research limit, invalidates a paired comparison. The existing scanner
and hard governor are unchanged.

The 0/6/12 bp scenarios in this test are **additional** fees/cost stresses
over measured bid/ask spread, not the previous M15 all-in 6/12 bp proxy.
No actual personalized commissions, funding, book-size/queue fill,
network latency, market impact, or broker execution proven. Stops may
gap; recorded quote is an optimistic executable-price proxy for small orders.

## Results — two development days, not a profitable-forward claim

Mean simple PnL per trade in bps at stated fee stress; win rate and profit
factor at 12 bps. R outcomes divide price PnL less stress by original stop
distance. No annualized Sharpe/Kelly sizing conclusions on such a small sample.

| Symbol/variant | N | 0 bps | 6 bps | 12 bps | Win% at 12 | PF at 12 | Mean net R at 12 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ETH timed reference (not a permissible unprotected strategy) | 18 | 16.23 | 10.23 | 4.23 | 44.4 | 1.237 | 0.047 |
| ETH fixed stop/TP | 18 | 9.67 | 3.67 | -2.33 | 44.4 | 0.903 | -0.043 |
| ETH cost break-even | 18 | 5.70 | -0.30 | -6.30 | 38.9 | 0.748 | -0.074 |
| ETH spread-gated fixed | 18 | 9.67 | 3.67 | -2.33 | 44.4 | 0.903 | -0.043 |
| XRP timed reference (not permissible) | 17 | -22.61 | -28.61 | -34.61 | 35.3 | 0.496 | -0.064 |
| XRP fixed stop/TP | 17 | -17.92 | -23.92 | -29.92 | 35.3 | 0.507 | -0.040 |
| XRP cost break-even | 17 | -28.34 | -34.34 | -40.34 | 29.4 | 0.335 | -0.151 |
| XRP spread-gated fixed | 17 | -17.92 | -23.92 | -29.92 | 35.3 | 0.507 | -0.040 |

Median entry spread 0.0252 bps ETH versus 1.4939 bps XRP at this venue
and sample. Neither spread gate removed a trade: it does not solve a
weak gross edge. Fixed stops reduced XRP's worst net 12-bp R from
-2.218 to -1.163 while ETH worst fixed-stop net R was -1.314.
Fees and price gaps can exceed initial stop R; independent risk reservation
must reserve stressed cost and gap budgets, not merely nominal stop distance.
Break-even did not improve this sample. Do not disable protective stops
to chase the unprotected ETH reference. Prioritize net-edge selection and
test the fixed protection vs later ratchet on new development data, then
freeze one candidate before independent evaluation. No policy promotion.

## Validation and reproduction

Added quote-path replay in the research subsystem and reproducible archive
runner using the existing scanner and historical parser. Four regression
tests cover adverse stop gaps, limit target price, post-arm break-even,
buy/sell side, same-ms ordering, reversed/missing quotes and spread rejection.
555 full regression tests passed; compile and dependency consistency passed.
New exact-head CI must still complete. No live or demo account order placed.

Download the exact checked archive files and their CHECKSUM sidecars from
the JSON companion. Run `python scripts/historical_quote_exit_validation.py
ARCHIVE_FOLDER OUTPUT.json` with the existing ML and financial-agents extras.
Inputs are large, no raw prices or archive bytes committed. The quote replay
has no broker route and does not confer execution or capital-sizing authority.
