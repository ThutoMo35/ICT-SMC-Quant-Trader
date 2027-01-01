"""Broker discovery and read-only terminal handshakes.

Passwords are resolved from a user-controlled secret vault at connection time.
They are never part of a serializable config, log record, or persisted contract.
This module intentionally exposes no order-placement or trade-modification API.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping, Protocol, Sequence
from .broker_detection import account_detection,symbol_detection
from .mt5_diagnostics import error_code, error_guidance


class TerminalKind(str, Enum):
    MT4 = "mt4"
    MT5 = "mt5"


class ConnectionState(str, Enum):
    DISCOVERED = "discovered"
    NEEDS_SERVER_SELECTION = "needs_server_selection"
    READY = "ready"
    CONNECTED_READ_ONLY = "connected_read_only"
    DISCONNECTED = "disconnected"
    ERROR = "error"


class BrokerHandshakeError(RuntimeError):
    """Controlled local guidance; never accepts raw SDK exception text."""

    _MESSAGES = {
        "package_unavailable": "MT5 bridge unavailable: install the 'mt5' optional extra on the Windows machine running the MetaTrader 5 terminal",
        "live_disabled": "Live account pairing is disabled in this release",
        "login_mismatch": "MT5 returned a different account login; connection rejected",
        "server_mismatch": "Connected server does not match the selected server",
        "demo_unverified": "Selected demo profile but MT5 reports a non-demo or unknown account mode",
        "mt4_unavailable": "MT4 handshake is not yet available. Install and pair the local read-only MT4 bridge before attempting a connection.",
        "discovery_unverified": "Terminal/account connectivity or identity changed during read-only pairing; connection rejected. Run diagnose and verify the selected terminal.",
        "disconnect_unconfirmed": "Read-only disconnect could not be confirmed. Check the local terminal before retrying.",
    }

    def __init__(self, reason: str, code: int | None = None):
        code = code if type(code) is int else None
        if reason == "ipc_failed":
            message = f"MT5 handshake failed ({code}). {error_guidance(code)}"
        elif reason == "account_unavailable":
            message = f"MT5 connected but account_info unavailable ({code})"
        else:
            message = self._MESSAGES.get(reason, "Read-only broker handshake unavailable.")
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class BrokerProfile:
    broker_id: str
    display_name: str
    aliases: tuple[str, ...]
    website: str | None = None


# Brand hints only: the broker terminal remains authoritative for server selection.
BROKER_DIRECTORY: tuple[BrokerProfile, ...] = (
    BrokerProfile("metaquotes_demo", "MetaQuotes Demo", ("MetaQuotes", "MetaQuotes-Demo")),
    BrokerProfile("ic_markets", "IC Markets", ("icmarkets", "international capital markets")),
    BrokerProfile("pepperstone", "Pepperstone", ("pepper stone",)),
    BrokerProfile("exness", "Exness", ("exness group",)),
    BrokerProfile("xm", "XM", ("trading point", "xm global")),
    BrokerProfile("fp_markets", "FP Markets", ("first prudential markets",)),
    BrokerProfile("oanda", "OANDA", ()),
    BrokerProfile("forex_com", "FOREX.com", ("gain capital", "forex com")),
    BrokerProfile("avatrade", "AvaTrade", ("ava trade",)),
    BrokerProfile("tickmill", "Tickmill", ()),
    BrokerProfile("hfm", "HFM", ("hotforex", "hot forex")),
    BrokerProfile("deriv", "Deriv", ("binary.com",)),
    BrokerProfile("vantage", "Vantage", ("vantage markets",)),
    BrokerProfile("roboforex", "RoboForex", ("robo forex",)),
)


@dataclass(frozen=True, slots=True)
class BrokerMatch:
    profile: BrokerProfile
    confidence: float
    matched_alias: str


def locate_broker(query: str, directory: Sequence[BrokerProfile] = BROKER_DIRECTORY) -> tuple[BrokerMatch, ...]:
    """Resolve a typed broker name to ranked brand hints; never guesses a server."""
    q = " ".join(query.casefold().replace("_", " ").replace("-", " ").split())
    if not q:
        return ()
    matches: list[BrokerMatch] = []
    for profile in directory:
        names = (profile.display_name, *profile.aliases)
        normalized = [(name, " ".join(name.casefold().replace("_", " ").replace("-", " ").split()))
                      for name in names]
        exact = [(original, candidate) for original, candidate in normalized if candidate == q]
        partial = [(original, candidate) for original, candidate in normalized
                   if candidate and (candidate in q or q in candidate)]
        selected = exact[0] if exact else partial[0] if partial else None
        if selected:
            confidence = 1.0 if exact else min(0.95, 0.65 + 0.25 * len(selected[1]) / max(len(q), 1))
            matches.append(BrokerMatch(profile, confidence, selected[0]))
    return tuple(sorted(matches, key=lambda item: item.confidence, reverse=True))


@dataclass(frozen=True, slots=True)
class BrokerConnectionConfig:
    terminal: TerminalKind
    broker_name: str
    server_name: str
    login: str
    credential_ref: str
    terminal_path: str | None = None
    account_label: str | None = None

    def __post_init__(self) -> None:
        for name in ("broker_name", "server_name", "login", "credential_ref"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} is required")
        if self.terminal_path is not None and not self.terminal_path.strip():
            raise ValueError("terminal_path cannot be blank")


@dataclass(frozen=True, slots=True)
class TerminalDiscovery:
    terminal: TerminalKind
    installed: bool
    terminal_path: str | None
    broker_name: str | None
    server_name: str | None
    logged_in: bool
    details: str
    # Point-in-time connected discovery; installation inventory leaves these unknown.
    account_login: str | None = field(default=None, repr=False)
    account_mode: str | None = None
    broker_connected: bool | None = None


def _local_terminal_discovery(terminal: TerminalKind) -> TerminalDiscovery:
    """Compatibility projection of the full multi-instance inventory.
    Do not silently pick an executable among multiple matching paths.
    """
    from .terminal_inventory import discover_terminals
    inventory = discover_terminals()
    rows = [r for r in inventory["terminals"] if r["platform"] == terminal.value.upper()]
    paths = {r["executable_path"] for r in rows if r["executable_path"]}
    single = next(iter(paths)) if len(paths)==1 else None
    if rows:
        details = (f"{len(rows)} local {terminal.value.upper()} terminal record(s) detected. "
                   "Broker/account not paired; choose the exact instance before connecting.")
    else:
        details = (f"No {terminal.value.upper()} installation confirmed; inventory {inventory['status']}. "
                   "Read-only bridge not installed or not verified.")
    return TerminalDiscovery(terminal,bool(rows),single,None,None,False,details)


@dataclass(frozen=True, slots=True)
class BrokerAccountSnapshot:
    terminal: TerminalKind
    broker_name: str
    server_name: str
    login: str
    currency: str
    balance: float
    equity: float
    margin_free: float
    leverage: int
    connected: bool
    trading_allowed: bool
    observed_at_utc: str
    account_mode: str = "unknown"
    broker_detection: dict | None = None


@dataclass(frozen=True, slots=True)
class HandshakeResult:
    state: ConnectionState
    terminal: TerminalKind
    broker_matches: tuple[BrokerMatch, ...]
    discovery: TerminalDiscovery | None
    account: BrokerAccountSnapshot | None
    message: str


class SecretProvider(Protocol):
    """User-controlled OS keychain/vault; implementations must not log secrets."""
    def get_secret(self, credential_ref: str) -> str: ...


class OSKeyringSecretProvider:
    """Store and retrieve broker passwords through the host OS keychain.

    The UI should call store_secret only after an explicit user action. The
    credential_ref is a non-secret opaque key; passwords never enter config
    objects or logs. Refuses null/fail keyring backends.
    """
    SERVICE_NAME = "ict-smc-quant-trader"

    def __init__(self, keyring_module=None, *, require_native=False) -> None:
        self._keyring_module = keyring_module
        self._require_native = require_native

    def _keyring(self):
        if self._keyring_module is None:
            try:
                import keyring
            except ImportError as exc:
                raise RuntimeError("Install the 'broker' optional extra for OS keychain support") from exc
            self._keyring_module = keyring
        backend = self._keyring_module.get_keyring()
        if getattr(backend, "priority", 0) <= 0:
            raise RuntimeError("No secure OS keychain backend is available; refusing plaintext fallback")
        if self._require_native and type(backend).__module__ not in {
            "keyring.backends.Windows", "keyring.backends.macOS",
            "keyring.backends.SecretService", "keyring.backends.kwallet",
            "keyring.backends.libsecret",
        }:
            # Positive priority alone does not rule out a third-party plaintext
            # backend or a chainer that can fall back to one.
            raise RuntimeError("No recognized native OS keychain available")
        return self._keyring_module

    def find_secret(self, credential_ref: str) -> str | None:
        if not credential_ref.strip():
            raise ValueError("credential_ref is required")
        return self._keyring().get_password(self.SERVICE_NAME, credential_ref)

    def store_secret(self, credential_ref: str, secret: str) -> None:
        if not credential_ref.strip() or not secret:
            raise ValueError("credential_ref and secret are required")
        self._keyring().set_password(self.SERVICE_NAME, credential_ref, secret)

    def get_secret(self, credential_ref: str) -> str:
        if not credential_ref.strip():
            raise ValueError("credential_ref is required")
        secret = self.find_secret(credential_ref)
        if not secret:
            raise RuntimeError("No saved broker credential exists for this reference")
        return secret

    def delete_secret(self, credential_ref: str) -> None:
        if not credential_ref.strip():
            raise ValueError("credential_ref is required")
        self._keyring().delete_password(self.SERVICE_NAME, credential_ref)


class ReadOnlyBrokerAdapter(Protocol):
    terminal: TerminalKind
    def discover(self) -> TerminalDiscovery: ...
    def connect_read_only(self, config: BrokerConnectionConfig,
                          secret_provider: SecretProvider) -> BrokerAccountSnapshot: ...
    def disconnect(self) -> None: ...


class MetaTrader5ReadOnlyAdapter:
    """Official MT5 Python bridge; requires a supported Windows terminal host.

    Only terminal initialization and account metadata reads are exposed. There
    is deliberately no order_send or trade-modification method in this adapter.
    """
    terminal = TerminalKind.MT5

    def __init__(self) -> None:
        self._mt5 = None
        self._connected = False

    def _library(self):
        if self._mt5 is None:
            try:
                import MetaTrader5 as mt5
            except ImportError as exc:
                raise BrokerHandshakeError("package_unavailable") from exc
            self._mt5 = mt5
        return self._mt5

    def discover(self) -> TerminalDiscovery:
        if not self._connected:
            return _local_terminal_discovery(self.terminal)
        mt5 = self._library()
        info = mt5.terminal_info()
        if info is None:
            code = error_code(mt5)
            return TerminalDiscovery(self.terminal, False, None, None, None, False,
                                     f"MT5 terminal not detected ({code}). {error_guidance(code)}")
        account = mt5.account_info()
        return TerminalDiscovery(
            self.terminal, True, getattr(info, "path", None),
            getattr(account, "company", None) if account else None,
            getattr(account, "server", None) if account else None,
            account is not None,
            "Detected terminal; account metadata is read-only.",
            account_login=str(getattr(account, "login", "")) if account is not None else None,
            account_mode=account_detection(mt5, account)["account_mode"] if account is not None else None,
            broker_connected=getattr(info, "connected", False) is True,
        )

    def connect_read_only(self, config: BrokerConnectionConfig,
                          secret_provider: SecretProvider) -> BrokerAccountSnapshot:
        if config.account_label == "live":
            raise BrokerHandshakeError("live_disabled")
        if config.server_name.strip().casefold() in {"demo", "live", "unknown"}:
            raise ValueError("Enter the exact server name shown in MT5, not an account environment label.")
        mt5 = self._library()
        password = secret_provider.get_secret(config.credential_ref)
        kwargs = {"login": int(config.login), "password": password, "server": config.server_name}
        args = (config.terminal_path,) if config.terminal_path else ()
        try:
            if not mt5.initialize(*args, **kwargs):
                code = error_code(mt5)
                raise BrokerHandshakeError("ipc_failed", code)
            account = mt5.account_info()
            if account is None:
                raise BrokerHandshakeError("account_unavailable", error_code(mt5))
            if str(account.login) != str(config.login):
                raise BrokerHandshakeError("login_mismatch")
            if str(account.server).casefold() != config.server_name.casefold():
                raise BrokerHandshakeError("server_mismatch")
            from datetime import datetime, timezone
            detection=account_detection(mt5,account)
            account_mode=detection["account_mode"]
            if config.account_label == "demo" and account_mode != "demo":
                raise BrokerHandshakeError("demo_unverified")
            if config.account_label == "live":
                raise BrokerHandshakeError("live_disabled")
            self._connected = True
            return BrokerAccountSnapshot(
                terminal=self.terminal, broker_name=str(account.company),
                server_name=str(account.server), login=str(account.login),
                currency=str(account.currency), balance=float(account.balance),
                equity=float(account.equity), margin_free=float(account.margin_free),
                leverage=int(account.leverage), connected=True,
                trading_allowed=bool(getattr(account, "trade_allowed", False)),
                observed_at_utc=datetime.now(timezone.utc).isoformat(),
                account_mode=account_mode,broker_detection=detection,
            )
        except (Exception, KeyboardInterrupt):
            self._connected = False
            try:
                mt5.shutdown()
            except (Exception, KeyboardInterrupt):
                # Preserve an explicit cleanup failure rather than implying
                # that the bridge was certainly released.
                raise BrokerHandshakeError("disconnect_unconfirmed") from None
            raise
        finally:
            kwargs.pop("password", None)
            password = None  # Best-effort reference release; Python cannot guarantee zeroization.

    def inspect_symbol(self, symbol, config):
        if not self._connected or not isinstance(symbol,str) or not symbol.strip() or len(symbol)>80:
            raise ValueError("Connected demo account and exact symbol required")
        mt5=self._library()
        def scope():
            a=mt5.account_info()
            return (a is not None and str(a.login)==config.login and str(a.server).casefold()==config.server_name.casefold()
                    and account_detection(mt5,a)["account_mode"]=="demo")
        if not scope():raise ValueError("Account identity or mode changed")
        result=symbol_detection(mt5,mt5.symbol_info(symbol))
        if result["symbol"]!=symbol or not scope():raise ValueError("Symbol or account scope changed")
        return result

    def disconnect(self) -> None:
        if self._mt5 is not None and self._connected:
            self._mt5.shutdown()
        self._connected = False


class MT4ReadOnlyBridgeAdapter:
    """MT4 fails closed until a separately installed local read-only EA bridge exists."""
    terminal = TerminalKind.MT4

    def discover(self) -> TerminalDiscovery:
        return _local_terminal_discovery(self.terminal)

    def connect_read_only(self, config: BrokerConnectionConfig,
                          secret_provider: SecretProvider) -> BrokerAccountSnapshot:
        raise BrokerHandshakeError("mt4_unavailable")

    def disconnect(self) -> None:
        return None


class BrokerHandshakeService:
    """Broker-name matching plus terminal discovery; server selection is explicit."""
    def __init__(self, adapters: Mapping[TerminalKind, ReadOnlyBrokerAdapter]) -> None:
        self._adapters = dict(adapters)

    def discover(self, terminal: TerminalKind, broker_query: str = "") -> HandshakeResult:
        adapter = self._adapters[terminal]
        matches = locate_broker(broker_query) if broker_query else ()
        discovery = adapter.discover()
        if not discovery.installed:
            return HandshakeResult(ConnectionState.DISCONNECTED, terminal, matches,
                                   discovery, None, discovery.details)
        if discovery.server_name and discovery.logged_in:
            return HandshakeResult(ConnectionState.READY, terminal, matches,
                                   discovery, None,
                                   "Terminal detected. Confirm broker/server and account before read-only handshake.")
        return HandshakeResult(ConnectionState.NEEDS_SERVER_SELECTION, terminal, matches,
                               discovery, None,
                               "Terminal detected. Select the exact broker server from the terminal's server list.")

    def connect(self, config: BrokerConnectionConfig, secret_provider: SecretProvider) -> HandshakeResult:
        adapter = self._adapters[config.terminal]
        matches = locate_broker(config.broker_name)
        account = adapter.connect_read_only(config, secret_provider)
        # The initial account and subsequent terminal discovery must still agree.
        # A failed second observation is not a successful read-only pairing.
        try:
            discovery = adapter.discover()
            if not (
                account.connected is True and account.terminal == config.terminal
                and account.login == config.login
                and account.server_name.casefold() == config.server_name.casefold()
                and (config.account_label != "demo" or account.account_mode == "demo")
                and discovery.terminal == config.terminal and discovery.installed is True
                and discovery.logged_in is True and discovery.broker_connected is True
                and discovery.account_login == account.login
                and discovery.account_mode == account.account_mode
                and isinstance(discovery.server_name, str)
                and discovery.server_name.casefold() == account.server_name.casefold()
            ):
                raise BrokerHandshakeError("discovery_unverified")
            return HandshakeResult(ConnectionState.CONNECTED_READ_ONLY, config.terminal,
                                   matches, discovery, account,
                                   "Read-only broker handshake completed. No trading operation was performed.")
        except BaseException:
            # The service owns a successful adapter initialization until the
            # verified handshake is returned; release it on every failed discovery.
            try:
                adapter.disconnect()
            except (Exception, KeyboardInterrupt):
                raise BrokerHandshakeError("disconnect_unconfirmed") from None
            raise

    def disconnect(self, terminal: TerminalKind) -> None:
        self._adapters[terminal].disconnect()
