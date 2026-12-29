"""Read-only diagnostics for the fixed loopback desktop endpoints."""
import os
import socket
import subprocess

HOST = "127.0.0.1"
BACKEND_PORT = 8765
FRONTEND_PORT = 8766


def _windows_listener_details():
    if os.name != "nt":
        return ""
    # Only inspect local listener ownership; never terminate/reconfigure it.
    command = (
        "Get-NetTCPConnection -LocalPort 8765,8766 -State Listen "
        "-ErrorAction SilentlyContinue | ForEach-Object { "
        "$p=Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue; "
        "[PSCustomObject]@{Port=$_.LocalPort; PID=$_.OwningProcess; "
        "Process=$p.ProcessName} } | Format-Table -AutoSize | Out-String"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, errors="replace", timeout=5, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def require_desktop_ports():
    """Probe both bind addresses together, before starting either component.

    A successful probe is not a reservation: startup must also check its own
    bind and frontend identity. No connections to existing listeners are made.
    """
    from contextlib import ExitStack
    failures = []
    with ExitStack() as stack:
        for port in (BACKEND_PORT, FRONTEND_PORT):
            try:
                sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
                if os.name == "nt":
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((HOST, port))
            except OSError as exc:
                failures.append(f"{HOST}:{port} (OS error {exc.winerror if getattr(exc, 'winerror', None) else exc.errno})")
    if failures:
        detail = _windows_listener_details()
        message = (
            "Local launch blocked: cannot bind " + ", ".join(failures) + ". "
            "Close only a known conflicting application yourself and retry; "
            "no existing process was stopped. Both fixed loopback ports must be available."
        )
        if detail:
            message += "\nObserved Windows listeners (ownership may change):\n" + detail
        raise RuntimeError(message)


def main():
    try:
        require_desktop_ports()
    except RuntimeError as exc:
        print(str(exc), flush=True)
        return 1
    print(f"Local port preflight passed: {HOST}:{BACKEND_PORT}, {HOST}:{FRONTEND_PORT}; no application started.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
