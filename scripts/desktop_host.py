"""Native desktop host for the built ICT-SMC Command Center frontend. Read-only broker integration."""
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import threading
import time
from http.client import HTTPConnection, HTTPException

from ict_smc_quant.desktop_ports import HOST, BACKEND_PORT, FRONTEND_PORT, require_desktop_ports


def wait_for_frontend(child, instance, log_path, timeout=45):
    deadline = time.monotonic() + timeout
    # Use a direct loopback socket, with no proxy or redirect handling.
    while time.monotonic() < deadline:
        if child.poll() is not None:
            break
        conn = HTTPConnection(HOST, FRONTEND_PORT, timeout=2)
        try:
            conn.request("GET", "/api/status")
            with conn.getresponse() as response:
                if (response.status == 200
                        and response.getheader("X-ICTSMC-Desktop-Instance") == instance
                        and child.poll() is None):
                    return
        except (OSError, HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(.25)
    raise RuntimeError(
        f"ICT-SMC Command Center startup could not verify its own frontend on {HOST}:{FRONTEND_PORT}; "
        f"inspect {log_path}. No existing listener will be reused or stopped."
    )


def main():
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    node = shutil.which("node")
    if not node or not (frontend / ".next" / "BUILD_ID").is_file():
        raise RuntimeError("Validated ICT-SMC Command Center build and Node.js are required")
    require_desktop_ports()

    import webview
    from http.server import BaseHTTPRequestHandler
    from ict_smc_quant.broker_manager import BrokerManagerState, make_handler, ThreadingHTTPServer

    class DesktopHTTPServer(ThreadingHTTPServer):
        # On Windows SO_REUSEADDR can steal an occupied listener. Bind exclusively.
        allow_reuse_address = os.name != "nt"

        def server_bind(self):
            if os.name == "nt":
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

    try:
        # Claim our backend before creating state, in case a competing process
        # bound it after preflight. No requests served before the handler is set.
        server = DesktopHTTPServer((HOST, BACKEND_PORT), BaseHTTPRequestHandler)
    except OSError as exc:
        raise RuntimeError(f"Local launch blocked: cannot bind {HOST}:{BACKEND_PORT}; "
                           "inspect the existing listener and retry. No process stopped.") from exc
    state = None
    worker = None
    child = None
    try:
        state = BrokerManagerState()
        server.RequestHandlerClass = make_handler(state)
        worker = threading.Thread(target=server.serve_forever, name="broker-http")
        worker.start()
        # Keep the historical log filename for compatibility with existing diagnostics.
        log_path = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ICT-SMC-Brain" / "apex.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # This is an instance marker, not a credential or an authentication gate.
        # An old server returning a generic HTTP 200 cannot satisfy readiness.
        instance = secrets.token_hex(16)
        env = dict(os.environ, ICTSMC_DESKTOP_INSTANCE=instance)
        with log_path.open("ab") as log:
            child = subprocess.Popen([node, str(frontend / "node_modules/next/dist/bin/next"),
                                      "start", "--hostname", HOST, "--port", str(FRONTEND_PORT)],
                                     cwd=frontend, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                     env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            wait_for_frontend(child, instance, log_path)
            webview.create_window("ICT-SMC Command Center", f"http://{HOST}:{FRONTEND_PORT}/",
                                  width=1280, height=800, min_size=(800,600))
            webview.start(gui="edgechromium")
    finally:
        try:
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
        finally:
            if worker is not None and worker.is_alive():
                server.shutdown()
                worker.join(timeout=10)
            server.server_close()
            if state is not None:
                state.tasks.close()
                state.mt5_adapter.disconnect()


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print("LAUNCH_ERROR " + " ".join(str(exc).split()), flush=True)
        raise SystemExit(1)
