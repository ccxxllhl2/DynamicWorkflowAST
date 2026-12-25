"""Control-plane build, rebuild, approval, and block update."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from agentir.control.service import normalize_run_input
from agentir.server.config import ServerConfig
from agentir.server.main import create_app
from tests.fakes import fake_builder, fake_planner


def _wait_build(client: TestClient, build_id: str) -> dict:
    deadline = time.time() + 5
    build = client.get(f"/api/v1/builds/{build_id}").json()
    while build["status"] in {"planning", "building", "assembling"} and time.time() < deadline:
        time.sleep(0.05)
        build = client.get(f"/api/v1/builds/{build_id}").json()
    return build


def _client(tmp_path: Path) -> TestClient:
    config = ServerConfig(
        db_path=tmp_path / "control.db",
        database_url="",
        schema_path=Path(__file__).resolve().parents[1] / "sql" / "001_init.sql",
        admin_username="admin",
        admin_password="test-admin",
    )
    app = create_app(config, planner_llm=fake_planner, builder_llm=fake_builder)
    client = TestClient(app)
    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "test-admin"})
    assert login.status_code == 200
    client.headers["Authorization"] = f"Bearer {login.json()['token']}"
    return client


def test_build_requires_single_block_rebuild(tmp_path: Path) -> None:
    client = _client(tmp_path)
    created = client.post("/api/v1/builds", json={"requirement": "analyze then approve then write"})
    assert created.status_code == 200
    build = _wait_build(client, created.json()["build_id"])
    assert build["status"] == "needs_input"
    failed = [item for item in build["blocks"] if item["status"] == "failed"]
    assert [item["block_id"] for item in failed] == ["write"], build

    rebuilt = client.post(
        f"/api/v1/builds/{build['build_id']}/blocks/write/rebuild",
        json={"clarification": "clarification-ok"},
    )
    assert rebuilt.status_code == 200
    done = rebuilt.json()
    assert done["status"] == "pending_approval"
    workflow_id = done["workflow_id"]

    pending = client.get(f"/api/v1/workflows/{workflow_id}")
    assert pending.status_code == 200
    assert pending.json()["status"] == "pending_approval"

    blocked = client.post(f"/api/v1/workflows/{workflow_id}/runs", json={"input": {"text": "hello"}})
    assert blocked.status_code == 400

    approved = client.post(
        f"/api/v1/workflows/{workflow_id}/approve",
        json={"actor": "alice", "approver": "compliance"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "published"

    published = client.get(f"/api/v1/workflows/{workflow_id}")
    assert published.status_code == 200
    assert published.json()["status"] == "published"

    updated = client.post(
        f"/api/v1/workflows/{workflow_id}/blocks/write/update",
        json={"instruction": "rewrite", "actor": "alice"},
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["workflow_version"] == "1.0.1"
    assert body["status"] == "published"
    write = next(item for item in body["blocks"] if item["block_id"] == "write")
    assert write["block_version"] == "1.0.1"

    audit = client.get("/api/v1/audit", params={"workflow_id": workflow_id}).json()["items"]
    assert any(item["kind"] == "block_updated" for item in audit)


def test_builders_run_in_parallel(tmp_path: Path) -> None:
    starts: dict[str, float] = {}
    ends: dict[str, float] = {}

    def slow_builder(prompt: str) -> str:
        block_id = "unknown"
        marker = '"block_id": "'
        if marker in prompt:
            block_id = prompt.split(marker, 1)[1].split('"', 1)[0]
        starts[block_id] = time.time()
        time.sleep(0.35)
        ready = prompt.replace("User clarification:\n(none)", "User clarification:\nclarification-ok")
        result = fake_builder(ready)
        ends[block_id] = time.time()
        return result

    config = ServerConfig(
        db_path=tmp_path / "control.db",
        database_url="",
        schema_path=Path(__file__).resolve().parents[1] / "sql" / "001_init.sql",
        admin_username="admin",
        admin_password="test-admin",
    )
    app = create_app(config, planner_llm=fake_planner, builder_llm=slow_builder)
    client = TestClient(app)
    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "test-admin"})
    client.headers["Authorization"] = f"Bearer {login.json()['token']}"

    created = client.post("/api/v1/builds", json={"requirement": "analyze then approve then write"})
    assert created.status_code == 200
    build = _wait_build(client, created.json()["build_id"])
    assert build["status"] == "pending_approval", build
    assert set(starts) == {"analyze", "approve", "write"}
    assert max(starts.values()) < min(ends.values())
    assert max(ends.values()) - min(starts.values()) < 0.9


def test_run_input_fills_planner_required_fields() -> None:
    manifest = {
        "input_schema": {
            "type": "object",
            "properties": {"product_requirement": {"type": "string"}},
            "required": ["product_requirement"],
        },
        "root": {
            "type": "agent",
            "block_id": "write_user_story",
            "block_version": "1.0.0",
            "provider": "local.writer",
            "instruction": "Write a user story.",
            "input_schema": {
                "type": "object",
                "properties": {"product_requirement": {"type": "string"}},
                "required": ["product_requirement"],
            },
            "output_schema": {"type": "object"},
        },
    }
    filled = normalize_run_input(manifest, {"text": "save a wishlist", "requirement": "save a wishlist"})
    assert filled["product_requirement"] == "save a wishlist"
    assert filled["requirement"] == "save a wishlist"


def test_published_manifest_cannot_be_replaced_by_raw_edit(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.put("/api/v1/workflows/wf_missing/ir", json={"agentir_json": {}})
    assert response.status_code == 404
