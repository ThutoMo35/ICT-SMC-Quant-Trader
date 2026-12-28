"""Read-only local development-agent discovery, never agent dispatch."""
from __future__ import annotations

import argparse
import http.client
import json
from pathlib import Path
import shutil

CATALOG = Path(__file__).resolve().parents[1] / "config" / "development_agent_sources.json"
MAX_RESPONSE = 256 * 1024
CLI = ("codex", "jarvis", "tradingagents", "opencode", "aider",
       "mini-swe-agent", "openhands", "cn", "ollama")


def local_json(port: int, path: str) -> dict | None:
    """Fixed loopback, GET only, bounded size, no redirect, proxy or auth."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        res = conn.getresponse()
        if res.status != 200:
            return None
        data = res.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            return None
        result = json.loads(data)
        return result if isinstance(result, dict) else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        conn.close()


def report(assistant_port: int = 8000, ollama_port: int = 11434) -> dict:
    if not all(type(p) is int and 1 <= p <= 65535 for p in (assistant_port, ollama_port)):
        raise ValueError("invalid local port")
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    spec = local_json(assistant_port, "/openapi.json")
    paths = spec.get("paths", {}) if isinstance(spec, dict) else {}
    if not isinstance(paths, dict):
        paths = {}
    # Distinguish services sharing the default port by known documented routes.
    jarvis = all(p in paths for p in ("/agents/status", "/llm/health", "/chat"))
    ultron = "/v1/ultron/reply/stream" in paths
    version = local_json(ollama_port, "/api/version")
    ollama = isinstance(version, dict) and isinstance(version.get("version"), str)
    return {
        "mode": catalog["mode"], "catalog": catalog["sources"],
        "cli_installed": {name: shutil.which(name) is not None for name in CLI},
        "local_http": {
            "ultron_jarvis_documented_routes": jarvis,
            "openultron_documented_route": ultron,
            "ollama_version_endpoint": ollama,
            "assistant_openapi_reachable": spec is not None,
        },
        "runtime_dispatch_verified": False,
        "broker_order_authority": False,
        "note": "Presence is not authentication, model readiness, or successful agent invocation. "
                "Check on the machine hosting the service; no secrets or model calls are made.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assistant-port", type=int, default=8000)
    parser.add_argument("--ollama-port", type=int, default=11434)
    args = parser.parse_args()
    print(json.dumps(report(args.assistant_port, args.ollama_port), indent=2))


if __name__ == "__main__":
    main()
