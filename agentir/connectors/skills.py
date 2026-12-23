"""Compile per-tool skills and the Planner catalog index."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

CATALOG_SETTING = "planner_tool_index"
_PATH = re.compile(r"skills/connectors/(?:api|mcp)/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.md")


def skill_root() -> Path:
    override = os.getenv("AGENTIR_SKILL_DIR", "").strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2] / "data" / "skills"


def api_tool_id(host_slug: str, endpoint_slug: str) -> str:
    return f"api.{host_slug}.{endpoint_slug}"


def mcp_tool_id(server_slug: str, tool_slug: str) -> str:
    return f"mcp.{server_slug}.{tool_slug}"


def api_skill_path(host_slug: str, endpoint_slug: str) -> str:
    return f"skills/connectors/api/{host_slug}/{endpoint_slug}.md"


def mcp_skill_path(server_slug: str, tool_slug: str) -> str:
    return f"skills/connectors/mcp/{server_slug}/{tool_slug}.md"


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_")
    return slug or "item"


def render_api_skill(host: dict[str, Any], endpoint: dict[str, Any]) -> str:
    tool_id = api_tool_id(host["slug"], endpoint["slug"])
    path = api_skill_path(host["slug"], endpoint["slug"])
    return "\n".join(
        [
            f"# {endpoint['name']}",
            "",
            f"- Tool id: `{tool_id}`",
            f"- Skill path: `{path}`",
            f"- Connector: {host['name']}",
            f"- Connector description: {host['description']}",
            f"- Endpoint description: {endpoint['description']}",
            f"- Call: {endpoint['method']} {host['base_url'].rstrip('/')}{endpoint['path']}",
            "- The workflow calls this endpoint directly. It is not an agent tool loop.",
            "- Credentials are injected by the runtime. Do not ask the user for secrets.",
            "- Builder must fill `arguments` for this tool block. Values may be literals or `{{field}}` from the block input.",
            "",
            "## Input schema",
            "",
            "```json",
            endpoint.get("input_schema_json") or "{}",
            "```",
            "",
        ]
    )


def render_mcp_skill(server: dict[str, Any], tool: dict[str, Any]) -> str:
    tool_id = mcp_tool_id(server["slug"], tool["slug"])
    path = mcp_skill_path(server["slug"], tool["slug"])
    ui = tool.get("ui_resource_uri") or ""
    lines = [
        f"# {tool['tool_name']}",
        "",
        f"- Tool id: `{tool_id}`",
        f"- Skill path: `{path}`",
        f"- MCP server: {server['name']}",
        f"- Server description: {server['description']}",
        f"- Tool description: {tool['description']}",
        f"- Transport: {server['transport']}",
        "- The workflow calls this MCP tool directly. It is not bound to an agent node.",
        "- Builder must fill `arguments` to match the tool input schema. Values may be literals or `{{field}}` from the block input.",
        "- Credentials are injected by the runtime. Do not ask the user for secrets.",
    ]
    if ui:
        lines.append(f"- MCP App UI: `{ui}`")
    lines.extend(
        [
            "",
            "## Input schema",
            "",
            "```json",
            tool.get("input_schema_json") or "{}",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def render_catalog(skills: list[dict[str, Any]]) -> str:
    api = [item for item in skills if item["kind"] == "api"]
    mcp = [item for item in skills if item["kind"] == "mcp"]
    lines = [
        "## API Tool",
    ]
    if api:
        lines.extend(f"* {item['display_name']}: {item['skill_path']}" for item in api)
    else:
        lines.append("* (none)")
    lines.extend(["", "## MCP Tool"])
    if mcp:
        lines.extend(f"* {item['display_name']}: {item['skill_path']}" for item in mcp)
    else:
        lines.append("* (none)")
    lines.extend(
        [
            "",
            "Connector rules:",
            "- Do not choose the concrete connector tool for the Builder.",
            "- If a clause may need a connector, set that slot kind to tool and append to the clause:",
            "  May be need tool:",
            "  * Tool Name, load this tool skill at skills/connectors/...",
            "- The Builder reads those skills and fills the tool id and arguments.",
            "- MCP tools and REST endpoints are called directly by the workflow tool block, not by an agent node.",
            "- Built-in calculator stays available as tool id calculator.",
        ]
    )
    return "\n".join(lines)


def extract_skill_paths(text: str) -> list[str]:
    found: list[str] = []
    for match in _PATH.findall(text or ""):
        if match not in found:
            found.append(match)
    return found


def write_skill_file(skill_path: str, content: str) -> None:
    relative = skill_path.removeprefix("skills/")
    target = skill_root() / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def write_catalog_file(content: str) -> None:
    target = skill_root() / "system" / "tool-catalog.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
