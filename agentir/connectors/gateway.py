"""Invoke configured REST endpoints and MCP tools from workflow activities."""

from __future__ import annotations

import base64
import ipaddress
import json
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from agentir.connectors import mcp_client
from agentir.store.db import ControlStore

_TEMPLATE = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")


def resolve_value(value: Any, payload: dict[str, Any]) -> Any:
    if isinstance(value, str):
        def replace(match: re.Match[str]) -> str:
            current: Any = payload
            for part in match.group(1).split("."):
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    return match.group(0)
            return "" if current is None else str(current)

        if _TEMPLATE.fullmatch(value.strip()):
            key = _TEMPLATE.fullmatch(value.strip()).group(1)  # type: ignore[union-attr]
            current: Any = payload
            for part in key.split("."):
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    return value
            return current
        return _TEMPLATE.sub(replace, value)
    if isinstance(value, list):
        return [resolve_value(item, payload) for item in value]
    if isinstance(value, dict):
        return {key: resolve_value(item, payload) for key, item in value.items()}
    return value


def _json_map(raw: str) -> dict[str, Any]:
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def auth_headers(auth_type: str, auth_header: str, secret: str) -> dict[str, str]:
    if not secret or auth_type in {"", "none"}:
        return {}
    if auth_type == "bearer":
        return {"Authorization": f"Bearer {secret}"}
    if auth_type == "basic":
        token = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {token}"}
    if auth_type == "api_key":
        return {auth_header or "X-API-Key": secret}
    return {}


def assert_url_allowed(url: str, allow_private: bool) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("connector URL must be http or https")
    if allow_private:
        return
    host = parsed.hostname
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise ValueError(f"connector host could not be resolved: {host}") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved:
            raise ValueError("connector URL points at a private address")


def connector_headers(record: dict[str, Any]) -> dict[str, str]:
    headers = {str(key): str(value) for key, value in _json_map(str(record.get("headers_json") or "{}")).items()}
    headers.update(
        auth_headers(
            str(record.get("auth_type") or "none"),
            str(record.get("auth_header") or ""),
            str(record.get("auth_secret") or ""),
        )
    )
    return headers


def invoke_api(store: ControlStore, tool_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
    endpoint = store.get_api_endpoint_by_tool(tool_id)
    if endpoint is None or not endpoint.get("enabled"):
        raise ValueError(f"API tool '{tool_id}' is not enabled")
    host = store.get_api_host(endpoint["host_id"])
    if host is None:
        raise ValueError(f"API host for '{tool_id}' is missing")
    path = str(endpoint["path"])
    for key, value in arguments.items():
        path = path.replace("{" + str(key) + "}", str(value))
    url = urljoin(host["base_url"].rstrip("/") + "/", path.lstrip("/"))
    assert_url_allowed(url, bool(host.get("allow_private")))
    headers = connector_headers(host)
    headers.update({str(key): str(value) for key, value in _json_map(str(endpoint.get("headers_json") or "{}")).items()})
    query = resolve_value(_json_map(str(endpoint.get("query_json") or "{}")), arguments)
    if isinstance(query, dict):
        query.update({key: value for key, value in arguments.items() if key not in query and "{" not in str(endpoint["path"])})
    body_template = str(endpoint.get("body_template") or "")
    method = str(endpoint["method"]).upper()
    timeout = float(host.get("timeout_seconds") or 30)
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        if method in {"GET", "DELETE", "HEAD"}:
            response = client.request(method, url, headers=headers, params=query if isinstance(query, dict) else None)
        elif body_template:
            rendered = resolve_value(body_template, arguments)
            response = client.request(method, url, headers=headers, params=query if isinstance(query, dict) else None, content=str(rendered))
        else:
            response = client.request(method, url, headers=headers, params=query if isinstance(query, dict) else None, json=arguments)
    text = response.text
    parsed: Any
    try:
        parsed = response.json()
    except Exception:
        parsed = text
    result: dict[str, Any] = {
        "ok": response.status_code < 400,
        "status": response.status_code,
        "body": parsed,
        "text": text if isinstance(parsed, str) else json.dumps(parsed, ensure_ascii=False),
    }
    if isinstance(parsed, dict):
        for key, value in parsed.items():
            result.setdefault(key, value)
    if response.status_code >= 400:
        raise ValueError(f"API tool '{tool_id}' failed with HTTP {response.status_code}")
    return result


def _mcp_text(result: dict[str, Any]) -> str:
    chunks: list[str] = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("text"):
            chunks.append(str(item["text"]))
    if chunks:
        return "\n".join(chunks)
    if result.get("structuredContent") is not None:
        return json.dumps(result["structuredContent"], ensure_ascii=False)
    return json.dumps(result, ensure_ascii=False)


def _app_html(resource: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    contents = resource.get("contents") or []
    if not contents or not isinstance(contents[0], dict):
        return "", {}
    item = contents[0]
    html = str(item.get("text") or "")
    if not html and item.get("blob"):
        html = base64.b64decode(str(item["blob"])).decode("utf-8", errors="replace")
    meta = item.get("_meta") if isinstance(item.get("_meta"), dict) else {}
    ui = meta.get("ui") if isinstance(meta.get("ui"), dict) else {}
    return html, ui


def invoke_mcp(store: ControlStore, tool_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
    tool = store.get_mcp_tool_by_tool_id(tool_id)
    if tool is None or not tool.get("enabled"):
        raise ValueError(f"MCP tool '{tool_id}' is not enabled")
    server = store.get_mcp_server(tool["server_id"])
    if server is None:
        raise ValueError(f"MCP server for '{tool_id}' is missing")
    assert_url_allowed(server["url"], bool(server.get("allow_private")))
    headers = connector_headers(server)
    called = mcp_client.call_tool(server["transport"], server["url"], headers, tool["tool_name"], arguments)
    if called.get("isError"):
        raise ValueError(_mcp_text(called) or f"MCP tool '{tool_id}' failed")
    result: dict[str, Any] = {
        "ok": True,
        "text": _mcp_text(called),
        "content": called.get("content") or [],
        "structured": called.get("structuredContent"),
    }
    structured = called.get("structuredContent")
    if isinstance(structured, dict):
        for key, value in structured.items():
            result.setdefault(key, value)
    uri = str(tool.get("ui_resource_uri") or "")
    if uri:
        resource = mcp_client.read_resource(server["transport"], server["url"], headers, uri)
        html, ui = _app_html(resource)
        if html:
            result["_mcp_app"] = {
                "server_id": server["server_id"],
                "server_name": server["name"],
                "tool_name": tool["tool_name"],
                "resource_uri": uri,
                "html": html,
                "csp": ui.get("csp") or {},
                "prefers_border": ui.get("prefersBorder", True),
            }
    return result


def invoke_connector(store: ControlStore, tool_id: str, payload: dict[str, Any], arguments: dict[str, Any] | None) -> dict[str, Any]:
    resolved = resolve_value(arguments or {}, payload)
    if not isinstance(resolved, dict):
        resolved = {}
    if not resolved:
        resolved = dict(payload)
    if tool_id.startswith("api."):
        return invoke_api(store, tool_id, resolved)
    if tool_id.startswith("mcp."):
        return invoke_mcp(store, tool_id, resolved)
    raise ValueError(f"tool '{tool_id}' is not registered")
