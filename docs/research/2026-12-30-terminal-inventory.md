# D3.8 — local MT4/MT5 discovery

Owner request: auto-detect broker and running MT4/MT5 platforms. This
does not grant account pairing or order authority. Previous D4.14 exact
275ac5c7c5ba7d8430624e8b33fdcbc4b456c624 required CI all passed.

Open **Broker manager** in APEX (127.0.0.1:8766) or the local broker UI
(127.0.0.1:8765). Discovery starts on opening the panel and can be
refreshed. A local terminal command is also available:

```powershell
& 'D:\ICT-SMC-Demo-Test\.venv\Scripts\python.exe' -m ict_smc_quant.broker_cli discover
```

Use the project's installed Python environment; this command requires
v0.3.32 or later. No automatic upgrade/install is performed.

* Windows: bounded read-only CIM query for terminal.exe and terminal64.exe,
  exact process identifiers, executable path when accessible, local file
  product/description metadata for MT4 vs MT5. Conventional installation
  directories and MetaQuotes origin.txt installation hints (including
  custom D-drive locations). No recursive disk scan, account files or
  process command lines. Multiple running PIDs preserved; an installed
  path is not duplicated when observed running. Unknown metadata stays
  unknown; metadata is not a signed-publisher verification. Renamed
  executable or unknown installation locations may not be discovered.
* Cases: running, installed not observed running, installed with incomplete
  process coverage, partial, unavailable, unsupported host, busy.
  Broker name/server/account mode are separate from process discovery.
  A fresh paired read-only MT4/MT5 demo observation exposes only
  broker company, server and mode, never login/password, and is not
  attributed to a specific PID. Native MT5 service may supply a
  fresh scope-checked server hint, explicitly local-file/unattested.
  Missing broker evidence never implies a demo account or broker name.
* Select a verified-metadata MT5 path and (when available) recent paired
  broker/server or native server hint to populate the existing connection
  form. Selection is a form fill, not a connection, so the user still
  explicitly confirms credentials and demo pairing. Adapter discovery
  also uses the shared inventory, refusing arbitrary choice among
  multiple distinct paths. MT4 read-only EA pairing still required.
* No MT5.initialize, network discovery, credential/vault resolution,
  order submission, process launch/restart/termination or live pairing
  happens on a scan. No new service port. Loopback Host guard and no
  query parameters. One in-flight inventory per backend state.
* Actual Windows local-terminal commissioning requires the user's
  installed system; Linux cloud explicitly reports unsupported_host.
  Hosted Windows and browser acceptance are distinct from observing
  an actual local MT4/MT5 instance at the user's PC.

Local verification of v0.3.32: 49 focused passed, one Windows-only
skipped, 1,111 full regressions passed, five skipped (four optional,
one Windows-only). Updated deterministic no-install fixture rechecked
separately: 23 passed, one skipped. Compile, pip check and wheel passed,
wheel SHA-256 `c2808522df8db91edc24625895799a8b54e2980e4e64402ec711dd560d20d6bc`.
Locked npm ci, production build and audit (zero vulnerabilities) passed.
Actual local backend 8765 and Next proxy 8766 both returned matching
read-only unsupported-host status on Linux. CLI returned same state.
Real browser launch was blocked here by unavailable Chromium executable
and denied browser-download CDN; new browser assertions are in the
existing hosted Windows APEX smoke test. Windows process scan and
browser acceptance must be confirmed by required hosted CI; no actual
customer terminal observed.
