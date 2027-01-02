# Native MQL5 file probe (demo read-only commissioning)

The standalone Windows Python connection timed out on both Python 3.10 and
3.13; the native MCP HTTP server was reachable but twice returned 401.
Community authorization is not a verified remedy. Instead this diagnostic runs
a one-shot native MQL5 script **inside the already logged-in MT5 terminal**
and reads a local challenge-bound file. It does not try to bypass native MCP
authentication or the hard risk governor.

## Run locally

1. In MT5 open File > Open Data Folder and copy the folder path from Explorer.
   Verify the currently connected account is the intended MetaQuotes-Demo.
2. In PowerShell (main system remains on D):
   ```powershell
   $python = 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe'
   $data = Read-Host 'Paste MT5 data folder path'
   & $python -m ict_smc_quant.broker_cli native-prepare --mt5-data-dir $data
   ```
   Enter the exact demo server, account login, and an available chart symbol.
   It stages the packaged native script under the selected MQL5\Scripts
   folder, never overwriting a different existing local source, and issues a
   unique 15-minute challenge in the terminal Common\Files directory. No
   trading password or MCP key is requested. For portable installations pass
   the correct Common\Files directory with `--common-dir` in both commands.
3. Compile the staged ICTSMC_NativeProbe.mq5 in MetaEditor (F7); require
   zero compile errors before running it. Refresh Navigator > Scripts in MT5,
   drag ICTSMC_NativeProbe onto the chart and paste the displayed Challenge.
   Do not enable automated trading, DLLs, or WebRequest.
4. Within two minutes after the script writes the response, run:
   ```powershell
   & $python -m ict_smc_quant.broker_cli native-verify --challenge (Read-Host 'Challenge')
   ```
   The result masks the login and reports demo identity match, balance, equity,
   margin, position/order counts and optional bid/ask. Broker tick clock
   freshness is deliberately unverified. The script refuses other accounts,
   offline terminals, expired requests or reruns with an existing response.

The local file evidence is not cryptographically attested by the broker.
A random nonce, exact scope, bounded age, numeric validation, complete-message
marker, atomic one-use marker and non-overwrite policy protect against stale
or accidental cross-account evidence, not a malicious local process. This
does NOT feed the broker eligibility ledger, verify account history or act
as a reservation or execution receipt. Native compilation and real runtime
must be proven on Windows separately; Linux tests exercise the protocol and
reject invalid/replayed responses, not the MQL5 executable. Common-folder
files contain demo account information and remain local; delete the completed
probe files manually when no longer needed.

References: [native account properties](https://www.mql5.com/en/docs/constants/environment_state/accountinformation),
[common file sandbox](https://www.mql5.com/en/docs/files/fileopen),
[FileMove](https://www.mql5.com/en/docs/files/filemove),
[MetaEditor compilation](https://www.metatrader5.com/en/metaeditor/help/development/compile).
