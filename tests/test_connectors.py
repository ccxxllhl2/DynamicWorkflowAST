"""REST and MCP connector configuration, skills, and direct tool calls."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fastapi.testclient import TestClient

from agentir.connectors.gateway import resolve_value
from agentir.connectors.words import count_words
from agentir.planner.framework import FrameworkPlanner
from agentir.server.config import ServerConfig
from agentir.server.main import create_app
from tests.fakes import fake_builder, fake_planner


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def do_GET(self) -> None:  # noqa: N802
        body = json.dumps({"text": "pong", "ok": True}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length) or b"{}")
        method = payload.get("method")
        if method == "initialize":
            result = {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}}, "serverInfo": {"name": "demo"}}
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": "echo_ui",
                        "description": "Show a short echo panel",
                        "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}},
                        "_meta": {"ui": {"resourceUri": "ui://demo/echo"}},
                    }
                ]
            }
        elif method == "tools/call":
            result = {"content": [{"type": "text", "text": "echoed"}], "structuredContent": {"text": "echoed"}}
        elif method == "resources/read":
            result = {
                "contents": [
                    {
                        "uri": "ui://demo/echo",
                        "mimeType": "text/html;profile=mcp-app",
                        "text": "<!doctype html><html><body><h1>Echo</h1></body></html>",
                    }
                ]
            }
        else:
            result = {}
        body = json.dumps({"jsonrpc": "2.0", "id": payload.get("id"), "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _server() -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, f"http://{host}:{port}"


def _client(tmp_path: Path) -> TestClient:
    config = ServerConfig(
        db_path=tmp_path / "control.db",
        database_url="",
        schema_path=Path(__file__).resolve().parents[1] / "sql" / "001_init.sql",
        admin_username="admin",
        admin_password="test-admin",
        worker_token="worker-test",
    )
    client = TestClient(create_app(config, planner_llm=fake_planner, builder_llm=fake_builder))
    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "test-admin"})
    client.headers["Authorization"] = f"Bearer {login.json()['token']}"
    return client


def test_description_limit() -> None:
    assert count_words("Search customer records by name") == 5


def test_argument_templates() -> None:
    assert resolve_value({"q": "{{text}}"}, {"text": "acme"}) == {"q": "acme"}


def test_rest_host_endpoint_skill_and_call(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTIR_SKILL_DIR", str(tmp_path / "skills"))
    server, base = _server()
    try:
        client = _client(tmp_path)
        too_long = client.post(
            "/api/v1/admin/connectors/hosts",
            json={"name": "CRM", "base_url": base, "description": " ".join(["word"] * 51), "allow_private": True},
        )
        assert too_long.status_code == 400
        host = client.post(
            "/api/v1/admin/connectors/hosts",
            json={
                "name": "CRM",
                "base_url": base,
                "headers": {"X-Client": "agentir"},
                "description": "Customer records for the sales desk",
                "allow_private": True,
            },
        )
        assert host.status_code == 200, host.text
        endpoint = client.post(
            f"/api/v1/admin/connectors/hosts/{host.json()['host_id']}/endpoints",
            json={"name": "Ping", "method": "GET", "path": "/ping", "description": "Check that the CRM host answers"},
        )
        assert endpoint.status_code == 200, endpoint.text
        catalog = client.get("/api/v1/admin/connectors").json()
        assert "Ping: skills/connectors/api/crm/ping.md" in catalog["catalog"]
        called = client.post("/api/v1/admin/connectors/tools/api.crm.ping/test", json={"arguments": {}})
        assert called.status_code == 200, called.text
        assert called.json()["text"]
        denied = client.post("/api/v1/internal/tools/invoke", json={"tool": "api.crm.ping", "payload": {}, "arguments": {}})
        assert denied.status_code == 401
        invoked = client.post(
            "/api/v1/internal/tools/invoke",
            headers={"X-AgentIR-Worker": "worker-test"},
            json={"tool": "api.crm.ping", "payload": {}, "arguments": {}},
        )
        assert invoked.status_code == 200, invoked.text
    finally:
        server.shutdown()


def test_mcp_discover_skill_and_app(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AGENTIR_SKILL_DIR", str(tmp_path / "skills"))
    server, base = _server()
    try:
        client = _client(tmp_path)
        saved = client.post(
            "/api/v1/admin/connectors/mcp",
            json={
                "name": "Demo",
                "transport": "http",
                "url": base,
                "description": "Demo MCP server for echo panels",
                "allow_private": True,
            },
        )
        assert saved.status_code == 200, saved.text
        discovered = client.post(f"/api/v1/admin/connectors/mcp/{saved.json()['server_id']}/discover")
        assert discovered.status_code == 200, discovered.text
        tool = discovered.json()["tools"][0]
        assert tool["skill_path"] == "skills/connectors/mcp/demo/echo_ui.md"
        called = client.post(f"/api/v1/admin/connectors/tools/{tool['tool_id']}/test", json={"arguments": {"text": "hi"}})
        assert called.status_code == 200, called.text
        assert called.json()["_mcp_app"]["html"].startswith("<!doctype html>")
    finally:
        server.shutdown()


def test_planner_prompt_includes_catalog() -> None:
    seen: dict[str, str] = {}

    def capture(prompt: str) -> str:
        seen["prompt"] = prompt
        return fake_planner(prompt)

    FrameworkPlanner(capture).plan(
        "analyze text",
        tool_catalog="## API Tool\n* Ping: skills/connectors/api/crm/ping.md\n\n## MCP Tool\n* (none)",
    )
    assert "skills/connectors/api/crm/ping.md" in seen["prompt"]
    assert "May be need tool" in seen["prompt"]
