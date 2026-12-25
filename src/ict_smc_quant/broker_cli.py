"""Interactive, local-only broker pairing CLI. Passwords are prompted, never CLI args."""
from __future__ import annotations

import argparse
from getpass import getpass
from hashlib import sha256

from .broker_connection import (
    BrokerConnectionConfig, BrokerHandshakeService, MetaTrader5ReadOnlyAdapter,
    MT4ReadOnlyBridgeAdapter, OSKeyringSecretProvider, TerminalKind, locate_broker,
)


def _mask(value: str) -> str:
    if len(value) <= 4:
        return "*" * len(value)
    return "*" * (len(value) - 4) + value[-4:]


def _credential_ref(terminal: str, server: str, login: str) -> str:
    digest = sha256(f"{terminal}|{server}|{login}".encode()).hexdigest()[:24]
    return f"broker-credential-{digest}"


def connect_interactive() -> int:
    raw_terminal = input("Terminal (MT5/MT4): ").strip().upper()
    try:
        terminal = TerminalKind(raw_terminal.lower())
    except ValueError:
        print("Choose MT5 or MT4.")
        return 2

    if terminal is TerminalKind.MT4:
        print("MT4 pairing is not available yet. The read-only MT4 bridge must be installed and security-reviewed first.")
        print("No password was requested or stored.")
        return 3

    broker_name = input("Broker name (type any broker): ").strip()
    matches = locate_broker(broker_name)
    if matches:
        print("Broker matches:")
        for item in matches[:5]:
            print(f" - {item.profile.display_name} (match {item.confidence:.0%})")
    else:
        print("No directory match; continuing with the broker name you entered.")

    server_name = input("Exact server name from the terminal (demo/live): ").strip()
    login = input("Trading account login: ").strip()
    if not all((broker_name, server_name, login)):
        print("Broker, exact server and account login are required.")
        return 2
    environment = input("Account environment (demo/live/unknown): ").strip().lower()
    if environment not in {"demo", "live", "unknown"}:
        print("Environment must be demo, live or unknown.")
        return 2
    terminal_path = input("Terminal executable path (optional; press Enter to auto-detect): ").strip() or None

    secret = getpass("Broker password (hidden input; never sent to ChatGPT): ")
    if not secret:
        print("Password was empty; no credential was saved.")
        return 2

    vault = OSKeyringSecretProvider()
    credential_ref = _credential_ref(terminal.value, server_name, login)
    try:
        vault.store_secret(credential_ref, secret)
    except Exception as exc:
        secret = None
        print(f"Secure keychain storage failed; connection cancelled: {exc}")
        return 3
    secret = None

    config = BrokerConnectionConfig(
        terminal=terminal, broker_name=broker_name, server_name=server_name,
        login=login, credential_ref=credential_ref, terminal_path=terminal_path,
        account_label=environment,
    )
    adapters = {
        TerminalKind.MT5: MetaTrader5ReadOnlyAdapter(),
        TerminalKind.MT4: MT4ReadOnlyBridgeAdapter(),
    }
    service = BrokerHandshakeService(adapters)
    try:
        result = service.connect(config, vault)
    except Exception as exc:
        print(f"Handshake failed: {exc}")
        print("Credential remains in the OS keychain; remove it through your OS credential manager if no longer needed.")
        return 4

    print(f"Connection state: {result.state.value}")
    print(f"Broker: {broker_name}")
    print(f"Server: {server_name} ({environment})")
    print(f"Account: {_mask(login)}")
    if result.account:
        print(f"Currency: {result.account.currency}")
        print(f"Balance: {result.account.balance:.2f}")
        print(f"Equity: {result.account.equity:.2f}")
        print("Access mode: READ ONLY")
        print("No orders were submitted or modified.")
    print(result.message)
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; return conventional exit codes for console-script wrappers."""
    parser = argparse.ArgumentParser(prog="ict-smc-broker")
    parser.add_argument("command", choices=("connect",), nargs="?", default="connect")
    parser.parse_args(argv)
    try:
        return connect_interactive()
    except (EOFError, KeyboardInterrupt):
        print("\\nConnection cancelled; no further action was taken.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
