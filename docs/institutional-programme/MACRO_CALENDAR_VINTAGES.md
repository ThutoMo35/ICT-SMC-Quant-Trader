# R4 — Economic calendar observation vintages (development)

**Defect.** The Impact calendar exposed a numerical surprise by subtracting
the forecast in the same *post-release* response from the reported actual.
This does not establish what the market forecast was before release, or that
the reported actual is the original print. The parent reproduces a surprise
of 1 with only a post-release actual of 5 and a forecast of 4.

**Correction.** The existing daily-plan and unified-runtime macro context
now accepts the bounded `macro_calendar_vintages` envelope in addition to
the existing raw provider observation and Apify corroboration overlay.
A single post-release snapshot retains a separately named descriptive
`reported_difference`, but cannot supply a vintage-based `surprise`.
The latest pre-release *observed* forecast and first observed released
actual are paired with their individual UTC retrieval times; the comparison
is only available at or after the actual observation. Later forecasts and
actual revisions do not rewrite that initial observed comparison. A later
covering observation missing the event, missing latest forecast, changed
event ID semantics, conflicting concurrent timestamp, malformed or stale
receipt fails closed. A prior-period revision is a separate value, not a
new actual or a surprise. The result is a delayed observation, **not a
verified first print, a trading signal, independently verified forecast,
calendar completeness, or an execution authorization.**

Local raw receipts have canonical SHA-256, immutable content-addressed
archive paths, bounded strict schema/UTC/scope validation and catalog
metadata indexed by actual retrieval clock. Exact repeat imports do not
create a further dataset serial; incomplete registration and changed raw
or manifest bytes require reconciliation. Import is single-writer;
cryptographic local content integrity is not external attestation.
The caller must capture the actual provider receipt timestamp, not
backdate it; the CLI rejects future-declared retrieval timestamps.
The provider does not supply release-period/unit metadata or a signed
publication time. Those remain evidence gates.

Example: store the raw observed Impact response wrapped as
`{"provider":"impact_economic_calendar","retrieved_at":"<actual UTC receipt>",
"requested_countries":["US","EU"],"data":{...}}`. Run
`python -m ict_smc_quant.macro_vintages --snapshot <file> --state-dir <dev-state>
--prior <previous-receipt.json>` (prior optional/repeatable).
The command archives receipts and prints the envelope; it does not replace
the operator's current data file. An explicitly supplied envelope in
`macro_calendar_snapshot.json` is consumed through the existing daily plan.
The APEX panel distinguishes latest figures from pre-release forecasts,
first observed actuals, their retrieval clocks, observed comparison and
previous-period revisions. Old receipts without vintage evidence render
the comparison unavailable. Existing blackout, independent governor,
paper/demo restrictions and Apify timing veto remain unchanged.

**Actual read-only development evidence.** Impact Economic Calendar
`list_releases`: 2026-12-29 through 2027-01-04, US/EU/GB/JP,
actual receipt 2026-12-31T08:00:10.215Z. Exactly 62 rows
(48 US, 7 EU, 4 GB, 3 JP). EURUSD context 55 relevant rows,
nine same-snapshot numerical differences and four previous revision fields.
Four scheduled events had observed forecasts; zero valid paired vintage
surprises because only one independent development snapshot exists.
Receipt SHA-256
`1bc5ce02613697c3dfb2873b75b2585d933c389d0940509a35496900e4ddc031`.
No trade or prediction. This is not the separate sealed prospective
observer cohort. Collect another genuine receipt after a scheduled
release to exercise real pre/post pairing; do not simulate historical
availability or open the protected forward cohort.

Primary methodological source: [Federal Reserve Bank of St Louis,
FRED/ALFRED real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)
and [ALFRED vintages](https://fred.stlouisfed.org/docs/api/fred/alfred.html).
Date-level ALFRED observations do not establish intraday consensus times;
future independent official-source checks need exact release identity,
units, period, release and retrieval timestamps.

Reimport using final reader reproduced the exact envelope; one catalog
entry remained. Archive file SHA-256
`54bc1d6485506ec6b9f4cee1190fdd1cc5b7a9835e25598fc96ef6c1f2454980`;
catalog receipt SHA-256
`a882a7a7e0dd622551b49a016514d367a9a434c1b78f5a34c53ce95f7e4f185e`.
The production Next proxy completed an actual backend daily-plan task using
the synthetic three-vintage example (latest actual 6/forecast 7, earlier
observed actual 5/forecast 3, comparison 2, previous revised to 2.5).
No trade authority. Browser execution was blocked locally by the missing
Chromium binary and unavailable Playwright browser download; the required
Windows APEX workflow now creates the synthetic fixture and checks the
rendered fields in its existing real-browser command-center smoke.

### Independent development pre/post observation, 2026-12-31

[Observed comparison receipt](../research/2026-12-31-impact-prepost-claims.json):
identical Impact query (2026-12-29 through 2027-01-04, US/EU/GB/JP) captured
at 08:00:10.215 UTC and 14:06:21.021 UTC, 62 rows in each; exact archive
and catalog hashes recorded. U.S. Initial Jobless Claims, release ID
`rel_158466_ZxsmCzNEMT1lbDTv`, scheduled 13:30 UTC: pre-release observation
188, first later observed actual 188, difference 0, previous 181 revised
to 182 (provider-reported values). Exactly one paired observed comparison
among 55 EURUSD-relevant events; 10 descriptive differences and five
previous-revision fields. Earlier pre-release receipt and later actual
receipt are distinct, not an independently verified consensus or first
print. Re-import idempotent, two complete catalog entries. Natural Gas
Storage still scheduled, forecast -92 and no actual on this capture. No
forecast direction, trade or performance association; not the protected
prospective paper cohort.
