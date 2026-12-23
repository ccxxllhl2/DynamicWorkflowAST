"""Admin operations for REST hosts, MCP servers, and generated skills."""

from __future__ import annotations

import json
from typing import Any

from agentir.connectors import mcp_client
from agentir.connectors.gateway import assert_url_allowed, connector_headers, invoke_connector
from agentir.connectors.skills import (
    CATALOG_SETTING,
    api_skill_path,
    api_tool_id,
    mcp_skill_path,
    mcp_tool_id,
    render_api_skill,
    render_catalog,
    render_mcp_skill,
    slugify,
    write_catalog_file,
    write_skill_file,
)
from agentir.connectors.words import require_description
from agentir.store.db import ControlStore, new_id, utc_now

AUTH_TYPES = {"none", "bearer", "api_key", "basic"}
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def _headers_json(value: Any) -> str:
    if value in (None, ""):
        return "{}"
    if isinstance(value, str):
        parsed = json.loads(value)
    else:
        parsed = value
    if not isinstance(parsed, dict):
        raise ValueError("headers must be a JSON object")
    return json.dumps(parsed, ensure_ascii=False)


def _schema_json(value: Any) -> str:
    if value in (None, ""):
        return '{"type":"object"}'
    if isinstance(value, str):
        parsed = json.loads(value)
    else:
        parsed = value
    if not isinstance(parsed, dict):
        raise ValueError("input schema must be a JSON object")
    return json.dumps(parsed, ensure_ascii=False)


def public_host(host: dict[str, Any], endpoints: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "host_id": host["host_id"],
        "name": host["name"],
        "slug": host["slug"],
        "base_url": host["base_url"],
        "headers": json.loads(host.get("headers_json") or "{}"),
        "auth_type": host["auth_type"],
        "auth_header": host["auth_header"],
        "auth_secret_set": bool(host.get("auth_secret")),
        "timeout_seconds": host["timeout_seconds"],
        "description": host["description"],
        "allow_private": bool(host.get("allow_private")),
        "endpoints": [public_endpoint(item, host["slug"]) for item in (endpoints or [])],
    }


def public_endpoint(endpoint: dict[str, Any], host_slug: str) -> dict[str, Any]:
    return {
        "endpoint_id": endpoint["endpoint_id"],
        "host_id": endpoint["host_id"],
        "name": endpoint["name"],
        "slug": endpoint["slug"],
        "method": endpoint["method"],
        "path": endpoint["path"],
        "headers": json.loads(endpoint.get("headers_json") or "{}"),
        "query": json.loads(endpoint.get("query_json") or "{}"),
        "body_template": endpoint.get("body_template") or "",
        "input_schema": json.loads(endpoint.get("input_schema_json") or "{}"),
        "description": endpoint["description"],
        "enabled": bool(endpoint.get("enabled")),
        "tool_id": api_tool_id(host_slug, endpoint["slug"]),
        "skill_path": api_skill_path(host_slug, endpoint["slug"]),
    }


def public_server(server: dict[str, Any], tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "server_id": server["server_id"],
        "name": server["name"],
        "slug": server["slug"],
        "transport": server["transport"],
        "url": server["url"],
        "headers": json.loads(server.get("headers_json") or "{}"),
        "auth_type": server["auth_type"],
        "auth_header": server["auth_header"],
        "auth_secret_set": bool(server.get("auth_secret")),
        "description": server["description"],
        "allow_private": bool(server.get("allow_private")),
        "status": server.get("status") or "saved",
        "last_error": server.get("last_error") or "",
        "tools": [public_mcp_tool(item, server["slug"]) for item in (tools or [])],
    }


def public_mcp_tool(tool: dict[str, Any], server_slug: str) -> dict[str, Any]:
    return {
        "tool_row_id": tool["tool_row_id"],
        "server_id": tool["server_id"],
        "tool_name": tool["tool_name"],
        "slug": tool["slug"],
        "description": tool["description"],
        "input_schema": json.loads(tool.get("input_schema_json") or "{}"),
        "ui_resource_uri": tool.get("ui_resource_uri") or "",
        "enabled": bool(tool.get("enabled")),
        "tool_id": mcp_tool_id(server_slug, tool["slug"]),
        "skill_path": mcp_skill_path(server_slug, tool["slug"]),
    }


def list_connectors(store: ControlStore) -> dict[str, Any]:
    hosts = []
    for host in store.list_api_hosts():
        hosts.append(public_host(host, store.list_api_endpoints(host["host_id"])))
    servers = []
    for server in store.list_mcp_servers():
        servers.append(public_server(server, store.list_mcp_tools(server["server_id"])))
    return {
        "hosts": hosts,
        "servers": servers,
        "catalog": store.get_settings().get(CATALOG_SETTING, render_catalog([])),
        "skills": [
            {
                "tool_id": item["tool_id"],
                "kind": item["kind"],
                "display_name": item["display_name"],
                "skill_path": item["skill_path"],
            }
            for item in store.list_connector_skills()
        ],
    }


def save_host(store: ControlStore, body: dict[str, Any], host_id: str | None = None) -> dict[str, Any]:
    existing = store.get_api_host(host_id) if host_id else None
    if host_id and existing is None:
        raise KeyError(host_id)
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("host name is required")
    slug = slugify(str(body.get("slug") or name))
    clash = store.get_api_host_by_slug(slug)
    if clash and (existing is None or clash["host_id"] != existing["host_id"]):
        raise ValueError("host slug already exists")
    base_url = str(body.get("base_url") or "").strip()
    allow_private = bool(body.get("allow_private", True))
    assert_url_allowed(base_url, allow_private)
    auth_type = str(body.get("auth_type") or "none")
    if auth_type not in AUTH_TYPES:
        raise ValueError("unsupported auth type")
    secret = str(body.get("auth_secret") or "")
    if existing and not secret:
        secret = str(existing.get("auth_secret") or "")
    now = utc_now()
    record = {
        "host_id": existing["host_id"] if existing else new_id("host"),
        "name": name,
        "slug": slug,
        "base_url": base_url,
        "headers_json": _headers_json(body.get("headers")),
        "auth_type": auth_type,
        "auth_header": str(body.get("auth_header") or ""),
        "auth_secret": secret,
        "timeout_seconds": int(body.get("timeout_seconds") or 30),
        "description": require_description(str(body.get("description") or ""), "connector"),
        "allow_private": 1 if allow_private else 0,
        "created_at": existing["created_at"] if existing else now,
        "updated_at": now,
    }
    store.save_api_host(record)
    rebuild_skills(store)
    return public_host(record, store.list_api_endpoints(record["host_id"]))


def save_endpoint(store: ControlStore, host_id: str, body: dict[str, Any], endpoint_id: str | None = None) -> dict[str, Any]:
    host = store.get_api_host(host_id)
    if host is None:
        raise KeyError(host_id)
    existing = store.get_api_endpoint(endpoint_id) if endpoint_id else None
    if endpoint_id and (existing is None or existing["host_id"] != host_id):
        raise KeyError(endpoint_id or "")
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("endpoint name is required")
    method = str(body.get("method") or "GET").upper()
    if method not in METHODS:
        raise ValueError("unsupported HTTP method")
    path = str(body.get("path") or "").strip()
    if not path.startswith("/"):
        raise ValueError("endpoint path must start with /")
    now = utc_now()
    record = {
        "endpoint_id": existing["endpoint_id"] if existing else new_id("ep"),
        "host_id": host_id,
        "name": name,
        "slug": slugify(str(body.get("slug") or name)),
        "method": method,
        "path": path,
        "headers_json": _headers_json(body.get("headers")),
        "query_json": _headers_json(body.get("query")),
        "body_template": str(body.get("body_template") or ""),
        "input_schema_json": _schema_json(body.get("input_schema")),
        "description": require_description(str(body.get("description") or ""), "endpoint"),
        "enabled": 1 if body.get("enabled", True) else 0,
        "created_at": existing["created_at"] if existing else now,
        "updated_at": now,
    }
    for item in store.list_api_endpoints(host_id):
        if item["slug"] == record["slug"] and item["endpoint_id"] != record["endpoint_id"]:
            raise ValueError("endpoint slug already exists on this host")
    store.save_api_endpoint(record)
    rebuild_skills(store)
    return public_endpoint(record, host["slug"])


def delete_host(store: ControlStore, host_id: str) -> None:
    if store.get_api_host(host_id) is None:
        raise KeyError(host_id)
    store.delete_api_host(host_id)
    rebuild_skills(store)


def delete_endpoint(store: ControlStore, endpoint_id: str) -> None:
    if store.get_api_endpoint(endpoint_id) is None:
        raise KeyError(endpoint_id)
    store.delete_api_endpoint(endpoint_id)
    rebuild_skills(store)


def save_server(store: ControlStore, body: dict[str, Any], server_id: str | None = None) -> dict[str, Any]:
    existing = store.get_mcp_server(server_id) if server_id else None
    if server_id and existing is None:
        raise KeyError(server_id)
    name = str(body.get("name") or "").strip()
    if not name:
        raise ValueError("MCP server name is required")
    slug = slugify(str(body.get("slug") or name))
    clash = store.get_mcp_server_by_slug(slug)
    if clash and (existing is None or clash["server_id"] != existing["server_id"]):
        raise ValueError("MCP server slug already exists")
    transport = str(body.get("transport") or "http")
    if transport not in {"http", "sse"}:
        raise ValueError("transport must be http or sse")
    url = str(body.get("url") or "").strip()
    allow_private = bool(body.get("allow_private", True))
    assert_url_allowed(url, allow_private)
    auth_type = str(body.get("auth_type") or "none")
    if auth_type not in AUTH_TYPES:
        raise ValueError("unsupported auth type")
    secret = str(body.get("auth_secret") or "")
    if existing and not secret:
        secret = str(existing.get("auth_secret") or "")
    now = utc_now()
    record = {
        "server_id": existing["server_id"] if existing else new_id("mcp"),
        "name": name,
        "slug": slug,
        "transport": transport,
        "url": url,
        "headers_json": _headers_json(body.get("headers")),
        "auth_type": auth_type,
        "auth_header": str(body.get("auth_header") or ""),
        "auth_secret": secret,
        "description": require_description(str(body.get("description") or ""), "MCP server"),
        "allow_private": 1 if allow_private else 0,
        "status": existing["status"] if existing else "saved",
        "last_error": existing["last_error"] if existing else "",
        "created_at": existing["created_at"] if existing else now,
        "updated_at": now,
    }
    store.save_mcp_server(record)
    rebuild_skills(store)
    return public_server(record, store.list_mcp_tools(record["server_id"]))


def discover_server(store: ControlStore, server_id: str) -> dict[str, Any]:
    server = store.get_mcp_server(server_id)
    if server is None:
        raise KeyError(server_id)
    try:
        assert_url_allowed(server["url"], bool(server.get("allow_private")))
        tools = mcp_client.list_tools(server["transport"], server["url"], connector_headers(server))
        existing = {item["tool_name"]: item for item in store.list_mcp_tools(server_id)}
        now = utc_now()
        seen: set[str] = set()
        for item in tools:
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            seen.add(name)
            previous = existing.get(name)
            meta = item.get("_meta") if isinstance(item.get("_meta"), dict) else {}
            ui = meta.get("ui") if isinstance(meta.get("ui"), dict) else {}
            description = str(item.get("description") or (previous or {}).get("description") or name)
            try:
                description = require_description(description, "MCP tool")
            except ValueError:
                description = " ".join(description.split()[:50]) or name
            record = {
                "tool_row_id": previous["tool_row_id"] if previous else new_id("mcpt"),
                "server_id": server_id,
                "tool_name": name,
                "slug": previous["slug"] if previous else slugify(name),
                "description": previous["description"] if previous and previous.get("description") else description,
                "input_schema_json": json.dumps(item.get("inputSchema") or {"type": "object"}, ensure_ascii=False),
                "ui_resource_uri": str(ui.get("resourceUri") or ""),
                "enabled": previous["enabled"] if previous else 1,
                "created_at": previous["created_at"] if previous else now,
                "updated_at": now,
            }
            store.save_mcp_tool(record)
        server["status"] = "connected"
        server["last_error"] = ""
        server["updated_at"] = now
        store.save_mcp_server(server)
    except Exception as exc:  # noqa: BLE001 - persist discovery failures for the admin UI
        server["status"] = "error"
        server["last_error"] = str(exc)
        server["updated_at"] = utc_now()
        store.save_mcp_server(server)
        raise
    rebuild_skills(store)
    return public_server(server, store.list_mcp_tools(server_id))


def update_mcp_tool(store: ControlStore, tool_row_id: str, body: dict[str, Any]) -> dict[str, Any]:
    tool = store.get_mcp_tool(tool_row_id)
    if tool is None:
        raise KeyError(tool_row_id)
    server = store.get_mcp_server(tool["server_id"])
    if server is None:
        raise KeyError(tool["server_id"])
    if "description" in body:
        tool["description"] = require_description(str(body.get("description") or ""), "MCP tool")
    if "enabled" in body:
        tool["enabled"] = 1 if body.get("enabled") else 0
    tool["updated_at"] = utc_now()
    store.save_mcp_tool(tool)
    rebuild_skills(store)
    return public_mcp_tool(tool, server["slug"])


def delete_server(store: ControlStore, server_id: str) -> None:
    if store.get_mcp_server(server_id) is None:
        raise KeyError(server_id)
    store.delete_mcp_server(server_id)
    rebuild_skills(store)


def rebuild_skills(store: ControlStore) -> str:
    skills: list[dict[str, Any]] = []
    tools: list[tuple[str, str]] = []
    now = utc_now()
    for host in store.list_api_hosts():
        for endpoint in store.list_api_endpoints(host["host_id"]):
            if not endpoint.get("enabled"):
                continue
            content = render_api_skill(host, endpoint)
            path = api_skill_path(host["slug"], endpoint["slug"])
            tool_id = api_tool_id(host["slug"], endpoint["slug"])
            skills.append(
                {
                    "skill_id": new_id("sk"),
                    "tool_id": tool_id,
                    "kind": "api",
                    "display_name": endpoint["name"],
                    "skill_path": path,
                    "content": content,
                    "updated_at": now,
                }
            )
            tools.append((tool_id, endpoint["name"]))
            write_skill_file(path, content)
    for server in store.list_mcp_servers():
        for tool in store.list_mcp_tools(server["server_id"]):
            if not tool.get("enabled"):
                continue
            content = render_mcp_skill(server, tool)
            path = mcp_skill_path(server["slug"], tool["slug"])
            tool_id = mcp_tool_id(server["slug"], tool["slug"])
            skills.append(
                {
                    "skill_id": new_id("sk"),
                    "tool_id": tool_id,
                    "kind": "mcp",
                    "display_name": tool["tool_name"],
                    "skill_path": path,
                    "content": content,
                    "updated_at": now,
                }
            )
            tools.append((tool_id, tool["tool_name"]))
            write_skill_file(path, content)
    catalog = render_catalog(skills)
    store.replace_connector_skills(skills)
    store.replace_connector_tools(tools)
    store.set_setting(CATALOG_SETTING, catalog)
    write_catalog_file(catalog)
    return catalog


def planner_catalog(store: ControlStore) -> str:
    return store.get_settings().get(CATALOG_SETTING) or render_catalog([])


def load_skills_for_text(store: ControlStore, text: str) -> str:
    from agentir.connectors.skills import extract_skill_paths

    chunks: list[str] = []
    for path in extract_skill_paths(text):
        skill = store.get_connector_skill(path)
        if skill:
            chunks.append(skill["content"])
    return "\n\n".join(chunks)


def test_tool(store: ControlStore, tool_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return invoke_connector(store, tool_id, arguments, arguments)
