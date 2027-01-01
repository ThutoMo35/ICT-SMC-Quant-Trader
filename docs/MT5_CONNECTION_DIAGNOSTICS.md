# MT5 desktop connection diagnostics

The system runs on the same Windows machine and user session as the MetaTrader 5
desktop application; installing the Python wheel is not proof of IPC connectivity.
Do not change permissions, disable endpoint protection, overwrite terminal data
or silently downgrade the main Python environment.

## Reproduce the IPC fault without credentials

Open MT5 and sign into the intended demo account in the terminal.
Use the system's D-drive environment:

```powershell
$python = 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe'
& $python -m ict_smc_quant.broker_cli diagnose --terminal-path 'C:\Program Files\MetaTrader 5\terminal64.exe' --timeout-ms 15000
```

One initialize attempt, no account login or trading call. A numeric error code,
Python/package versions, and on success the terminal build, connection and demo
mode are reported. An IPC success is not authorization. A timeout (-10005)
is distinct from auth failure (-6) or invalid version (-5). Exact server names
are required by the pairing command; `demo` is an account mode, not a server.
`connect --show-password` explicitly opts into local visible typing; omit it
for hidden input. Both `connect` and `check` stop before echoed fallback if
hidden input cannot be guaranteed, and cancel without opening the vault or
terminal on an input/configuration failure. Invalid/empty inputs return 2,
interrupted/unavailable prompts return 4, and unavailable or interrupted
keychain storage returns 3 without attempting the terminal. If keychain
storage is interrupted, its final state may need local verification.
Never include a password in a shell argument or shared output.

Observed Windows evidence (2026-12-28/29): build 6416, package 5.0.6231, both
CPython 3.13.14 and independent 3.10 x64 environments timed out with the exact
executable path and no credentials. A Python-version-only failure is therefore
not supported. The root cause is not established; the latest documented stable
release at that time was build 6410. No automatic downgrade is performed.

## Independent native MCP discovery

In MT5 Tools > Options > AI Assistant set Trading to Disabled during
diagnostics; under MCP enable the internal terminal server, use the loopback
address, and generate/copy the **terminal MCP API key locally**. Default port
22346. Do not share the key or enable remote listening.

```powershell
Test-NetConnection 127.0.0.1 -Port 22346
Get-NetTCPConnection -LocalPort 22346 -State Listen | ForEach-Object { Get-Process -Id $_.OwningProcess | Select-Object Name,Path }
# Verify the listener is the intended terminal64.exe before entering the key.
& $python -m ict_smc_quant.broker_cli diagnose-mcp
```

Enter the local MCP key at the hidden prompt. If hidden input is unavailable,
the command stops before an echoed-input fallback; use a local interactive
terminal or deliberately select `diagnose-mcp --show-password`. Both diagnostics
return exit 2 for invalid command-line bounds, exit 0 only for their respective
readiness observation, and exit 4 for other outcomes, cancellation or invalid
responses. Uncontrolled exception text is not printed; readiness does not
authorize trading. The independent probe performs
authenticated JSON-RPC initialize and tools/list only, restricted to the
numeric loopback host and /mcp; no tool calls, proxies or redirects. It reports
whether the documented native account and quote tools are advertised, but
never exposes discovered tool descriptions, credentials or account data.
HTTP 401/403 is distinct from an IPC timeout. A successful result does not
prove that the demo account is connected or that a tool is operational.
The existing LangChain discovery helper now rejects every name outside
a fixed data-only allowlist including native trade and shell tools.
MCP does not bypass account reconciliation or authorize orders. No automatic
fallback for execution; use a separately validated adapter and risk gate.

Sources: [MetaQuotes IPC error codes](https://www.mql5.com/en/docs/python_metatrader5/mt5lasterror_py),
[initialize](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py),
[terminal release notes](https://www.metatrader5.com/en/releasenotes/terminal),
[native MCP configuration](https://www.metatrader5.com/en/terminal/help/mcp_and_ai/configuration),
[tool list](https://www.metatrader5.com/en/terminal/help/mcp_and_ai/capabilities).
