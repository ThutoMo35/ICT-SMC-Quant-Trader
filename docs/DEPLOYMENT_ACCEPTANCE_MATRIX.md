# Deployment acceptance and milestone progression

ICT-SMC Brain is an adaptive trading and financial intelligence system. Its
research subsystem supports decision-making and validation. This matrix is the
deployment acceptance contract, not an authorization to place orders. **No
live execution is permitted.** Installation for read-only diagnostics, broker
demo commissioning, and any separately authorized live launch are distinct.

## Evidence standard

Every gate must retain the exact candidate Git SHA, environment and dependency
versions, test or run identifier, timestamp, acceptance threshold, and actual
result. A missing, stale, simulated-only, or unrelated receipt does not pass a
gate that requires real integration. No gate can be overridden by the strategy,
HCIDM, LLMs, model scores or UI. Do not promote an unproven strategy.

| Stage | Required evidence and exit condition | Current evidence/gap | Next work |
|---|---|---|---|
| 1. Reproducible build/install | Full regression, compile, dependency consistency, signed/versioned build, Windows installer/upgrade/offline/rollback and owned process cleanup. Exact candidate CI green. | Prior Windows installer and APEX CI passed; exact new candidate recheck needed. Local PC not connected. | Run full suite and CI; exercise actual Windows clean install and upgrade. |
| 2. UI/backend coherence | All 19 existing control panels reach real backend tasks with correct state, errors and persistence; keyboard/mobile, disconnect and restart exercised. | Prior full browser click-through passed. New read-only reconciliation control needs exact-head browser CI. | Run build and Chromium test; test real local connection view. |
| 3. Market data & provenance | Exact venue/symbol, bid/ask and session calendar, UTC/DST, independent source corroboration, time alignment, no forward leakage, documented missingness. | Historical cross-provider and footprint receipts available; no authenticated current dual-feed/calendar execution route. | Cross-check real broker tick/quote receipts and news calendar; verify cost and contract metadata. |
| 4. Hard governor & durable broker reconciliation | Immutable account/order/deal receipts, exact demo identity, freshness/atomicity limits, daily baseline and peak from verified history, currency/margin/exposure, fixed risk, anti-martingale, reservations, idempotency and kill-switch; prove fail closed on missing and contradictory data. | Simulator governor passed. New read-only broker inventory ledger and fixture lifecycle prove persistence/order of transitions. Actual broker risk reservations, authoritative account baselines and real terminal checks remain blocked. | Implement broker-backed risk calculations, durable reservations and safe restore. Never route using the simulator gate. |
| 5. Demo lifecycle commissioning | Demo mode verified before any check and before every broker operation; exact symbol/contract, protective SL/TP, broker check, fill/reject/partial/timeout, restarts and reconciliation; no blind retry. Real demo exact-account evidence required. | Fixture transition journal and read-only reconciliation implemented; no order submission endpoint. Not demo commissioned. | Connect user Windows MT5, complete independent broker governor, broker order-check and lifecycle integration tests, then authorize only safe demo-intent tests. |
| 6. Security and operational resilience | Authorized local threat review, same-origin and credential isolation, secret/dependency scan, tamper and failure tests, storage backup and recovery, monitoring; no unresolved critical/high dependency issues in activation bundle. | Origin and fail-closed tests passed previously. Optional media audit unresolved and quarantined; full security review and rollback drills pending. | Re-run exact dependency scan; conduct authorized local negative and recovery tests. |
| 7. Strategy/model efficacy | Locked evaluation protocol, causal features, out-of-sample net expectancy after realistic costs, trade count sufficient for uncertainty, calibration versus simple baselines, multiple-testing and regime checks, risk metrics within predefined bounds. | Existing scanner's six-bps profit factor 0.703 and negative Kelly failed; session-matrix candidates did not pass threshold. | Diagnose failure; test cost-aware changes on development folds, then independent untouched holdout. Never promote based on win rate alone. |
| 8. Prospective paper/demo evidence | Time-stamped real observations, abstentions and orders distinguished; all broker fills independently reconciled, no unapproved risk, slippage/spread and drawdown within predeclared limits over sufficient representative samples. | Ten-weekday read-only prospective paper observation scheduled; actual demo fills absent. | Run forward observation, then real demo after stages 1–6 and appropriate strategy approval. |
| 9. Release approval | Review exact gate receipts, backup, signed installation/rollback, operator controls and monitoring. All required demo gates passed for demo release; live requires a separate independently reviewed scope and explicit authorization. | BLOCKED. No certificate, no live routing. | Report documented blockers until independently verified, then request applicable release approval. |

## Test order and advancement

1. **Focused red/green:** write failing state-boundary and fault-injection tests,
   fix the smallest cause, run targeted tests.
2. **Full regression:** run `python -m compileall -q src tests`,
   `python -m pytest -q`, `python -m pip check`. Run dependency audit of the
   actual activation package, and preserve optional-media quarantine.
3. **Frontend:** install pinned dependencies, build production Next.js, test
   against the real loopback backend with the existing Playwright suite. An
   API success alone does not prove a control works.
4. **CI:** require current commit's Windows installer, APEX Windows browser
   integration and research-engine CI. Record optional-media check separately.
5. **Broker and risk:** only a verified local demo terminal may enter real
   commissioning. A fixture or order-check reply is not a broker fill. All
   missing-account, unknown-mode, ambiguous or stale receipts abstain.
6. **Strategy and forward validation:** no test rerun or optimization on an
   untouched holdout until design is frozen; record each strategy's time/pair,
   session, fees, slippage and sample counts. Candidate promotion requires
   independent evidence, not model confidence.

## Next milestone

Complete the durable broker-backed risk governor, including verified day/peak
equity and margin/exposure, atomic local reservations with recovery, no
martingale and a safe demo-only broker check interface. Actual broker inventory
receipts are now stored in the existing local SQLite telemetry database, but the
risk reconciliation flag deliberately remains false until these conditions are
met. The lifecycle journal operates in a fixture namespace only and cannot
dispatch orders. No local/remote terminal order-send route is introduced.

### Reproducible local verification commands

```text
python -m pytest -q tests/test_demo_ledger.py tests/test_demo_readiness.py tests/test_broker_manager.py
python -m compileall -q src tests
python -m pytest -q
python -m pip check
npm --prefix frontend ci
npm --prefix frontend run build
```

Then use the existing CI Playwright fixture and GitHub workflow checks. Actual
Windows installation, broker identity, read-only inventory and any later demo
orders must be independently confirmed on the local MT5 host. Do not invent
results for a machine, market or broker session that is not connected.

## Local test evidence — 2026-12-28

| Check | Result |
|---|---|
| Python compile | PASS |
| Full suite | PASS: 485 tests, one unrelated pytest plugin deprecation |
| Dependency consistency | PASS: no broken requirements |
| Frontend production build | PASS: compile and type checks |
| Chromium actual loopback integration | PASS: all 19 cockpits, exact job receipts, keyboard/mobile, missing MT5 input handling, disconnected demo reconciliation disabled, outage and unsigned update gates |
| Broker ledger boundary/fault cases | PASS: scope changes, absent vs empty broker collections, duplicate tickets, non-finite data, torn inventory, stale/future receipts, new-session invalidation, concurrent fixture transitions, partial fill/close accounting and no blind retry |
| Frontend production dependency audit | PASS: zero reported advisories in npm lock audit |
| Local Python dependency audit | 35 audited installed virtualenv-path dependencies, zero reported advisories; project package itself skipped as unpublished; inherited system-site dependencies not included. Exact Windows activation-package security audit still required. |
| MT5 historical input audit | BLOCKED: no local snapshot manifests. Browser correctly reports failure, not a historical-data success. |
| Real demo-account inventory/actual broker execution | BLOCKED: no connected Windows MT5 terminal; only deterministic fixture tests performed. |
| Exact-head GitHub workflows | Pending push and run for this candidate; previous exact head passed Windows installer, APEX and research CI. Optional media audit is separately quarantined. |

The actual historical scanner task in the browser run used 1,076 hypothetical
BTCUSDT trades. At 6 bps, win rate 38.85%, profit factor 0.7033, compounded
closed-trade unit-notional proxy -52.45%, maximum closed-trade drawdown 53.65%,
annualized Sharpe -8.45, Sortino -8.60, Calmar -1.82, raw Kelly -16.39% and
capped Kelly zero. These are not account returns or a profitability certificate.
The optimizer task returned zero qualified session cells; all promotion gates
remained blocked. No actual orders were placed. Strategy and demo deployment
gates therefore remain blocked even though the software tests passed.

## Milestone two — risk reservation and read-only valuation

The previous exact candidate ddd8f91f passed all three required GitHub
workflows; the optional-media audit remains failed and quarantined.
See [milestone two evidence](DEMO_RISK_RESERVATION_MILESTONE.md). Persistent
fixture risk reservations now reuse the existing independent governor, and
read-only valuation uses the exact paired demo MT5 account and broker
estimators. Neither grants real broker authorization. Gate 4 remains only
partially complete: a live terminal, authoritative risk baseline, cost/gap
valuation and actual broker-bound durable reservations are still required.

## Milestone three — account-wide broker risk evidence

Exact previous candidate 78914a15 passed all three required CI workflows;
optional media remains isolated after audit failure. The new
[broker-account risk reconciliation milestone](BROKER_ACCOUNT_RISK_RECONCILIATION_MILESTONE.md)
adds aggregate read-only position/pending risk and margin, broker-deal
classification, observed policy-day baseline and drawdown diagnostics,
account-scoped immutable receipts and a working risk cockpit control. Stage
4 is still **partially complete**: a real demo terminal, independently
verified historical risk baselines, complete fee/cash-flow and cost/gap
coverage, and actual broker-bound atomic reservations are mandatory.
Stage 5 real demo lifecycle and Stage 8 forward profitability remain blocked.

## Milestone four — evidence-bound risk decision

Prior exact candidate f6d7b53 passed all three required workflows; optional
media remains quarantined. The new
[evidence-bound risk gate](EVIDENCE_BOUND_RISK_GATE_MILESTONE.md) verifies the
exact linked account, inventory, quote, contract and candidate valuations and
records an immutable blocked decision. Existing hard-policy ceilings are used
for gross diagnostic comparisons. Stage 4 is still partial: authoritative
history, actual cost and gap valuation and true broker-bound durable
reservations are not proven; no broker order check/send is introduced.

## Engineering milestone checkpoint — 2026-12-28

This is a sequential **work-package** tracker, not a production acceptance
percentage. Several acceptance gates above require the actual local terminal.

| Work package | Evidence | Status |
|---|---|---|
| 1. Demo inventory and lifecycle reconciliation | Durable fixture ledger, read-only inventory | Engineering complete; real account unverified |
| 2. Durable fixture reservations and broker risk preview | Idempotent reservation fixture and broker-calculated read-only estimates | Engineering complete; real reservations not authorized |
| 3. Broker-account risk reconciliation | Scope-bound inventory, position and deal valuation receipts | Engineering complete; real account baselines pending |
| 4. Evidence-bound candidate risk | Independent read-only combined eligibility, no execution authorization | Engineering complete; broker-backed persistent reservation/lifecycle incomplete |
| 5. Independent strategy replication | 52,992 actual bars, 1,802 cells, zero qualified | Testing complete; efficacy failed |
| 6. Historical quote-path protection | 45.26 million quotes, 35 episodes; no profitable protected candidate | Testing complete; actual broker execution unverified |
| 7. Protected, cost/funding-aware strategy improvement | 30,696 H1 bars, 3,837 funding events; one locked candidate failed held-out evaluation | In progress: profitability gate failed |
| 8. Actual MT5 demo commissioning and prospective performance | Read-only forecasts scheduled; local terminal unavailable | Blocked on real integration and evidence |
| 9. Final operational/security deployment review | Required software CI green; optional media quarantined | Pending actual install, operational and real broker/forward acceptance |

No live or real-funds orders, no strategy or model promotion. Nine work
packages are not interchangeable with nine acceptance gates. No software
test or historical replay certifies profitability or deployment readiness.

## 2026-12-28 update — commissioning and operational validation

Previous exact logic-gate revision passed all three required workflows.
Additional engineering: separate check-only MT5 broker contract and
persistent bound receipts, no dispatch; offline SQLite state
backup/staged-recovery drill, no active data overwrites; explicit CDaR and
10,000-trial-per-method risk stress, actual historical closure proxy, no
strategy tuning. See DEMO_ORDER_CHECK_COMMISSIONING.md,
LOCAL_STATE_RECOVERY.md and research/2026-12-28-stage3-drawdown-stress.md.

These are submilestones, not proof of actual Windows demo or release.
Six prior engineering work packages delivered; strategy efficacy remained
negative, check-only interface awaits genuine broker account and result,
actual demo lifecycle/forward performance absent, operational sign-off
requires genuine local Windows restore/rollback, signed release and
verified risk and dependency/security controls. No real/live execution.

Scoped cloud dependency check: fresh isolated Linux core+broker installation,
12 pinned third-party packages (excluding unpublished project), pip-audit
reported zero known vulnerabilities. Production npm audit reported zero
known advisories. This does not cover the actual Windows MT5 runtime,
full ML/financial extras, optional media, OS/terminal or penetration test.
Separate Windows optional-media audit still fails; quarantine preserved.
The offline recovery drill also preserves a check-only receipt and confirms
it becomes stale after restore. New test suite: 660 core tests passed,
4 optional CPU-Torch tests skipped, one further new recovery receipt test
plus targeted post-suite checks passed; compile and dependency check.
Production Next build and real Chromium 19 cockpit checks plus browser
to backend to fake MT5 check-only roundtrip passed. Exact new CI pending.

## 2026-12-29 native diagnostic and release audit

The exact previous candidate 7bad069 passed all three required hosted CI workflows. The owner installed the D-drive package and reproduced credential-free IPC timeout on Python 3.10 and 3.13; the authentic MT5 local MCP endpoint returned HTTP 401 twice despite correct port ownership. Community sign-in was reported. A native MQL5 one-shot file diagnostic now exists, but its compile and exact demo runtime on the owner's PC must be verified. See [native probe instructions](MT5_NATIVE_FILE_PROBE.md). This evidence is never an order or reservation receipt.

The [exact-head operational audit](research/2026-12-29-wp9-release-audit.md) found that actual Windows frontend build dependencies lacked an activation audit gate; the installer now audits the installed dependency graph before frontend build and activation. The previous exact frontend lock audit had no reported advisories. Actual signed release, owner Windows recovery/ACLs, media quarantine, broker lifecycle and profitable forward evidence remain unresolved. No release approval or order routing.

Work package 7 additionally tested the predeclared [EURUSD London H1 ORB](research/2026-12-29-london-orb-locked.md) on 18,438 actual historical OHLC bars. Locked 127 trades were negative even before costs; after 2bp expectancy -2.823bp, PF 0.671, Kelly negative, bootstrap interval includes zero. No new candidate qualifies. Historical test completed; profitability acceptance remains failed.

## Native demo risk milestone update

The owner installed package 0.2.1 and compiled the one-shot native MQL5 observation on actual Windows MT5 build 6416: zero errors/warnings. The actual owner-supplied local response reported exact demo match and XAUUSD tick, one existing position, zero pending orders, quote freshness unverified, local-file-unattested, no order authority. The system did not place any position. The independent [native risk probe](MT5_NATIVE_RISK_PROBE.md) now estimates account-wide gross remaining and entry-stop loss via native OrderCalcProfit for existing positions and supported pending orders, and reconciles counts and broker-day deal summaries. Missing stops or invalid inputs do not create zero-risk totals. Its own native compilation/runtime still needs proof. No authoritative baseline, verified cost/gap model, broker-bound reservation, or execution authority has been established. The strategy/forward and release gates remain blocked.

## Native check-only commissioning

Actual owner risk native receipt 0.2.2: compiler 0 errors/warnings; exact demo scope, one protected pre-existing USDCAD position, no pending orders, no unknown or missing stop estimates, account-currency gross remaining stop risk 0.537% equity. Broker-server-day history is advisory; replay correctly rejected. Exact required Windows/APEX/research workflows passed. The [native check probe](MT5_NATIVE_CHECK_PROBE.md) uses the same local inventory primitives, canonical gross policy limits and native OrderCheck only, not an order-send route. Actual native compile and check/block results are still pending. Local native files are unattested, no verified policy-day baseline or durable broker risk authorization. Candidate strategy and prospective performance still unqualified.

## Adaptive exposure and AutoLot

At the owner's explicit direction, the active native check-only route now replaces the fixed 1x diagnostic gross ceiling with measured per-symbol adverse-move exposure, actual broker stop/margin values and account-conditioned lot ceilings. See [adaptive exposure policy](ADAPTIVE_EXPOSURE.md). The original fixture/legacy Python evidence remains reproducible and does not become a runtime trading route. Adaptive native compilation and actual measurements still need owner verification. No hard stop-loss/daily-loss/drawdown controls changed; strategy execution lots stay zero while unqualified.

The adaptive source compiled on the actual owner terminal with zero errors and warnings. Manual chart invocation caused missing or expired results; an earlier run logged blocked_changed_before_check. The [native diagnostic service](MT5_NATIVE_ADAPTIVE_SERVICE.md) automates challenge handling after one local start; it refreshes a changed preflight at most three times before a native check, never after a called check. Native service compilation and actual owner response remain pending, no order authority.

## Native service preflight and exit evidence

The owner subsequently reported an actual demo-scoped background service
heartbeat and successful native broker preflight after a pre-existing
position was closed by the owner. The native OrderCheck return code was zero;
the hypothetical gross exposure exceeded 1x under adaptive sizing. This
verifies non-mutating terminal connectivity and check behavior, not a system
order or independently authenticated fill. Risk-day baseline, full costs,
quote freshness attestation, durable broker reservation and actual strategy
execution remain unverified. A subsequent Journal review confirmed the
owner's manual close, not a TP execution; historical quote-side trigger
evidence remains missing. The new [exit audit](BROKER_EXIT_AUDIT.md) consumes
local export evidence without inferring a broker defect or placing trades.
See [reference bot audit](research/2026-12-29-reference-forex-bot-audit.md)
for comparative findings; no candidate is promoted. Work packages 7–9
remain subject to their acceptance gates.

## Three-gate follow-through: conservative reference and release recheck

The independently reproduced reference replay processed 94,564 eligible
historical daily bars across 11 instruments. At two declared friction
levels and with adverse gap-stop handling, both controls lost on every major
FX series after 2016, and zero of 22 asset/control combinations met the
two-era qualification screen. See [locked reference replay](research/2026-12-29-locked-daily-reference.md).
No independent prospective performance has elapsed and no strategy qualifies.

The native service archive evidence command revalidates previously consumed
demo preflight receipts without new requests or native reinstallation.
A flat, stable check may anchor diagnostic account observations, but is
not a verified day opening, complete deal ledger, system trade or profit
attribution. Live service readiness and historical archive continuity are
distinct. Actual proposal/dispatch/fill reconciliation and forward evidence
remain required.

A reproduced Windows release defect allowed a missing APEX build to
degrade into the detached HTTP diagnostic server. Launch now rejects missing
desktop files or missing/inconsistent audit receipts before persistent-state
mutation, and refuses redirected paths. Actual Windows signed-install and
rollback tests remain separate from fixture and hosted CI. The latest
prior 0.2.6 exact-head required CI passed (optional media still quarantined).

## Native market data submilestone

The native market snapshot extension reuses the observed check-only demo
service's scope and guards; bounded exact-symbol closed D1/H4/H1/M30/M15/M1
observations and terminal quote/contract fields are separate from order
preflights. Its read-only archive review projects validated coverage into
local backend status without claiming UTC mapping or execution eligibility.
Actual MetaEditor compile and native snapshot results are still required.
No actual strategy orders or performance acceptance are inferred.
