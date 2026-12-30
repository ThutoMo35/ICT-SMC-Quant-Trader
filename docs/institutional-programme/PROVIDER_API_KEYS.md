# Provider API keys and configured scopes

Open the local APEX **Credentials → Provider API keys** panel, or choose
**Configure provider API keys** from Market data. Missing credentials are
marked API key required. The password input accepts paste and clears when
submitted. Save/replace or forget the key explicitly; saving does not make
an external request. **Test read-only provider connection** requests
explicit confirmation before sending the authorized credential to the exact
approved HTTPS endpoint. Discovery only initializes and lists tools; it never
invokes a remotely advertised tool. The result is a count, not remote text.

Managed providers are Financial Datasets and Apify (market-data scope only).
Financial Datasets uses X-API-KEY at `https://mcp.financialdatasets.ai/api`.
Apify uses a bearer token at the fixed `https://api.apify.com` host and
only imports completed runs of the reviewed economic calendar Actor;
see [Apify calendar integration](APIFY_CALENDAR_INTEGRATION.md).
Other authenticated financial feeds need reviewed adapters and bindings
before being added to this registry. Public data does not require a secret. The existing
MT5 native MCP diagnostic still prompts for its terminal-specific API key;
the broker password/pairing management is unchanged.

The existing SecretBroker is the scope gate. The provider key is stored
under a provider-specific reference in the existing OS keychain service,
using a recognized native backend; no fallback to plaintext/chainer or
SQLite. The trusted environment bootstrap `ICT_SECRET_FINANCIAL_DATASETS_API_KEY`
takes precedence over the saved credential when explicitly set.
The corresponding Apify override is `ICT_SECRET_APIFY_TOKEN`. An invalid
environment value is not silently replaced by a saved value. Remove that
environment variable locally to use the saved credential. No secret values
should be posted in chat, CLI arguments, logs, URLs, or Git. API responses
are projected to metadata and marked no-store. Loopback is the only
supported interface; do not expose these ports to the network.

Optional CLI: `python -m ict_smc_quant.broker_cli provider-key-discover`
prompts interactively for the missing key and asks before discovery. If no
native keychain is available, saving is refused; environment bootstrap
remains an explicitly managed option. Actual authentication is only observed
on successful explicit discovery. It does not qualify market data or
authorize paper/demo/live broker execution.

Fixture validation uses synthetic keys, in-memory vault, and real SDK with
mock HTTP transport; no real provider was connected during development.
