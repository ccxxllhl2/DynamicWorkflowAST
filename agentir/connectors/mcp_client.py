"""Minimal MCP client for Streamable HTTP and legacy SSE."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin

import httpx

PROTOCOL_VERSION = "2025-03-26"


class McpError(RuntimeError):
    pass


def _headers(extra: dict[str, str], session_id: str = "") -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
    }
    headers.update({str(key): str(value) for key, value in extra.items() if value is not None})
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    return headers


def _parse_rpc(response: httpx.Response) -> dict[str, Any]:
    content_type = response.headers.get("content-type", "")
    text = response.text
    if "text/event-stream" in content_type or text.startswith("event:") or "data:" in text[:40]:
        payload = ""
        for line in text.splitlines():
            if line.startswith("data:"):
                payload = line[5:].strip()
        if not payload:
            raise McpError("MCP SSE response had no data")
        message = json.loads(payload)
    else:
        message = response.json()
    if not isinstance(message, dict):
        raise McpError("MCP response is not an object")
    if message.get("error"):
        raise McpError(str(message["error"]))
    result = message.get("result")
    return result if isinstance(result, dict) else {"value": result}


class StreamableHttpSession:
    def __init__(self, url: str, headers: dict[str, str], timeout: float = 30) -> None:
        self.url = url
        self.headers = headers
        self.timeout = timeout
        self.session_id = ""
        self._next_id = 1
        self._client = httpx.Client(timeout=timeout, follow_redirects=False)

    def close(self) -> None:
        self._client.close()

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        request_id = self._next_id
        self._next_id += 1
        response = self._client.post(
            self.url,
            headers=_headers(self.headers, self.session_id),
            json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}},
        )
        if response.status_code >= 400:
            raise McpError(f"MCP HTTP {response.status_code}: {response.text[:300]}")
        session = response.headers.get("mcp-session-id")
        if session:
            self.session_id = session
        return _parse_rpc(response)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        response = self._client.post(
            self.url,
            headers=_headers(self.headers, self.session_id),
            json={"jsonrpc": "2.0", "method": method, "params": params or {}},
        )
        if response.status_code >= 400:
            raise McpError(f"MCP HTTP {response.status_code}: {response.text[:300]}")

    def initialize(self) -> dict[str, Any]:
        result = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "agentir", "version": "0.2.0"},
            },
        )
        self.notify("notifications/initialized")
        return result


class SseSession:
    """Legacy MCP SSE: GET the stream, POST JSON-RPC to the announced endpoint."""

    def __init__(self, url: str, headers: dict[str, str], timeout: float = 30) -> None:
        self.url = url
        self.headers = headers
        self.timeout = timeout
        self._next_id = 1
        self._client = httpx.Client(timeout=timeout, follow_redirects=False)
        self._stream = None
        self.endpoint = ""

    def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
        self._client.close()

    def _open(self) -> None:
        headers = {"Accept": "text/event-stream"}
        headers.update(self.headers)
        request = self._client.build_request("GET", self.url, headers=headers)
        self._stream = self._client.send(request, stream=True)
        if self._stream.status_code >= 400:
            raise McpError(f"MCP SSE HTTP {self._stream.status_code}")
        event = ""
        data_lines: list[str] = []
        for raw in self._stream.iter_lines():
            line = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
            elif line == "":
                if event == "endpoint" and data_lines:
                    endpoint = "\n".join(data_lines)
                    self.endpoint = urljoin(self.url, endpoint)
                    return
                event = ""
                data_lines = []
        raise McpError("MCP SSE stream closed before an endpoint event")

    def _read_response(self, request_id: int) -> dict[str, Any]:
        if self._stream is None:
            raise McpError("MCP SSE stream is not open")
        event = ""
        data_lines: list[str] = []
        for raw in self._stream.iter_lines():
            line = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
            elif line == "":
                if data_lines and event in {"", "message"}:
                    message = json.loads("\n".join(data_lines))
                    if isinstance(message, dict) and message.get("id") == request_id:
                        if message.get("error"):
                            raise McpError(str(message["error"]))
                        result = message.get("result")
                        return result if isinstance(result, dict) else {"value": result}
                event = ""
                data_lines = []
        raise McpError("MCP SSE stream closed before a response")

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.endpoint:
            self._open()
        request_id = self._next_id
        self._next_id += 1
        response = self._client.post(
            self.endpoint,
            headers=_headers(self.headers),
            json={"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}},
        )
        if response.status_code >= 400:
            raise McpError(f"MCP SSE POST {response.status_code}: {response.text[:300]}")
        if response.headers.get("content-type", "").startswith("application/json") and response.text.strip():
            return _parse_rpc(response)
        return self._read_response(request_id)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        if not self.endpoint:
            self._open()
        response = self._client.post(
            self.endpoint,
            headers=_headers(self.headers),
            json={"jsonrpc": "2.0", "method": method, "params": params or {}},
        )
        if response.status_code >= 400:
            raise McpError(f"MCP SSE POST {response.status_code}: {response.text[:300]}")

    def initialize(self) -> dict[str, Any]:
        self._open()
        result = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "agentir", "version": "0.2.0"},
            },
        )
        self.notify("notifications/initialized")
        return result


def open_session(transport: str, url: str, headers: dict[str, str], timeout: float = 30):
    if transport == "sse":
        return SseSession(url, headers, timeout)
    if transport == "http":
        return StreamableHttpSession(url, headers, timeout)
    raise McpError("transport must be http or sse")


def list_tools(transport: str, url: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    session = open_session(transport, url, headers)
    try:
        session.initialize()
        result = session.request("tools/list")
        tools = result.get("tools") or []
        return [item for item in tools if isinstance(item, dict)]
    finally:
        session.close()


def call_tool(
    transport: str,
    url: str,
    headers: dict[str, str],
    name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    session = open_session(transport, url, headers)
    try:
        session.initialize()
        return session.request("tools/call", {"name": name, "arguments": arguments})
    finally:
        session.close()


def read_resource(transport: str, url: str, headers: dict[str, str], uri: str) -> dict[str, Any]:
    session = open_session(transport, url, headers)
    try:
        session.initialize()
        return session.request("resources/read", {"uri": uri})
    finally:
        session.close()
