"""Interactive, local-only broker pairing CLI. Passwords are prompted, never CLI args."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from getpass import GetPassWarning, getpass
import warnings
from hashlib import sha256

from .broker_connection import (
    BrokerConnectionConfig, BrokerHandshakeService, BrokerHandshakeError, ConnectionState,
    MetaTrader5ReadOnlyAdapter,
    MT4ReadOnlyBridgeAdapter, OSKeyringSecretProvider, TerminalKind, locate_broker,
)


def _mask(value: str) -> str:
    if len(value) <= 4:
        return "*" * len(value)
    return "*" * (len(value) - 4) + value[-4:]


def _credential_ref(terminal: str, server: str, login: str) -> str:
    digest = sha256(f"{terminal}|{server}|{login}".encode()).hexdigest()[:24]
    return f"broker-credential-{digest}"


def _read_local_secret(*, visible, visible_prompt, hidden_prompt):
    """Only explicit local opt-in permits echoed input."""
    if visible:
        return input(visible_prompt)
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        return getpass(hidden_prompt)


def connect_interactive(*, check=False, state_dir=None, show_password=False) -> int:
    try:
        raw_terminal = input("Terminal (MT5/MT4): ").strip().upper()
        try:
            terminal = TerminalKind(raw_terminal.lower())
        except ValueError:
            print("Choose MT5 or MT4.")
            return 2

        broker_name = input("Broker name (type any broker): ").strip()
        matches = locate_broker(broker_name)
        if matches:
            print("Broker matches:")
            for item in matches[:5]:
                print(f" - {item.profile.display_name} (match {item.confidence:.0%})")
        else:
            print("No directory match; continuing with the broker name you entered.")

        server_name = input("Exact server name from MT5 (e.g. MetaQuotes-Demo, NOT demo): ").strip()
        if server_name.casefold() in {"demo", "live", "unknown"}:
            print("That is an account environment, not a server. Enter the exact name from MT5.")
            return 2
        login = input("Trading account login: ").strip()
        if not all((broker_name, server_name, login)):
            print("Broker, exact server and account login are required.")
            return 2
        environment = input("Account environment (demo/live/unknown): ").strip().lower()
        if environment not in {"demo", "live", "unknown"}:
            print("Environment must be demo, live or unknown.")
            return 2
        if environment == "live":
            print("Live pairing is disabled.")
            return 2
        if check and (terminal != TerminalKind.MT5 or environment != "demo"):
            print("Order-check requires an explicitly selected MT5 demo account.")
            return 2
        terminal_path = input("Terminal executable path (optional; press Enter to auto-detect): ").strip() or None

        config = BrokerConnectionConfig(
            terminal=terminal, broker_name=broker_name, server_name=server_name,
            login=login, credential_ref=_credential_ref(terminal.value, server_name, login),
            terminal_path=terminal_path, account_label=environment,
        )
        secret = _read_local_secret(
            visible=show_password, visible_prompt="Broker password (visible in local terminal): ",
            hidden_prompt="Broker password (hidden input; never sent to ChatGPT): ",
        )
        if not secret:
            print("Password was empty; no credential was saved.")
            return 2

    except GetPassWarning:
        print("Pairing cancelled: hidden input unavailable. Use an interactive terminal or explicitly opt in with --show-password. No credential was saved.")
        return 4
    except (Exception, KeyboardInterrupt):
        # Input, local discovery and configuration failures must stop before
        # opening the vault or constructing a terminal adapter.
        print("Pairing cancelled or input unavailable. No credential was saved.")
        return 4

    try:
        vault = OSKeyringSecretProvider()
        vault.store_secret(config.credential_ref, secret)
    except (Exception, KeyboardInterrupt):
        print("Secure keychain storage failed; connection cancelled.")
        return 3
    finally:
        secret = None

    try:
        # These constructors are local and inert. Only prepare the operator's
        # selected adapter; an unrelated platform must not block pairing.
        adapter = (MetaTrader5ReadOnlyAdapter() if terminal == TerminalKind.MT5
                   else MT4ReadOnlyBridgeAdapter())
        service = BrokerHandshakeService({terminal: adapter})
    except (Exception, KeyboardInterrupt):
        # The keychain write already completed; do not claim rollback or
        # attempt a handshake (or disconnect a terminal we never acquired).
        print("Terminal setup unavailable or cancelled. No handshake attempted.")
        print("Credential remains in the OS keychain; remove it through your OS credential manager if no longer needed.")
        return 4

    connected = False
    paired = False
    status = 4
    try:
        result = service.connect(config, vault)
        connected = True
        if result.state != ConnectionState.CONNECTED_READ_ONLY or result.account is None:
            raise BrokerHandshakeError("discovery_unverified")
        paired = True
        print(f"Connection state: {result.state.value}")
        print(f"Broker: {broker_name}")
        print(f"Server: {server_name} ({environment})")
        print(f"Account: {_mask(login)}")
        print(f"Currency: {result.account.currency}")
        print(f"Balance: {result.account.balance:.2f}")
        print(f"Equity: {result.account.equity:.2f}")
        print("Access mode: READ ONLY")
        print("No orders were submitted or modified.")
        print(result.message)
        status = check_interactive(adapter, config, state_dir) if check else 0
    except (Exception, KeyboardInterrupt) as exc:
        if paired and check:
            print("Demo broker check unavailable or invalidated; no order submitted.")
            status = 5
        else:
            # Only the adapter's controlled diagnostics may cross this boundary.
            # Unknown SDK/keychain/discovery exceptions can contain credentials.
            guidance = str(exc) if type(exc) is BrokerHandshakeError else (
                "Terminal or keychain unavailable. Run the credential-free diagnose command for MT5, or verify the local MT4 bridge."
            )
            print(f"Handshake failed: {guidance}")
            print("Credential remains in the OS keychain; remove it through your OS credential manager if no longer needed.")
    finally:
        if connected:
            try:
                service.disconnect(terminal)
            except (Exception, KeyboardInterrupt):
                print("Read-only disconnect could not be confirmed. Check the local terminal before retrying. No order submitted.")
                status = 4
    return status

def check_interactive(adapter,config,state_dir):
    """Local one-shot checked candidate; user specifies a hypothetical proposal."""
    from .broker_manager import BrokerManagerState
    from .telemetry import TelemetryStore
    if state_dir is None:raise ValueError("choose a persistent local state directory")
    folder=Path(state_dir).expanduser().absolute()
    if folder.resolve()!=folder or folder.is_symlink():raise ValueError("redirected state directory")
    folder.mkdir(parents=True,exist_ok=True)
    old=os.environ.get("ICTSMC_TASK_HISTORY_DB")
    os.environ["ICTSMC_TASK_HISTORY_DB"]=str(folder/"diagnostics.sqlite3")
    state=None
    try:
        state=BrokerManagerState(TelemetryStore(folder/"telemetry.sqlite3"))
        state.mt5_adapter=adapter;state.mt5_config=config
        print("Hypothetical broker check only; no order will be submitted.")
        payload={"symbol":input("Exact demo symbol: ").strip(),"side":input("Side (buy/sell): ").strip().lower(),
                 "volume":float(input("Lots: ")),"stop":float(input("Stop price: ")),"target":float(input("Target price: "))}
        result=state.evaluate_demo_candidate(payload,check_only=True)["order_check"]
        print("Check status:",result["check_status"])
        print("Broker check code:",result["check_retcode"])
        print("Check receipt:",result["order_check_receipt_id"])
        print("Receipt stored in:",folder/"telemetry.sqlite3")
        print("Order submitted: NO. Fill verified: NO.")
        return 0 if result["broker_check_passed"] else 5
    except (ValueError,PermissionError,RuntimeError,OSError):
        print("Demo broker check unavailable or invalidated; no order submitted.")
        return 5
    finally:
        if state is not None:state.tasks.close()
        if old is None:os.environ.pop("ICTSMC_TASK_HISTORY_DB",None)
        else:os.environ["ICTSMC_TASK_HISTORY_DB"]=old


def _provider_state(broker, provider):
    """Only the exact scoped, non-authorizing credential status is usable."""
    rows = broker.key_status()
    if not isinstance(rows, (list, tuple)) or any(type(r) is not dict for r in rows):
        raise ValueError("invalid provider credential status")
    matches = [r for r in rows if r.get("provider") == provider]
    if len(matches) != 1:
        raise ValueError("ambiguous provider credential status")
    row = matches[0]
    if (row.get("state") not in ("missing", "stored", "environment", "invalid", "unavailable")
            or row.get("scopes") != ["market_data"]
            or row.get("authentication_verified") is not False
            or row.get("execution_authorized") is not False):
        raise ValueError("invalid provider credential status")
    return row["state"]


def _provider_tool_count(result, provider):
    """Do not present malformed or authorizing discovery as a ready receipt."""
    if (type(result) is not dict or set(result) != {"server", "tools", "execution_authorized"}
            or result["server"] != provider or result["execution_authorized"] is not False
            or type(result["tools"]) is not list):
        raise ValueError("invalid discovery receipt")
    names = set()
    for tool in result["tools"]:
        if (type(tool) is not dict or set(tool) != {"name", "input_schema"}
                or type(tool["name"]) is not str or not tool["name"].strip()
                or type(tool["input_schema"]) is not dict or tool["name"] in names):
            raise ValueError("invalid discovery tool metadata")
        names.add(tool["name"])
    return len(names)


def discover_provider_interactive(*, broker=None) -> int:
    """Prompt for a missing known provider key; explicit discovery only."""
    import asyncio
    import sys
    try:
        from .secret_broker import provider_key_broker, FINANCIAL_DATASETS_PROVIDER
        from .mcp_gateway import discover_financial_datasets
        broker = broker if broker is not None else provider_key_broker()
        state = _provider_state(broker, FINANCIAL_DATASETS_PROVIDER)
        interactive = sys.stdin.isatty()
    except (Exception, KeyboardInterrupt):
        print("Provider discovery unavailable or cancelled. Check the local Credentials panel and native OS keychain.")
        return 4

    if state not in ("missing", "stored", "environment"):
        print("Credential unavailable or invalid. Check the local Credentials panel.")
        return 4
    if not interactive:
        print("Interactive operator approval required for provider discovery. Open the local Credentials panel or use an interactive terminal.")
        return 4
    if state == "missing":
        secret = None
        try:
            secret = _read_local_secret(
                visible=False, visible_prompt="",
                hidden_prompt="Financial Datasets API key (save to native OS keychain): ",
            )
            broker.save_key(FINANCIAL_DATASETS_PROVIDER, secret)
            if _provider_state(broker, FINANCIAL_DATASETS_PROVIDER) != "stored":
                raise ValueError("provider key storage unconfirmed")
            state = "stored"
        except (Exception, KeyboardInterrupt):
            # A native keychain may have written before reporting an error.
            # Do not promise the key was not saved; no discovery was attempted.
            print("API key storage could not be confirmed; provider discovery cancelled. Check input and native OS keychain.")
            return 4
        finally:
            secret = None

    try:
        approved = input("Run read-only discovery at https://mcp.financialdatasets.ai/api? [y/N] ").strip().lower() == "y"
        if not approved:
            print("Discovery cancelled; no connection made.")
            return 0
        if _provider_state(broker, FINANCIAL_DATASETS_PROVIDER) != state:
            raise ValueError("provider credential state changed")
        # Avoid starting an unawaited coroutine if invoked from an active loop.
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("interactive discovery requires a synchronous caller")

        async def discover():
            return await asyncio.wait_for(
                discover_financial_datasets(broker, approved=True), timeout=15
            )

        result = asyncio.run(discover())
        count = _provider_tool_count(result, FINANCIAL_DATASETS_PROVIDER)
        print(json.dumps({"status": "discovery_ready", "tools_advertised": count,
                          "execution_authorized": False}))
        return 0
    except (Exception, KeyboardInterrupt):
        # Provider or dependency errors can contain externally supplied text.
        # Never echo exceptions or remote tool metadata.
        print("Provider discovery failed. Check key, provider availability and MCP dependencies.")
        return 4


def _native_cli_failure(family, exc):
    """Render local native failures without echoing file or OS contents."""
    from .native_mt5_probe import NativeDiagnosticError
    prefix = {
        "market": "Native market snapshot unavailable",
        "service": "Native service",
        "probe": "Native MQL5 probe",
    }[family]
    if type(exc) is NativeDiagnosticError:
        detail = str(exc)
    elif isinstance(exc, UnicodeError):
        detail = "invalid file encoding"
    elif isinstance(exc, OSError):
        detail = ("local file unavailable" if family == "service" else
                  "required local file or directory unavailable. Check selected data folder and native script Journal")
    elif isinstance(exc, (EOFError, KeyboardInterrupt)):
        detail = "cancelled or required input unavailable"
    elif isinstance(exc, (ValueError, OverflowError, TypeError, IndexError)):
        detail = "malformed or invalid local diagnostic data. Inspect the selected native receipt and Journal"
    else:
        detail = "local diagnostic unavailable. Inspect the selected native service and Journal"
    suffix = "; no trade authority." if family == "service" else ". No trade authority."
    print(f"{prefix}: {detail}{suffix}")
    raise SystemExit(4) from None


def _print_terminal_diagnostic(result, ready_status):
    """Validate the non-authorizing result before emitting any JSON."""
    if (not isinstance(result, dict) or not isinstance(result.get("status"), str)
            or not result["status"] or result.get("order_authority") is not False):
        raise ValueError("invalid diagnostic response")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["status"] == ready_status else 4


def _terminal_diagnostic_failure(family):
    """No arbitrary SDK, input or exception contents cross the CLI boundary."""
    print(f"{family} diagnostic unavailable or cancelled. Check local terminal and input. No trade authority.")
    raise SystemExit(4) from None


def main() -> None:
    parser = argparse.ArgumentParser(prog="ict-smc-broker")
    parser.add_argument("command", choices=("connect","discover","check","diagnose","diagnose-mcp","provider-key-discover","native-prepare","native-verify","native-risk-prepare","native-risk-verify","native-check-prepare","native-check-verify","native-service-install","native-service-status","native-service-run","native-service-evidence","native-market-install","native-market-status","native-market-run","native-market-verify"), nargs="?", default="connect")
    parser.add_argument("--state-dir",type=Path,help="Local persistent check evidence directory (required for check)")
    parser.add_argument("--terminal-path", help="Exact MT5 executable path for credential-free IPC diagnosis")
    parser.add_argument("--timeout-ms", type=int, default=15000, help="IPC diagnostic timeout (1000–60000 ms)")
    parser.add_argument("--show-password", action="store_true", help="Opt-in local visible credential input; never a password argument")
    parser.add_argument("--mcp-port", type=int, default=22346, help="Native local terminal MCP port")
    parser.add_argument("--mt5-data-dir", type=Path, help="The intended MT5 File > Open Data Folder location")
    parser.add_argument("--common-dir", type=Path, help="MT5 common Files directory (defaults to APPDATA)")
    parser.add_argument("--challenge", help="One-shot native probe challenge")
    parser.add_argument("--symbol",default="XAUUSD",help="Hypothetical service check symbol")
    parser.add_argument("--side",choices=("buy","sell"),default="buy",help="Hypothetical service check direction")
    parser.add_argument("--timeframe",choices=("D1","H4","H1","M30","M15","M1","all"),default="all",help="Native closed-candle timeframe")
    args = parser.parse_args()
    if args.command == "provider-key-discover":
        raise SystemExit(discover_provider_interactive())
    if args.command == "discover":
        try:
            from .terminal_inventory import (
                discover_terminals, native_server_hint, validate_inventory_receipt,
                validate_native_hint_receipt,
            )
            result = discover_terminals()
            validate_inventory_receipt(result)
            hint = native_server_hint()
            validate_native_hint_receipt(hint)
            if result["status"] == "unsupported_host" and hint is not None:
                raise ValueError("native hint on unsupported host")
            encoded = json.dumps(dict(result, native_server_hint=hint), indent=2, allow_nan=False)
        except (Exception, KeyboardInterrupt):
            # Supply a safe machine-readable failure, never partial metadata,
            # arbitrary OS/SDK errors or a claim of broker/order authority.
            print(json.dumps(dict(status="unavailable", terminals=[],
                                  execution_authorized=False,
                                  observed_at=datetime.now(timezone.utc).isoformat(),
                                  scope="running_known_executable_names_and_local_install_hints",
                                  native_server_hint=None), indent=2, allow_nan=False))
            raise SystemExit(4) from None
        print(encoded)
        return
    if args.command.startswith("native-market-"):
        from .native_mt5_probe import common_directory
        from . import native_market_snapshot as market
        try:
            common=args.common_dir or common_directory()
            if args.command=="native-market-install":
                if args.mt5_data_dir is None:parser.error("native-market-install requires --mt5-data-dir")
                result=market.install(common,args.mt5_data_dir)
            elif args.command=="native-market-status":result=market.status(common)
            elif args.command=="native-market-verify":
                result=market.verify(common,args.challenge or input("Market challenge: ").strip(),state_dir=args.state_dir)
            else:
                results=[]
                for tf in (market.PERIODS if args.timeframe=="all" else (args.timeframe,)):
                    row=market.run(common,symbol=args.symbol,tf=tf,state_dir=args.state_dir);results.append(row)
                    if row["status"] in {"market_snapshot_timeout","market_service_not_ready"}:break
                result={"snapshots":results,"order_authority":False}
            print(json.dumps(result,indent=2,allow_nan=False))
        except (Exception, KeyboardInterrupt) as exc:
            _native_cli_failure("market", exc)
        raise SystemExit(0)
    if args.command in {"native-service-install","native-service-status","native-service-run","native-service-evidence"}:
        from .native_mt5_probe import common_directory
        from .native_adaptive_service import install,status,run
        try:
            common=args.common_dir or common_directory()
            if args.command=="native-service-install":
                if args.mt5_data_dir is None:parser.error("native-service-install requires --mt5-data-dir")
                result=install(common,args.mt5_data_dir,server=input("Exact demo server: ").strip(),
                               login=input("Demo account login: ").strip())
            elif args.command=="native-service-status":
                result=status(common)
            elif args.command=="native-service-evidence":
                from .native_forward_evidence import review
                result=review(common)
            else:
                result=run(common,symbol=args.symbol,side=args.side)
            print(json.dumps(result,indent=2,allow_nan=False))
        except (Exception, KeyboardInterrupt) as exc:
            _native_cli_failure("service", exc)
        raise SystemExit(0)
    if args.command in {"native-prepare","native-verify","native-risk-prepare","native-risk-verify","native-check-prepare","native-check-verify"}:
        from .native_mt5_probe import common_directory, prepare, verify
        try:
            common = args.common_dir or common_directory()
            if args.command == "native-check-prepare":
                from .native_adaptive_check import prepare as check_prepare
                if args.mt5_data_dir is None:parser.error("native-check-prepare requires --mt5-data-dir")
                result=check_prepare(common,args.mt5_data_dir,server=input("Exact demo server: ").strip(),
                    login=input("Demo account login: ").strip(),symbol=input("Hypothetical test symbol: ").strip(),
                    side=input("Hypothetical side (buy/sell): ").strip().lower())
            elif args.command == "native-check-verify":
                from .native_adaptive_check import verify as check_verify
                result=check_verify(common,args.challenge or input("Challenge: ").strip())
            elif args.command == "native-risk-prepare":
                from .native_mt5_risk import prepare as risk_prepare
                if args.mt5_data_dir is None:parser.error("native-risk-prepare requires --mt5-data-dir")
                result=risk_prepare(common,args.mt5_data_dir,server=input("Exact demo server: ").strip(),
                    login=input("Demo account login: ").strip())
            elif args.command == "native-risk-verify":
                from .native_mt5_risk import verify as risk_verify
                result=risk_verify(common,args.challenge or input("Challenge: ").strip())
            elif args.command == "native-prepare":
                if args.mt5_data_dir is None:
                    parser.error("native-prepare requires --mt5-data-dir")
                result=prepare(common,args.mt5_data_dir,server=input("Exact demo server: ").strip(),
                    login=input("Demo account login: ").strip(),symbol=input("Exact chart symbol: ").strip())
            else:
                result=verify(common,args.challenge or input("Challenge: ").strip())
            print(json.dumps(result,indent=2,allow_nan=False))
        except (Exception, KeyboardInterrupt) as exc:
            _native_cli_failure("probe", exc)
        raise SystemExit(0)
    if args.command == "diagnose":
        if not 1000 <= args.timeout_ms <= 60000:
            parser.error("timeout must be between 1000 and 60000 milliseconds")
        try:
            from .mt5_diagnostics import diagnose_ipc
            result = diagnose_ipc(terminal_path=args.terminal_path, timeout_ms=args.timeout_ms)
            return_code = _print_terminal_diagnostic(result.as_dict(), "ipc_demo_ready")
        except (Exception, KeyboardInterrupt):
            _terminal_diagnostic_failure("IPC")
        raise SystemExit(return_code)
    if args.command == "diagnose-mcp":
        if not 1 <= args.mcp_port <= 65535:
            parser.error("MCP port must be 1–65535")
        print("Native local MCP discovery only. No account operations or tool calls.")
        try:
            from .mt5_mcp import diagnose_native_mcp
            key = _read_local_secret(
                visible=args.show_password, visible_prompt="Terminal MCP API key (visible): ",
                hidden_prompt="Terminal MCP API key (hidden): ",
            )
            result = diagnose_native_mcp(port=args.mcp_port, api_key=key)
            return_code = _print_terminal_diagnostic(result, "mcp_discovery_ready")
        except GetPassWarning:
            print("MCP diagnostic: hidden input unavailable. Use an interactive terminal or explicitly opt in with --show-password. No trade authority.")
            raise SystemExit(4) from None
        except (Exception, KeyboardInterrupt):
            _terminal_diagnostic_failure("MCP")
        raise SystemExit(return_code)
    if args.command=="check" and args.state_dir is None:parser.error("check requires --state-dir")
    raise SystemExit(connect_interactive(check=args.command=="check",state_dir=args.state_dir,show_password=args.show_password))


if __name__ == "__main__":
    main()
