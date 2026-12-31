# Demo broker check commissioning — 28 December 2026

**Scope: read-only hypothetical broker validation. No send, modification, close,
reservation, or execution permission.** The user supplied an intended demo
account and is installing the Windows pairing environment; the actual local
terminal is not attached to this validation workstation. No credentials in
source, fixture or evidence. The official web terminal was inaccessible from
the cloud browser. A genuine demo broker result is still required.

## Implementation

Existing broker manager acquires its MT5 lock, verifies exact paired DEMO
mode, refreshes immutable inventory/account-risk and protective valuation
receipts, and computes the existing gross-only risk projection. The new
same-origin loopback route accepts **only** exact symbol, buy/sell, lot volume,
stop and target; it creates a checks-only request, not an order.

Before calling MetaTrader5.order_check exactly once, the check contract
requires fresh exact same-account and valuation/decision hashes, gross
limits/margin headroom, unchanged inventory/quote/contract, correct
protective tick and lot increments, and known market execution/filling
mode. It builds a market DEAL request without the price field on Market
Execution, otherwise supplies the exact executable quote. FOK is preferred,
IOC if explicitly supported, RETURN only in supported exchange execution
when no FOK/IOC is available. No arbitrary position identifiers, pending
order, alternate account or user-supplied request flags. It verifies
the account again after the check, checks the echoed fields and documented
retcode 0, and treats missing, rejected, malformed, changed-inventory or
stale results as non-passing diagnostic outcomes. Results have immutable
scoped links to the valuation, account risk decision and inventory evidence.

Official references:
- https://www.mql5.com/en/docs/python_metatrader5/mt5ordercheck_py
- https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants
- https://www.mql5.com/en/book/automation/experts/experts_mqltradecheckresult

A broker check success is **not** risk-governor permission, a reservation,
a fill, or proof that order submission would succeed. Costs, cash-flow/day
equity, gap protection, actual position and lifecycle reconciliation, and
strategy approval remain separate. The terminal may reject or move after
a check. No `order_send` route exists. No fixture check is an actual broker
receipt. Actual terminal/contract validation needed; strict identity and
5-second quote criteria may frequently abstain in active markets.

## Use on a verified local demo terminal

Open the existing Command Center Risk governor panel after explicit demo pairing.
Enter a proposed exact symbol, volume, stop and target, then click
**Check hypothetical demo order (no send)**. The returned receipt and
broker check code are diagnostics only. The readiness board displays
observed check status/freshness separately from lifecycle certification.
The existing CLI pairing command verifies the login only; the new check
interface requires the broker manager session and latest revision.

Mock terminal tests verify successful code, rejection, None, changed account
mode, stale/changed quote, mismatched echo, tampered persisted request,
same-origin endpoint and no `order_send`. The Windows/WebTerminal
connection and real broker check are pending, as are demo fill and
prospective performance; no gate promoted.

The same check-only contract is reachable from the local PowerShell CLI once
this revision is installed (select your actual D: state directory):

```powershell
& "D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe" -m ict_smc_quant.broker_cli check --state-dir "D:\ICT-SMC-Demo-Test\state"
```

The CLI prompts for exact DEMO pairing and hypothetical values; no
credentials or proposal values are command arguments. It keeps the
check and diagnostic databases in the selected state folder, reports the
check code and receipt, and disconnects the Python bridge when finished.
The desktop terminal itself is not stopped. Backup staging can apply to
this state folder once the package schema is initialized and all writers
are stopped. The prior `connect` command remains read-only login verification.
