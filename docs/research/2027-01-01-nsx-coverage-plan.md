# NSX/USD historical quote coverage diagnostic — frozen before archive parsing

Scope: HistData's advertised NASDAQ 100 USD series (NSXUSD), January 2024,
entire provider-labelled calendar month. This is a different asset from the
prior XAUUSD study, not proof of broker/venue parity or an independent
strategy holdout. Source: official HistData download catalogue and
[FAQ](https://www.histdata.com/f-a-q/), Generic ASCII tick data, containing
bid and ask. January is chosen because fixed EST and New York civil time
agree during that month, not because of strategy returns.
No strategy run, outcome scoring, tuning, or promotion.

Verify exact downloaded ZIP SHA256 and expected single member
DAT_ASCII_NSXUSD_T_202401.csv; preserve provenance and vendor status
sidecar when present. Read strictly chronological millisecond bid/ask
records with positive finite prices and noncrossed spreads; reject malformed,
duplicate-time, out-of-month or invalid records instead of pruning. Unknown
volume remains unknown. Convert raw EST January to UTC explicitly (UTC−05:00).
Retain source symbol NSXUSD and feed scope HistData; do not alias to a
specific executable instrument, account, futures contract or CFD venue.

Use existing ArchiveQuotes, build_frames, and review_quote_gaps with the
same 60-second coverage and strict UTC aggregation rules (M5/M15/H1/H4/D1).
Report counts, source SHA, first/last quote, gaps and duration, valid frame
coverage, spread distribution in bps; not return statistics or trade counts.
No dated venue quote calendar inferred. If feasible cross-check the first
Friday (2024-01-05) 13:00–19:00 UTC inclusive minute closes against TickerLayer
US100 index reference (not broker parity). Compute exact matched timestamps,
consecutive one-minute log-return correlation and median absolute close
difference bps; no selecting alternative timestamps, lag or provider
after viewing results. Floor 100 matched consecutive minute returns and
correlation >=0.8 only as alignment evidence, not venue verification.
If reference unavailable, explicitly leave alignment unverified. The vendor
fixed EST claim is separate from previous XAU July actual clock comparison
that selected America/New_York; never project this January evidence across DST.

Independent Dukascopy bid/ask may be requested for the fixed 2024-01-05
13:00 UTC hour on XAUUSD and USATECHIDXUSD; require verified encoding and
price scale before decode. Stop on rate limit and do not infer closure or
make repeated requests to bypass it. No credentials, paid sources, live
data orders, protected prospective samples or holdout access.
