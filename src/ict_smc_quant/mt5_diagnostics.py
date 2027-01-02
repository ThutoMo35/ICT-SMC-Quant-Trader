"""Local diagnostic evidence, never broker execution or account authorization."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import platform
import struct


ERROR_GUIDANCE = {
    -10005: "IPC timeout: open the MT5 desktop terminal and sign into the demo account there. "
            "Run diagnose with its exact executable path under the same Windows user/session. "
            "If the credential-free probe also fails, compare package/build compatibility and diagnose-mcp; "
            "no automatic retry or account switch.",
    -10003: "IPC initialization failed: verify the exact terminal executable and same Windows session.",
    -5: "Unsupported version: compare terminal build and official MetaTrader5 package compatibility.",
    -6: "Authorization failed: verify the exact server, login and demo password in the terminal.",
    -2: "Invalid parameters: verify the exact terminal path and the account fields.",
}


def error_code(mt5) -> int | None:
    try:
        code = mt5.last_error()[0]
        return code if type(code) is int else None
    except Exception:
        return None


def error_guidance(code: int | None) -> str:
    return ERROR_GUIDANCE.get(code, "MT5 connection unavailable. Run the credential-free diagnose command.")


@dataclass(frozen=True)
class IPCDiagnostic:
    status: str
    python_version: str
    python_bits: int
    package_version: str | None = None
    error_code: int | None = None
    terminal_build: int | None = None
    broker_connected: bool = False
    demo_account: bool = False
    guidance: str = ""
    order_authority: bool = False

    def as_dict(self):
        return asdict(self)


def diagnose_ipc(*, terminal_path: str | None = None, timeout_ms: int = 15000,
                 mt5=None) -> IPCDiagnostic:
    """One bounded initialize attempt, no credentials, no login or trading calls.

    Intended for the standalone CLI, not a process with an active adapter.
    Account identifiers, account values and raw error strings are never emitted.
    """
    if not 1000 <= timeout_ms <= 60000:
        raise ValueError("timeout must be between 1000 and 60000 milliseconds")
    base = {"python_version": platform.python_version(), "python_bits": struct.calcsize("P") * 8}
    if mt5 is None:
        try:
            import MetaTrader5 as mt5
        except (ImportError, OSError):
            return IPCDiagnostic("package_unavailable", **base, guidance="Install the official MT5 package in a supported Windows Python environment.")
    base["package_version"] = str(getattr(mt5, "__version__", "unknown"))
    try:
        args = (terminal_path,) if terminal_path else ()
        if not mt5.initialize(*args, timeout=timeout_ms):
            code = error_code(mt5)
            return IPCDiagnostic("ipc_failed", **base, error_code=code, guidance=error_guidance(code))
        version = mt5.version()
        build = version[1] if isinstance(version, (tuple, list)) and len(version) > 1 and type(version[1]) is int else None
        terminal = mt5.terminal_info()
        account = mt5.account_info()
        connected = bool(terminal is not None and getattr(terminal, "connected", False))
        demo_constant = getattr(mt5, "ACCOUNT_TRADE_MODE_DEMO", None)
        demo = bool(account is not None and demo_constant is not None and getattr(account, "trade_mode", None) == demo_constant)
        status = "ipc_demo_ready" if connected and demo else "ipc_connected_account_unverified"
        return IPCDiagnostic(status, **base, terminal_build=build, broker_connected=connected,
                             demo_account=demo, guidance="Read-only IPC evidence only; complete the exact-account pairing before broker checks.")
    except Exception:
        # Exception text may contain OS paths or secrets. Only a numeric code crosses the diagnostic boundary.
        code = error_code(mt5)
        return IPCDiagnostic("ipc_failed", **base, error_code=code, guidance=error_guidance(code))
    finally:
        try:
            mt5.shutdown()
        except Exception:
            pass
