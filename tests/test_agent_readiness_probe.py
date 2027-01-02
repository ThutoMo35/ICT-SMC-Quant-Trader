import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts" / "agent_readiness_probe.py"
spec = importlib.util.spec_from_file_location("agent_readiness_probe", PATH)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class AgentReadinessTests(unittest.TestCase):
    def test_missing_services_do_not_imply_connection(self):
        with patch.object(probe, "local_json", return_value=None), patch.object(probe.shutil, "which", return_value=None):
            result = probe.report()
        assert not any(result["local_http"].values())
        assert not any(result["cli_installed"].values())
        assert result["broker_order_authority"] is False
        assert result["runtime_dispatch_verified"] is False
        assert len(result["catalog"]) == 14
        official = next(s for s in result["catalog"] if s["repository"] == "anthropics/skills")
        assert len(official["reviewed_skills"]) == 8


    def test_route_identity_and_cli_presence_are_not_dispatch(self):
        def fixture(port, path):
            if path == "/openapi.json":
                return {"paths": {"/agents/status": {}, "/llm/health": {}, "/chat": {}}}
            return {"version": "test"}
        with patch.object(probe, "local_json", side_effect=fixture), patch.object(probe.shutil, "which", return_value="test"):
            result = probe.report()
        assert result["local_http"]["ultron_jarvis_documented_routes"]
        assert not result["local_http"]["openultron_documented_route"]
        assert result["local_http"]["ollama_version_endpoint"]
        assert result["runtime_dispatch_verified"] is False


    def test_unrelated_schema_is_not_jarvis(self):
        with patch.object(probe, "local_json", return_value={"paths": []}):
            result = probe.report()
        assert not result["local_http"]["ultron_jarvis_documented_routes"]
        assert not result["local_http"]["openultron_documented_route"]


    def test_invalid_ports_rejected(self):
        try:
            probe.report(0)
        except ValueError:
            return
        raise AssertionError("invalid port was accepted")

if __name__ == "__main__":
    unittest.main()
