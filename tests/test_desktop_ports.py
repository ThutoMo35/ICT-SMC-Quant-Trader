import importlib.util
from contextlib import ExitStack
from pathlib import Path
import socket
import os
import subprocess
import sys
import types

import pytest


def load_host():
    path = Path(__file__).resolve().parents[1] / "scripts" / "desktop_host.py"
    spec = importlib.util.spec_from_file_location("desktop_host_test", path)
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    return host


@pytest.mark.parametrize("ports", [(8765,), (8766,), (8765, 8766)])
def test_collision_blocks_host_before_state_or_child(tmp_path, monkeypatch, ports):
    host = load_host()
    from ict_smc_quant import broker_manager, desktop_ports
    # Exercise the same diagnostic-child boundary on POSIX, too. Windows runs
    # the actual bounded read-only process-owner lookup.
    if os.name != "nt":
        monkeypatch.setattr(desktop_ports, "_windows_listener_details",
            lambda: subprocess.run([sys.executable, "-c", "print('fixture listener')"],
                                   capture_output=True, text=True, timeout=5, check=True).stdout.strip())
    (tmp_path / "frontend" / ".next").mkdir(parents=True)
    (tmp_path / "frontend" / ".next" / "BUILD_ID").write_text("fixture")
    monkeypatch.setattr(host, "__file__", str(tmp_path / "scripts" / "desktop_host.py"))
    monkeypatch.setattr(host.shutil, "which", lambda _: "node")
    monkeypatch.setitem(sys.modules, "webview", types.SimpleNamespace())
    monkeypatch.setattr(broker_manager, "BrokerManagerState",
                        lambda: pytest.fail("broker state started with occupied port"))
    # Patch only the host reference, not the shared subprocess module.
    # The diagnostic is allowed to inspect the listener without starting APEX.
    monkeypatch.setattr(host, "subprocess", types.SimpleNamespace(
        Popen=lambda *a, **k: pytest.fail("APEX child started with occupied port")))
    with ExitStack() as stack:
        listeners = []
        for port in ports:
            listener = stack.enter_context(socket.socket())
            listener.bind(("127.0.0.1", port))
            listener.listen()
            listeners.append(listener)
        with pytest.raises(RuntimeError, match="Local launch blocked") as error:
            host.main()
        for port in ports:
            assert str(port) in str(error.value)
        if os.name != "nt":
            assert "fixture listener" in str(error.value)
        # The unrelated listeners remain usable; the host must never stop them.
        for port, listener in zip(ports, listeners):
            with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
                with listener.accept()[0] as accepted:
                    client.shutdown(socket.SHUT_WR)
                    assert accepted.recv(1) == b""


@pytest.mark.parametrize("marker,success", [(None, False), ("old-instance", False), ("our-instance", True)])
def test_readiness_requires_own_frontend_marker(monkeypatch, tmp_path, marker, success):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    host = load_host()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            if marker:
                self.send_header("X-ICTSMC-Desktop-Instance", marker)
            self.end_headers()
        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setattr(host, "FRONTEND_PORT", server.server_port)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            child = types.SimpleNamespace(poll=lambda: None)
            if success:
                host.wait_for_frontend(child, "our-instance", tmp_path / "log", timeout=.5)
            else:
                with pytest.raises(RuntimeError, match="could not verify its own frontend"):
                    host.wait_for_frontend(child, "our-instance", tmp_path / "log", timeout=.1)
        finally:
            server.shutdown()
            thread.join(timeout=2)


def test_cli_free_and_conflicting_ports(monkeypatch, capsys):
    from ict_smc_quant import desktop_ports
    # Private ephemeral endpoints, not a real application.
    with socket.socket() as listener, socket.socket() as other:
        listener.bind(("127.0.0.1", 0))
        other.bind(("127.0.0.1", 0))
        taken, free = listener.getsockname()[1], other.getsockname()[1]
        other.close()
        monkeypatch.setattr(desktop_ports, "BACKEND_PORT", taken)
        monkeypatch.setattr(desktop_ports, "FRONTEND_PORT", free)
        monkeypatch.setattr(desktop_ports, "_windows_listener_details", lambda: "fixture PID 12")
        listener.listen()
        assert desktop_ports.main() == 1
        assert f"127.0.0.1:{taken}" in capsys.readouterr().out
    assert desktop_ports.main() == 0
    assert "no application started" in capsys.readouterr().out

@pytest.mark.parametrize("outcome", ["success", "timeout", "failed", "missing"])
def test_windows_listener_lookup_bounded_and_best_effort(monkeypatch, outcome):
    from ict_smc_quant import desktop_ports
    calls = []
    def run(args, **kwargs):
        calls.append((args, kwargs))
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(args, 5)
        if outcome == "missing":
            raise FileNotFoundError("fixture")
        return types.SimpleNamespace(
            returncode=0 if outcome == "success" else 1,
            stdout=" Port PID Process\n 8766 123 old-service\n")
    monkeypatch.setattr(desktop_ports, "os", types.SimpleNamespace(name="nt"))
    monkeypatch.setattr(desktop_ports, "subprocess", types.SimpleNamespace(
        run=run, SubprocessError=subprocess.SubprocessError, CREATE_NO_WINDOW=0))
    result = desktop_ports._windows_listener_details()
    assert ("8766 123 old-service" in result) if outcome == "success" else result == ""
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args[:4] == ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
    assert "Get-NetTCPConnection -LocalPort 8765,8766 -State Listen" in args[4]
    assert "Get-Process" in args[4] and "Stop-Process" not in args[4]
    assert kwargs["timeout"] == 5 and kwargs["capture_output"] is True


def test_desktop_readiness_error_uses_own_product_identity(tmp_path):
    host=load_host()
    child=types.SimpleNamespace(poll=lambda:1)
    with pytest.raises(RuntimeError,match="ICT-SMC Command Center startup could not verify"):
        host.wait_for_frontend(child,"fixture",tmp_path/"log",timeout=.1)
