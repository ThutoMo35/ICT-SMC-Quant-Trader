# R3 / F46 — complete declared trial-family evaluation

Audit: the previous selection-bias script evaluated all weekday variants
but reported only unrestricted rules (18 paths). Existing DSR and
CSCV/PBO were computed on that subset; a small declared family is not
proof of the full research denominator. The PDCA Check pair remains
descriptive and lacks an independent global trial ledger.

## Local registration and outcome accounting

The new trial_family.py module seals a bounded manifest of named
candidate configurations (2–192), a fixed non-selected baseline,
common strictly ordered daily dates (2–512), source/split/cost hashes,
scope and registration timestamp. Each terminal receipt binds the
plan, candidate configuration, source-evidence hash, dated net returns,
status and completion time. Missing attempts and explicit failed or
incomplete trials retain their place in the denominator and reasons;
they cannot contribute a zero proxy or silently disappear. Unknown,
duplicate, mismatched, tampered, future or off-grid receipts fail
closed. Explicit completed no-trade dates may be recorded as zero,
not missing market data. The caller must attest genuine coverage.

Only when the entire declared family **and baseline** have complete
identical dated paths may the existing selection_bias_report run; raw
declared candidate count is used, never a reduced effective count.
Reuse the existing absolute-Pearson breadth diagnostic on return
columns (offline up to 192 columns, runtime default still 128).
This is descriptive redundancy, not independently established trials;
constant paths report unavailable full breadth. Existing selection
bias rules for duplicate/constant paths and CSCV constraints remain.

The same calendar-week blocks are resampled jointly across all
candidate-minus-baseline differentials (5,000 fixed-seed draws).
An unstudentized simultaneous basic bootstrap uses the 95th
percentile of maximum centered estimation errors, then subtracts
that common critical value from every mean difference. Nominal,
descriptive lower bounds only, in common basis-point units. Requires
at least 100 observed dates and 20 calendar weeks, not a proof of
statistical power, stationarity or out-of-sample performance. No
confidence interval on sparse families, no multiplicity relief from
correlation, and no independent qualification. Adjacent week
dependence and previously viewed data remain limitations.

## Existing audit integration

scripts/selection_bias_audit.py now registers **every** rule × weekday
candidate before evaluation and stores the frozen plan to a new file
with exclusive creation and fsync. The chosen 20bps cost is frozen;
6/12bps results are recorded as friction sensitivity, not alternative
optimized cost selections. Fixed no-trade zero baseline is explicit.
Every result is recorded or marked missing/failed; a batch failure
retains the registration. Existing legacy bundled report is historical
and not retroactively rewritten. Real archive results are development
only, no untouched data accessed.

PDCA Check and Act still cannot attest independent inference or
change weights. Persistently binding the wider family registry to PDCA
plan registration, externally attested run timestamps, and actual
out-of-sample equity paths remains a next step; no local manifest
can prove that unregistered external trials never occurred.

## Actual prior-viewed BTC H2 2022 replay

12 official Binance zip/checksum pairs verified; 17,664 contiguous
M15 candles and 552 funding events. All **144 of 144** rule × weekday
candidates completed (versus 18 unrestricted in the old report).
184 daily dates, 27 calendar-week blocks, 26,411 closed simulated
episodes summed across overlapping paths (not independent trades).
Eight no-trade/constant columns remain in the denominator; zero paths
are duplicate/constant. DSR/PBO selection screen returned
unqualified, duplicate_trial_paths. Effective breadth remains
undefined for the full family; the measurable 136 columns have
descriptive redundancy breadth 9.807. No reduction of raw count.

No variant had positive mean daily cost-adjusted proxy returns;
no simultaneous lower bound was positive. Best active path was
Sydney ORB Wednesday (CAT weekday=2), -0.0193 bps/day, simultaneous
lower bound -22.1121 bps/day; common nominal critical value 22.0928.
The eight no-trade paths have zero mean, not positive performance.
The fixed 20bps proxy includes conservative archived funding; 6/12
bps log sensitivities are retained separately. This prior-viewed
study neither proves profitability nor establishes independent power.

[Committed summary](../research/2026-12-31-full-trial-family-development.json)
SHA-256 9497ed21255c4014ca7b240d6b9d21f9e1b34e48a41807a226a4d50d9cbae4cc.
Full report SHA-256 999c641999c2ae7ff568b0be261c20e9bf1f024bb56599118449ac047ff0337c;
separately written plan SHA-256
1fa813e6116e56058a9e906687b40b6b9a00c3d5bfcb570a5b2f1464c5c1ffbf.
The review was exactly recomputed from stored plan and receipts.

Update v0.3.57: [durable family registration](PDCA_TRIAL_FAMILY_BINDING.md)
binds exact PDCA cohort identities to the offline manifest and carries
the declared denominator through Check/Act. This remains local
development evidence; unregistered external trials and independent
timestamps/daily equity paths are not established.
