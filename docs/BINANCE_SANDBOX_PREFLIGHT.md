# Binance sandbox preflight (read-only)

The existing historical USD-M parser and canonical research pipeline remain
unchanged. This standalone commissioning diagnostic deliberately does **not**
insert virtual sandbox prices or balances into production research, risk,
portfolio, backtesting, or the prospective observer. It does not resolve
credentials, submit/check orders, open accounts, or configure a broker.

## Run explicitly on the intended computer

```powershell
& 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe' -m ict_smc_quant.binance_sandbox --product spot_testnet --symbol BTCUSDT
& 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe' -m ict_smc_quant.binance_sandbox --product usdm_demo --symbol BTCUSDT
```

After the version containing this module is installed by the operator, the
commands issue at most three public GET requests, not account requests. No
API key is needed. They use direct verified TLS and do not follow redirects
or environment proxies. No arbitrary URL, endpoint, symbol query injection,
production fallback or signed request is accepted. A connection failure yields
an explicit blocked result and process exit code 1, not a simulated success.

| Product | Fixed REST host and prefix | Metadata scope |
|---|---|---|
| Spot testnet | `testnet.binance.vision/api/v3` | Spot-enabled symbol; virtual funds; reset epochs not yet tracked |
| USD-M demo | `demo-fapi.binance.com/fapi/v1` | Linear quote-margined perpetual; not Spot |

Check server time and its sampled clock-offset interval; exact symbol,
status, tick/quantity filters, minimum notional and reported minute-weight
limit; then a bounded depth snapshot (five levels). Validate positive numeric
prices/quantities, order of levels, noncrossed prices, exchange sequence ID,
response digest, local request/receipt time, and USD-M transaction/event
clock relative to sampled uncertainty. A Spot depth snapshot does not include
an exchange event timestamp, so local receipt does not establish quote
freshness. A single book cannot prove stream continuity, passive queue depth
or absorption. Rate-limited and abnormal HTTP responses stop the probe;
never retry in the same run. Filters are **metadata only**, not exhaustive
order eligibility or risk sizing, and a monthly Spot reset cannot be treated
as a deposit or trading return. No account ledger or reconciliation exists.

## Actual development evidence, 2026-12-31

See [normalized and hashed source receipt](research/2026-12-31-binance-sandbox-preflight.json).
Direct Python verified-TLS transport failed DNS resolution in the cloud
(`gaierror -3`); this remains an uncommissioned transport. Independently,
the public endpoints responded via standard configured cloud curl egress
(no redirects), using the same three-route scope and the diagnostic's
injected reader for actual response bytes. All six requests returned HTTP
200 and normalized. This is a **source/normalizer check**, not direct Python
TLS commissioning or account verification. Spot reported BTCUSDT tick 0.01,
quantity step 0.00001, min notional 5 USDT; USD-M demo reported tick 0.10,
step 0.0001 and min notional 50 USDT, illustrating why products and filters
must not be mixed. Spot's depth freshness remains unknown; USD-M provider
T/E passed the sampled-clock predicate. Both report no account verification,
no production market evidence, no order authority or submitted order.

Next acceptance gates: exact local direct transport receipt; explicit
secure, product-bound credential and read-only demo account verification
through the existing credential/risk architecture; account reset epochs,
replayed event/order reconciliation and forward performance. All are separate
from this increment. No live or demo orders, promotion or deployment.

Official references: [Spot Testnet](https://developers.binance.com/docs/binance-spot-api-docs/testnet/general-info),
[USD-M demo](https://developers.binance.com/docs/derivatives/usds-margined-futures/general-info),
[Spot depth](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints),
[USD-M depth](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Order-Book).
