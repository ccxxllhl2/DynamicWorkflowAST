"""Control-plane HTTP API."""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from agentir.runtime import client as temporal_client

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
