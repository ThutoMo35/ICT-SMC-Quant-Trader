"""Native desktop host for the built APEX frontend. Read-only broker integration."""
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import urllib.request

def main():
    import webview
    from ict_smc_quant.broker_manager import BrokerManagerState, make_handler, ThreadingHTTPServer
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    node = shutil.which("node")
    if not node or not (frontend / ".next" / "BUILD_ID").is_file():
        raise RuntimeError("Validated APEX build and Node.js are required")
    state = BrokerManagerState()
    server = ThreadingHTTPServer(("127.0.0.1", 8765), make_handler(state))
    worker = threading.Thread(target=server.serve_forever, name="broker-http")
    child = None
    worker.start()
    try:
        log_path = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ICT-SMC-Brain" / "apex.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("ab") as log:
            child = subprocess.Popen([node, str(frontend / "node_modules/next/dist/bin/next"), "start", "--hostname", "127.0.0.1", "--port", "8766"], cwd=frontend, stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            deadline = time.monotonic() + 45
            while True:
                if child.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("APEX startup failed; inspect apex.log")
                try:
                    with urllib.request.urlopen("http://127.0.0.1:8766/api/status", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.25)
            webview.create_window("ICT-SMC Quant Trader", "http://127.0.0.1:8766/", width=1280, height=800, min_size=(800,600))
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
            server.shutdown()
            server.server_close()
            worker.join(timeout=10)
            state.tasks.close()
            state.mt5_adapter.disconnect()

if __name__ == "__main__":
    main()
