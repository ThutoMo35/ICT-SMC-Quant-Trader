# Temporal intelligence

All research cycles expose calendar and indicative FX session context computed from the explicit decision timestamp, not wall time. IANA zones handle DST. Display zones are independent of UTC storage. Session windows and 07:00–10:00 local killzones are research conventions, not verified broker hours. Weekend flags are indicative spot FX only; do not apply them to Binance Futures execution. Holidays, early closes, broker rollover, clock synchronization and economic calendars remain unverified. No execution authorization is provided.

## Locked display preference (D3.9)

Default **Africa/Gaborone (GMT/UTC+2, CAT)** across the local workstation.
The saved preference is the single source of truth, persisted in a small
separate settings table in the existing SQLite database. Open the Command Center
**Market data** or **System health**, or the local broker manager, to
change it explicitly. The browser detects the device IANA timezone and
current offset locally. It is a suggestion only; selecting the detected
value populates the form, and only **Save timezone** persists it. Reset to
GMT+2 is explicit as well. Host offset is shown separately, never mapped
to an IANA zone by guessing. No geolocation or operating-system setting
change.

The selected display zone drives the indicative market-session clock,
daily plan date/opening windows and displayed news-release times, and
confirmed UTC historical chart labels. Daily plan tasks pin the display
zone at submission; later changes cannot rewrite prior saved receipts.
Source UTC times remain available in the ledger and chart details.
Native broker server timestamps with unverified mapping remain raw,
never relabeled as UTC or local time. Corrupt saved settings report
unavailable rather than automatically overwrite; explicit save can
repair the preference.

The existing risk-policy day for broker reconciliation stays
Africa/Gaborone; the simulator's separate UTC risk-day boundary is
unchanged. Exchange clocks keep their own DST-aware IANA zones, and
historical CAT hour/weekday features keep their original meaning.
Neither selecting a display zone nor detecting the device authorizes
orders or changes closed-bar/receipt time, data or risk eligibility.

The UI uses a local, same-origin GET/POST preference endpoint; only
an exact explicit `display_zone` can be written, no query/config
override or automatic background write. The saved setting survives
the same database reopening, so the installed D-drive environment
retains it when its existing telemetry DB is preserved.

Verification v0.3.36: 39 focused tests passed, 1,165 full tests passed,
five skipped (four optional, one Windows-only). Initial missing
preference API reproduced; the initial full run additionally exposed
a fixture race where reading the HTTP body precedes the server's lock
release. Sequential test now waits for its test-owned lock before
mutating fake quote data; three repetitions passed, production busy
guard unchanged. Compile, dependency check and offline wheel passed,
SHA-256 `c0f163a60aa064cc078e8697adb0a3b49a9144cc4f491b448b1bdfcefac54221`.
Locked production frontend build/type checks and npm audit passed
(zero reported vulnerabilities). Actual backend/Next HTTP tested
default +02:00, explicit America/New_York save, UTC session-boundary
invariance, GMT+2 reset, immutable queued daily plan, verified UTC
chart formatting, invalid/cross-origin requests rejected. Hosted
Windows/browser tests pending for exact new candidate; browser test
uses a different detected device zone to prove it cannot overwrite.
No local PC change or broker action.
