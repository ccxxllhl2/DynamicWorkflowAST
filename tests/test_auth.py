"""Login, groups, and admin model selection."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from agentir.server.config import ServerConfig
from agentir.server.main import create_app
from tests.fakes import fake_builder, fake_planner


def _app(tmp_path: Path) -> TestClient:
    config = ServerConfig(
        db_path=tmp_path / "control.db",
        database_url="",
        schema_path=Path(__file__).resolve().parents[1] / "sql" / "001_init.sql",
        admin_username="admin",
        admin_password="test-admin",
    )
    return TestClient(create_app(config, planner_llm=fake_planner, builder_llm=fake_builder))


def _login(client: TestClient, username: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def test_login_required_and_no_registration(tmp_path: Path) -> None:
    client = _app(tmp_path)
    denied = client.get("/api/v1/workflows")
    assert denied.status_code == 401
    missing = client.post("/api/v1/auth/register", json={"username": "eve", "password": "secret1"})
    assert missing.status_code in {401, 404, 405}

    token = _login(client, "admin", "test-admin")
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user_group"] == "admin"


def test_admin_creates_user_and_user_cannot_manage(tmp_path: Path) -> None:
    client = _app(tmp_path)
    admin = _login(client, "admin", "test-admin")
    created = client.post(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {admin}"},
        json={"username": "alice", "password": "alice-pass", "user_group": "user"},
    )
    assert created.status_code == 200
    assert created.json()["user_group"] == "user"
    assert "password" not in created.json()
    assert "password_hash" not in created.json()

    user = _login(client, "alice", "alice-pass")
    listed = client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {user}"})
    assert listed.status_code == 403
    workspace = client.get("/api/v1/workflows", headers={"Authorization": f"Bearer {user}"})
    assert workspace.status_code == 200


def test_admin_selects_deepseek_pro_and_flash(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "deepseek-test-key")
    client = _app(tmp_path)
    admin = _login(client, "admin", "test-admin")
    catalog = client.get("/api/v1/admin/models", headers={"Authorization": f"Bearer {admin}"})
    assert catalog.status_code == 200
    deepseek = next(item for item in catalog.json()["providers"] if item["id"] == "deepseek")
    labels = {item["label"] for item in deepseek["models"]}
    ids = {item["id"] for item in deepseek["models"]}
    assert "DeepSeek Pro" in labels
    assert "DeepSeek Flash" in labels
    assert "deepseek-v4-pro" in ids
    assert "deepseek-flash" in ids

    saved = client.put(
        "/api/v1/admin/models",
        headers={"Authorization": f"Bearer {admin}"},
        json={"provider": "deepseek", "planner_model": "deepseek-v4-pro", "builder_model": "deepseek-flash"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["current"]["planner_model"] == "deepseek-v4-pro"
    assert saved.json()["current"]["builder_model"] == "deepseek-flash"
