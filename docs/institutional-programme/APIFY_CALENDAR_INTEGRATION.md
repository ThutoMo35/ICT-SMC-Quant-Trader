# Apify economic calendar: supplemental source, not a trading authorization

The requested community-maintained Actor is
[amdcode/economic-calendar-aggregator](https://apify.com/amdcode/economic-calendar-aggregator).
It describes US and UK macro data derived from FRED/ALFRED and ONS/BoE.
Coverage is not global and shared primary data sources are not independent
replications. The Actor's price listing is usage-based. No Actor run,
subscription, or paid service was started during development.

## Local integration
1. In the installed v0.3.44 or later APEX Credentials panel, select Apify.
   Enter its token into the masked input to save in the existing native OS
   keychain, or use the explicit local environment reference
   `ICT_SECRET_APIFY_TOKEN`. Do not paste it into chat or CLI arguments.
2. If you already have a completed successful run of this exact calendar
   Actor in Apify, copy its run ID. Enter it and explicitly confirm
   **Import completed calendar run**. The system only reads the existing
   run; it never starts a new Actor. Storage/API usage terms still apply.
   The system must have its configured `ICT_SMC_DATA_DIR` available.
3. Generate a daily trading plan. Apify is presented as a supplemental
   observation alongside Impact's calendar, not a replacement.
   The active primary gate remains unchanged except for an additional
   conservative supplemental blackout. Nothing grants execution authority.

The adapter uses direct TLS GET requests at `api.apify.com`; it looks up
the exact Actor identity, checks run id/actor id/status/completion time,
derives that run's dataset, and requires a complete bounded response
(pagination count, total and offset) of at most 1,500 rows/1 MiB.
Redirects and arbitrary external URLs are not accepted. There are no
create-run endpoints. Choose a narrower source dataset if it exceeds the
bound; a partial/truncated dataset must not become a verified calendar.
A normalized receipt is stored atomically as
`apify_calendar_snapshot.json` in the configured data folder, independently
of the primary `macro_calendar_snapshot.json`. Older source run receipts
cannot overwrite a newer run. Receipt hashes verify local content integrity,
not external authenticity or owner identity.

## Causal handling and source limitations
- Strict country/category codes, explicit UTC, finite numeric values, source
  host allowlist and local duplicate/conflict checks.
- The provider says UK ONS observation dates may be reference periods, and
  rate decisions are inferred from rate changes. These are marked
  reference/change-date only, not time-based blackout evidence. The US
  provider-reported releases are still unverified by the system.
- Latest revised actual/previous and claimed first-print values are
  distinguished; future values are removed at normalization. All Apify
  supplemental notes used by the decision gate have null actual, forecast
  and surprise. This is **not** a validated vintage dataset or training label.
- The source declares no consensus forecast. No value or directional edge
  is invented. Editorial impact is not an official risk classification.
- Existing primary events are matched only on known country/indicator alias
  and a unique same-day timestamp within 60 seconds, with no extra event
  for a match. Ambiguities/time discrepancies and unmatched evidence are
  separate. Source run completion time must be recent, not merely the
  file retrieval date. Stale/imported historical runs cannot refresh
  the paper gate. Supplemental-only data cannot make the gate clear.
  Fresh supplemental US timing within ±30 minutes can only add a veto.
- The existing macro calendar supplies the daily trading plan and
  guarded UnifiedRuntime; no parallel trading engine or decision authority.

## ChatGPT connector
Apify's [official ChatGPT guide](https://docs.apify.com/integrations/chatgpt)
describes custom connectors and OAuth. Recommended narrow remote URL:
`https://mcp.apify.com/?tools=amdcode%2Feconomic-calendar-aggregator`.
Apify automatically includes tools necessary to read that Actor's run/results.
The ChatGPT user must authorize the connection; this local code does not
modify ChatGPT account settings. An actual authorized source run and external
commissioning remain unverified.

## Reviewed sources
- [Actor field definitions and limitations](https://apify.com/amdcode/economic-calendar-aggregator)
- [Apify GET Actor metadata](https://docs.apify.com/api/v2/actor-get)
- [Apify GET Actor run](https://docs.apify.com/api/v2/actor-run-get)
- [Apify GET dataset items/pagination](https://docs.apify.com/api/v2/dataset-items-get)
- [Apify MCP tool selection](https://docs.apify.com/mcp)

Verification: synthetic completed-run/dataset responses, no external credential
used, strict local HTTP/receipt tests and actual Next.js–Python daily-plan
fixture. Hosted browser fixture extends existing credential browser test
with Apify key, completed-run import, redacted response and forget action.
