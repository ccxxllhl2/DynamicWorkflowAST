"""Control-plane HTTP API."""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from agentir.auth import GROUPS, hash_password, hash_token, new_token, session_expiry, verify_password
from agentir.connectors import admin as connectors
from agentir.connectors.gateway import invoke_connector
from agentir.llm.catalog import catalog_payload
from agentir.runtime import client as temporal_client
from agentir.server.runtime_llm import apply_models, current_models

router = APIRouter(prefix="/api/v1")


class BuildRequest(BaseModel):
    requirement: str = Field(..., min_length=1)
    file_text: str = ""


class RebuildRequest(BaseModel):
    clarification: str = Field(..., min_length=1)


class ApproveRequest(BaseModel):
    actor: str = "operator"
    approver: str = "compliance"


class UpdateBlockRequest(BaseModel):
    instruction: str = Field(..., min_length=1)
    actor: str = "operator"


class RunRequest(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)


class SignalRequest(BaseModel):
    block_id: str
    approved: bool = True
    notes: str = ""


class ProviderRequest(BaseModel):
    provider_id: str
    kind: str = "external"
    display_name: str


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=32)
    password: str = Field(..., min_length=6)
    user_group: str = "user"


class ModelRequest(BaseModel):
    provider: str = Field(..., min_length=1)
    planner_model: str = Field(..., min_length=1)
    builder_model: str = Field(..., min_length=1)


class ToolInvokeRequest(BaseModel):
    tool: str = Field(..., min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)
    arguments: dict[str, Any] = Field(default_factory=dict)


class McpCallRequest(BaseModel):
    server_id: str = Field(..., min_length=1)
    tool_name: str = Field(..., min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


def _service(request: Request):
    return request.app.state.service


def _is_hitl(node: dict[str, Any], block_id: str) -> bool:
    if node.get("type") == "hitl" and node.get("block_id") == block_id:
        return True
    for key in ("steps", "branches"):
        for child in node.get(key) or []:
            if isinstance(child, dict) and _is_hitl(child, block_id):
                return True
    for key in ("true_branch", "false_branch", "body"):
        child = node.get(key)
        if isinstance(child, dict) and _is_hitl(child, block_id):
            return True
    return False


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "user_group": user["user_group"],
    }


@router.post("/auth/login")
def login(body: LoginRequest, request: Request) -> dict[str, Any]:
    user = request.app.state.store.get_user_by_username(body.username.strip())
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="invalid username or password")
    token = new_token()
    request.app.state.store.create_session(hash_token(token), user["user_id"], session_expiry())
    return {"token": token, "user": _public_user(user)}


@router.post("/auth/logout")
def logout(request: Request) -> dict[str, Any]:
    token = getattr(request.state, "token", "")
    if token:
        request.app.state.store.delete_session(hash_token(token))
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request) -> dict[str, Any]:
    return _public_user(request.state.user)


@router.get("/admin/users")
def list_users(request: Request) -> dict[str, Any]:
    return {"items": request.app.state.store.list_users()}


@router.post("/admin/users")
def create_user(body: CreateUserRequest, request: Request) -> dict[str, Any]:
    username = body.username.strip()
    group = body.user_group.strip().lower()
    if group not in GROUPS:
        raise HTTPException(status_code=400, detail="group must be admin or user")
    if request.app.state.store.get_user_by_username(username) is not None:
        raise HTTPException(status_code=409, detail="username already exists")
    user = request.app.state.store.create_user(username, hash_password(body.password), group)
    request.app.state.store.add_audit("user_created", f"created {username} ({group})", request.state.user["username"])
    return user


@router.get("/admin/models")
def get_models(request: Request) -> dict[str, Any]:
    current = current_models(request.app.state.store, request.app.state.config)
    return {
        "current": current,
        "providers": catalog_payload(current["provider"], current["planner_model"]),
    }


@router.put("/admin/models")
def set_models(body: ModelRequest, request: Request) -> dict[str, Any]:
    try:
        current = apply_models(request.app, body.provider, body.planner_model, body.builder_model)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    request.app.state.store.add_audit(
        "models_updated",
        f"{current['provider']} planner={current['planner_model']} builder={current['builder_model']}",
        request.state.user["username"],
    )
    return {
        "current": current,
        "providers": catalog_payload(current["provider"], current["planner_model"]),
    }


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    config = request.app.state.config
    return {
        "status": "ok",
        "temporal_address": config.temporal_address,
        "llm_ready": config.is_ready(),
        "database": "postgresql" if config.database_url else "sqlite",
    }


@router.get("/providers")
def list_providers(request: Request) -> dict[str, Any]:
    return {"items": request.app.state.store.list_providers()}


@router.post("/providers")
def register_provider(body: ProviderRequest, request: Request) -> dict[str, Any]:
    request.app.state.store.upsert_provider(body.provider_id, body.kind, body.display_name)
    return {"provider_id": body.provider_id}


@router.get("/tools")
def list_tools(request: Request) -> dict[str, Any]:
    return {"items": request.app.state.store.list_tools()}


def _run_build_later(service: Any, build_id: str) -> None:
    try:
        service.run_build(build_id)
    except Exception as exc:  # noqa: BLE001 - persist unexpected build failures for the progress UI
        service.store.update_build(build_id, status="failed", errors_json=[str(exc)])


@router.post("/builds")
def create_build(body: BuildRequest, request: Request) -> dict[str, Any]:
    if not request.app.state.config.is_ready() and request.app.state.llm_override is None:
        raise HTTPException(status_code=400, detail="LLM is not configured")
    service = _service(request)
    record = service.begin_build(body.requirement, body.file_text)
    thread = threading.Thread(target=_run_build_later, args=(service, record["build_id"]), daemon=True)
    thread.start()
    return record


@router.get("/builds/{build_id}")
def get_build(build_id: str, request: Request) -> dict[str, Any]:
    build = request.app.state.store.get_build(build_id)
    if build is None:
        raise HTTPException(status_code=404, detail="build not found")
    return build


@router.post("/builds/{build_id}/blocks/{block_id}/rebuild")
def rebuild_block(build_id: str, block_id: str, body: RebuildRequest, request: Request) -> dict[str, Any]:
    try:
        return _service(request).rebuild_block(build_id, block_id, body.clarification)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/workflows")
def list_workflows(request: Request) -> dict[str, Any]:
    return {"items": request.app.state.store.list_workflows()}


@router.get("/workflows/{workflow_id}")
def get_workflow(workflow_id: str, request: Request, version: str | None = None) -> dict[str, Any]:
    manifest = request.app.state.store.get_workflow(workflow_id, version)
    if manifest is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    return manifest


@router.post("/workflows/{workflow_id}/approve")
def approve_workflow(workflow_id: str, body: ApproveRequest, request: Request) -> dict[str, Any]:
    try:
        return _service(request).approve(workflow_id, body.actor, body.approver)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/workflows/{workflow_id}/blocks/{block_id}/update")
def update_block(workflow_id: str, block_id: str, body: UpdateBlockRequest, request: Request) -> dict[str, Any]:
    try:
        return _service(request).update_block(workflow_id, block_id, body.instruction, body.actor)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/workflows/{workflow_id}/diff")
def diff_workflow(workflow_id: str, request: Request, left: str, right: str) -> dict[str, Any]:
    try:
        return _service(request).diff_versions(workflow_id, left, right)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="workflow version not found") from exc


@router.post("/workflows/{workflow_id}/runs")
async def start_run(workflow_id: str, body: RunRequest, request: Request) -> dict[str, Any]:
    try:
        record = _service(request).prepare_run(workflow_id, body.input)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    client = request.app.state.temporal_client
    if client is None:
        try:
            client = await temporal_client.connect()
            request.app.state.temporal_client = client
        except Exception as exc:  # noqa: BLE001
            _service(request).mark_run(record["run_id"], "failed", {"error": str(exc)})
            raise HTTPException(status_code=503, detail=f"Temporal is unavailable: {exc}") from exc
    await temporal_client.start_run(client, record)
    return {"run_id": record["run_id"], "status": "running", "workflow_version": record["workflow_version"]}


@router.get("/runs/{run_id}")
async def get_run(run_id: str, request: Request) -> dict[str, Any]:
    record = request.app.state.store.get_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="run not found")
    client = request.app.state.temporal_client
    record["paused"] = False
    record["snapshot"] = None
    if client is not None and record["status"] == "running":
        try:
            record["current_block"] = await temporal_client.query_current_block(
                client, record["temporal_workflow_id"]
            )
        except Exception:
            record["current_block"] = ""
        try:
            record["snapshot"] = await temporal_client.query_snapshot(
                client, record["temporal_workflow_id"]
            )
        except Exception:
            record["snapshot"] = None
        manifest = request.app.state.store.get_workflow(record["workflow_id"], record["workflow_version"])
        current = str(record.get("current_block") or "")
        blocks = ((record.get("snapshot") or {}).get("blocks") or {}) if isinstance(record.get("snapshot"), dict) else {}
        if manifest and current and current not in blocks and _is_hitl(manifest.get("root") or {}, current):
            record["paused"] = True
            record["paused_block"] = current
        try:
            handle = client.get_workflow_handle(record["temporal_workflow_id"])
            description = await handle.describe()
            status_name = description.status.name.lower() if description.status else "running"
            if status_name == "completed":
                result = await temporal_client.fetch_result(client, record["temporal_workflow_id"])
                _service(request).mark_run(run_id, "completed", result)
                record = request.app.state.store.get_run(run_id) or record
            elif status_name in {"failed", "canceled", "terminated", "timed_out"}:
                _service(request).mark_run(run_id, "failed", {"error": status_name})
                record = request.app.state.store.get_run(run_id) or record
        except Exception:
            pass
    return record


@router.post("/runs/{run_id}/signals")
async def signal_run(run_id: str, body: SignalRequest, request: Request) -> dict[str, Any]:
    record = request.app.state.store.get_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="run not found")
    client = request.app.state.temporal_client
    if client is None:
        raise HTTPException(status_code=503, detail="Temporal is unavailable")
    await temporal_client.signal_hitl(
        client,
        record["temporal_workflow_id"],
        {
            "block_id": body.block_id,
            "approved": body.approved,
            "review": "yes" if body.approved else "no",
            "notes": body.notes,
        },
    )
    request.app.state.store.add_audit(
        "hitl_signal",
        f"HITL {body.block_id} approved={body.approved}",
        "user",
        workflow_id=record["workflow_id"],
        workflow_version=record["workflow_version"],
    )
    return {"run_id": run_id, "signaled": body.block_id}


@router.get("/audit")
def list_audit(request: Request, workflow_id: str | None = None) -> dict[str, Any]:
    return {"items": request.app.state.store.list_audit(workflow_id)}


def _connector_error(exc: Exception) -> HTTPException:
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail="connector not found")
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/admin/connectors")
def list_connectors(request: Request) -> dict[str, Any]:
    return connectors.list_connectors(request.app.state.store)


@router.post("/admin/connectors/hosts")
def create_host(body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        saved = connectors.save_host(request.app.state.store, body)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc
    request.app.state.store.add_audit("connector_saved", f"API host {saved['name']}", request.state.user["username"])
    return saved


@router.put("/admin/connectors/hosts/{host_id}")
def update_host(host_id: str, body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        return connectors.save_host(request.app.state.store, body, host_id)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc


@router.delete("/admin/connectors/hosts/{host_id}")
def remove_host(host_id: str, request: Request) -> dict[str, Any]:
    try:
        connectors.delete_host(request.app.state.store, host_id)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc
    return {"ok": True}


@router.post("/admin/connectors/hosts/{host_id}/endpoints")
def create_endpoint(host_id: str, body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        saved = connectors.save_endpoint(request.app.state.store, host_id, body)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc
    request.app.state.store.add_audit("connector_saved", f"API endpoint {saved['name']}", request.state.user["username"])
    return saved


@router.put("/admin/connectors/hosts/{host_id}/endpoints/{endpoint_id}")
def update_endpoint(host_id: str, endpoint_id: str, body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        return connectors.save_endpoint(request.app.state.store, host_id, body, endpoint_id)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc


@router.delete("/admin/connectors/endpoints/{endpoint_id}")
def remove_endpoint(endpoint_id: str, request: Request) -> dict[str, Any]:
    try:
        connectors.delete_endpoint(request.app.state.store, endpoint_id)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc
    return {"ok": True}


@router.post("/admin/connectors/mcp")
def create_mcp(body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        saved = connectors.save_server(request.app.state.store, body)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc
    request.app.state.store.add_audit("connector_saved", f"MCP server {saved['name']}", request.state.user["username"])
    return saved


@router.put("/admin/connectors/mcp/{server_id}")
def update_mcp(server_id: str, body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        return connectors.save_server(request.app.state.store, body, server_id)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc


@router.delete("/admin/connectors/mcp/{server_id}")
def remove_mcp(server_id: str, request: Request) -> dict[str, Any]:
    try:
        connectors.delete_server(request.app.state.store, server_id)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc
    return {"ok": True}


@router.post("/admin/connectors/mcp/{server_id}/discover")
def discover_mcp(server_id: str, request: Request) -> dict[str, Any]:
    try:
        return connectors.discover_server(request.app.state.store, server_id)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc


@router.put("/admin/connectors/mcp/tools/{tool_row_id}")
def update_mcp_tool(tool_row_id: str, body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        return connectors.update_mcp_tool(request.app.state.store, tool_row_id, body)
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc


@router.post("/admin/connectors/tools/{tool_id}/test")
def test_connector_tool(tool_id: str, body: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        return connectors.test_tool(request.app.state.store, tool_id, body.get("arguments") or {})
    except Exception as exc:  # noqa: BLE001
        raise _connector_error(exc) from exc


@router.get("/admin/connectors/skills/{skill_path:path}")
def read_skill(skill_path: str, request: Request) -> dict[str, Any]:
    skill = request.app.state.store.get_connector_skill(skill_path)
    if skill is None:
        raise HTTPException(status_code=404, detail="skill not found")
    return skill


@router.post("/internal/tools/invoke")
def invoke_tool(body: ToolInvokeRequest, request: Request) -> dict[str, Any]:
    try:
        if body.tool == "calculator":
            from agentir.providers.registry import run_tool

            return run_tool(body.tool, body.payload)
        return invoke_connector(request.app.state.store, body.tool, body.payload, body.arguments)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/mcp/tools/call")
def call_mcp_from_app(body: McpCallRequest, request: Request) -> dict[str, Any]:
    store = request.app.state.store
    server = store.get_mcp_server(body.server_id)
    if server is None:
        raise HTTPException(status_code=404, detail="MCP server not found")
    tool = next((item for item in store.list_mcp_tools(body.server_id) if item["tool_name"] == body.tool_name), None)
    if tool is None or not tool.get("enabled"):
        raise HTTPException(status_code=404, detail="MCP tool not found")
    from agentir.connectors.skills import mcp_tool_id

    try:
        return invoke_connector(store, mcp_tool_id(server["slug"], tool["slug"]), body.arguments, body.arguments)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
