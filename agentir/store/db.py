"""Control-plane store. PostgreSQL is the application database; SQLite remains for isolated tests."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _split_sql(script: str) -> list[str]:
    statements: list[str] = []
    for chunk in script.split(";"):
        statement = "\n".join(
            line for line in chunk.splitlines() if not line.strip().startswith("--")
        ).strip()
        if statement:
            statements.append(statement)
    return statements


class ControlStore:
    def __init__(
        self,
        schema_path: Path,
        db_path: Path | None = None,
        database_url: str | None = None,
    ) -> None:
        self.schema_path = schema_path
        self.db_path = db_path
        self.database_url = (database_url or "").strip()
        self.postgres = self.database_url.startswith(("postgres://", "postgresql://"))
        if self.postgres:
            if not self.database_url:
                raise ValueError("DATABASE_URL is required for PostgreSQL")
        else:
            if self.db_path is None:
                raise ValueError("db_path is required when DATABASE_URL is not set")
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> Any:
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row

            conn = psycopg.connect(self.database_url, row_factory=dict_row)
            # SQL_ASCII databases otherwise return TEXT columns as bytes.
            conn.execute("SET client_encoding TO 'UTF8'")
            return conn
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _sql(self, sql: str) -> str:
        if self.postgres:
            return sql.replace("?", "%s")
        return sql

    def _init_schema(self) -> None:
        sql = self.schema_path.read_text(encoding="utf-8")
        with self._connect() as conn:
            if self.postgres:
                with conn.cursor() as cur:
                    for statement in _split_sql(sql):
                        cur.execute(statement)
            else:
                conn.executescript(sql)

    def upsert_provider(self, provider_id: str, kind: str, display_name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO providers (provider_id, kind, display_name, config_json)
                VALUES (?, ?, ?, '{}')
                ON CONFLICT(provider_id) DO UPDATE SET kind = excluded.kind, display_name = excluded.display_name
                """
                ),
                (provider_id, kind, display_name),
            )

    def upsert_tool(self, tool_id: str, display_name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO tools (tool_id, display_name) VALUES (?, ?)
                ON CONFLICT(tool_id) DO UPDATE SET display_name = excluded.display_name
                """
                ),
                (tool_id, display_name),
            )

    def list_providers(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                self._sql("SELECT provider_id, kind, display_name FROM providers ORDER BY provider_id")
            ).fetchall()
        return [dict(row) for row in rows]

    def list_tools(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(self._sql("SELECT tool_id, display_name FROM tools ORDER BY tool_id")).fetchall()
        return [dict(row) for row in rows]

    def provider_ids(self) -> set[str]:
        return {item["provider_id"] for item in self.list_providers()}

    def tool_ids(self) -> set[str]:
        return {item["tool_id"] for item in self.list_tools()}

    def save_workflow(self, manifest: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO workflows (workflow_id, workflow_version, name, status, manifest_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(workflow_id, workflow_version) DO UPDATE SET
                    name = excluded.name,
                    status = excluded.status,
                    manifest_json = excluded.manifest_json
                """
                ),
                (
                    manifest["workflow_id"],
                    manifest["workflow_version"],
                    manifest["name"],
                    manifest["status"],
                    json.dumps(manifest, ensure_ascii=False),
                    utc_now(),
                ),
            )

    def get_workflow(self, workflow_id: str, version: str | None = None) -> dict[str, Any] | None:
        with self._connect() as conn:
            if version:
                row = conn.execute(
                    self._sql(
                        "SELECT manifest_json FROM workflows WHERE workflow_id = ? AND workflow_version = ?"
                    ),
                    (workflow_id, version),
                ).fetchone()
            else:
                row = conn.execute(
                    self._sql(
                        """
                    SELECT manifest_json FROM workflows
                    WHERE workflow_id = ?
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                    ),
                    (workflow_id,),
                ).fetchone()
        if row is None:
            return None
        return json.loads(row["manifest_json"])

    def latest_published(self, workflow_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                self._sql(
                    """
                SELECT manifest_json FROM workflows
                WHERE workflow_id = ? AND status = 'published'
                ORDER BY created_at DESC
                LIMIT 1
                """
                ),
                (workflow_id,),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row["manifest_json"])

    def list_workflows(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                self._sql(
                    """
                SELECT workflow_id, workflow_version, name, status, created_at
                FROM workflows
                ORDER BY created_at DESC
                """
                )
            ).fetchall()
        return [dict(row) for row in rows]

    def save_block(self, workflow_id: str, definition: dict[str, Any], status: str) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO blocks (block_id, block_version, workflow_id, definition_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(block_id, block_version) DO UPDATE SET
                    definition_json = excluded.definition_json,
                    status = excluded.status
                """
                ),
                (
                    definition["block_id"],
                    definition["block_version"],
                    workflow_id,
                    json.dumps(definition, ensure_ascii=False),
                    status,
                    utc_now(),
                ),
            )

    def create_build(self, requirement: str, file_text: str) -> str:
        build_id = new_id("bld")
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO builds (build_id, requirement, file_text, status, created_at)
                VALUES (?, ?, ?, 'planning', ?)
                """
                ),
                (build_id, requirement, file_text, utc_now()),
            )
        return build_id

    def update_build(self, build_id: str, **fields: Any) -> None:
        if not fields:
            return
        encoded: dict[str, Any] = {}
        for key, value in fields.items():
            if key in {"framework_json", "questions_json", "errors_json"} and not isinstance(value, str):
                encoded[key] = json.dumps(value, ensure_ascii=False)
            else:
                encoded[key] = value
        assignments = ", ".join(f"{key} = ?" for key in encoded)
        values = list(encoded.values()) + [build_id]
        with self._connect() as conn:
            conn.execute(self._sql(f"UPDATE builds SET {assignments} WHERE build_id = ?"), values)

    def get_build(self, build_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(self._sql("SELECT * FROM builds WHERE build_id = ?"), (build_id,)).fetchone()
            blocks = conn.execute(
                self._sql(
                    "SELECT block_id, status, definition_json, error, question FROM build_blocks WHERE build_id = ?"
                ),
                (build_id,),
            ).fetchall()
        if row is None:
            return None
        data = dict(row)
        data["framework"] = json.loads(data["framework_json"]) if data.get("framework_json") else None
        data["questions"] = json.loads(data["questions_json"] or "[]")
        data["errors"] = json.loads(data["errors_json"] or "[]")
        data["blocks"] = []
        for block in blocks:
            item = dict(block)
            item["definition"] = json.loads(item["definition_json"]) if item.get("definition_json") else None
            data["blocks"].append(item)
        return data

    def upsert_build_block(
        self,
        build_id: str,
        block_id: str,
        status: str,
        definition: dict[str, Any] | None = None,
        error: str = "",
        question: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO build_blocks (build_id, block_id, status, definition_json, error, question)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(build_id, block_id) DO UPDATE SET
                    status = excluded.status,
                    definition_json = excluded.definition_json,
                    error = excluded.error,
                    question = excluded.question
                """
                ),
                (
                    build_id,
                    block_id,
                    status,
                    json.dumps(definition, ensure_ascii=False) if definition else None,
                    error,
                    question,
                ),
            )

    def save_run(self, run: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO runs (
                    run_id, workflow_id, workflow_version, temporal_workflow_id,
                    status, input_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status = excluded.status,
                    result_json = excluded.result_json
                """
                ),
                (
                    run["run_id"],
                    run["workflow_id"],
                    run["workflow_version"],
                    run["temporal_workflow_id"],
                    run["status"],
                    json.dumps(run.get("input") or {}, ensure_ascii=False),
                    json.dumps(run["result"], ensure_ascii=False) if run.get("result") is not None else None,
                    run.get("created_at") or utc_now(),
                ),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(self._sql("SELECT * FROM runs WHERE run_id = ?"), (run_id,)).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["input"] = json.loads(data["input_json"])
        data["result"] = json.loads(data["result_json"]) if data.get("result_json") else None
        return data

    def add_audit(
        self,
        kind: str,
        summary: str,
        actor: str,
        workflow_id: str | None = None,
        workflow_version: str | None = None,
        diff: dict[str, Any] | None = None,
        approver: str | None = None,
    ) -> str:
        event_id = new_id("aud")
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO audit_events (
                    event_id, kind, workflow_id, workflow_version, summary, diff_json, actor, approver, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                ),
                (
                    event_id,
                    kind,
                    workflow_id,
                    workflow_version,
                    summary,
                    json.dumps(diff, ensure_ascii=False) if diff is not None else None,
                    actor,
                    approver,
                    utc_now(),
                ),
            )
        return event_id

    def create_user(self, username: str, password_hash: str, user_group: str) -> dict[str, Any]:
        user_id = new_id("usr")
        created_at = utc_now()
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO users (user_id, username, password_hash, user_group, created_at)
                VALUES (?, ?, ?, ?, ?)
                """
                ),
                (user_id, username, password_hash, user_group, created_at),
            )
        return {
            "user_id": user_id,
            "username": username,
            "user_group": user_group,
            "created_at": created_at,
        }

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                self._sql("SELECT * FROM users WHERE username = ?"),
                (username,),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(self._sql("SELECT * FROM users WHERE user_id = ?"), (user_id,)).fetchone()
        return dict(row) if row is not None else None

    def list_users(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                self._sql(
                    "SELECT user_id, username, user_group, created_at FROM users ORDER BY created_at, username"
                )
            ).fetchall()
        return [dict(row) for row in rows]

    def create_session(self, token_hash: str, user_id: str, expires_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)"
                ),
                (token_hash, user_id, utc_now(), expires_at),
            )

    def get_session_user(self, token_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                self._sql(
                    """
                SELECT users.user_id, users.username, users.user_group, sessions.expires_at
                FROM sessions
                JOIN users ON users.user_id = sessions.user_id
                WHERE sessions.token_hash = ?
                """
                ),
                (token_hash,),
            ).fetchone()
        return dict(row) if row is not None else None

    def delete_session(self, token_hash: str) -> None:
        with self._connect() as conn:
            conn.execute(self._sql("DELETE FROM sessions WHERE token_hash = ?"), (token_hash,))

    def get_settings(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute(self._sql("SELECT setting_key, setting_value FROM app_settings")).fetchall()
        return {row["setting_key"]: row["setting_value"] for row in rows}

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                INSERT INTO app_settings (setting_key, setting_value) VALUES (?, ?)
                ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value
                """
                ),
                (key, value),
            )

    def list_audit(self, workflow_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if workflow_id:
                rows = conn.execute(
                    self._sql("SELECT * FROM audit_events WHERE workflow_id = ? ORDER BY created_at DESC"),
                    (workflow_id,),
                ).fetchall()
            else:
                rows = conn.execute(self._sql("SELECT * FROM audit_events ORDER BY created_at DESC")).fetchall()
        events = []
        for row in rows:
            item = dict(row)
            item["diff"] = json.loads(item["diff_json"]) if item.get("diff_json") else None
            events.append(item)
        return events
