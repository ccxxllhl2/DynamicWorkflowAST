-- Control-plane schema for PostgreSQL.
-- Runtime execution state lives in Temporal.
-- Apply with: psql "$DATABASE_URL" -f database/001_init.sql

CREATE TABLE IF NOT EXISTS workflows (
    workflow_id TEXT NOT NULL,
    workflow_version TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (workflow_id, workflow_version)
);

CREATE TABLE IF NOT EXISTS blocks (
    block_id TEXT NOT NULL,
    block_version TEXT NOT NULL,
    workflow_id TEXT NOT NULL,
    definition_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (block_id, block_version)
);

CREATE TABLE IF NOT EXISTS builds (
    build_id TEXT PRIMARY KEY,
    requirement TEXT NOT NULL,
    file_text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    framework_json TEXT,
    workflow_id TEXT,
    workflow_version TEXT,
    questions_json TEXT NOT NULL DEFAULT '[]',
    errors_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS build_blocks (
    build_id TEXT NOT NULL,
    block_id TEXT NOT NULL,
    status TEXT NOT NULL,
    definition_json TEXT,
    error TEXT NOT NULL DEFAULT '',
    question TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (build_id, block_id)
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    workflow_id TEXT NOT NULL,
    workflow_version TEXT NOT NULL,
    temporal_workflow_id TEXT NOT NULL,
    status TEXT NOT NULL,
    input_json TEXT NOT NULL,
    result_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    workflow_id TEXT,
    workflow_version TEXT,
    summary TEXT NOT NULL,
    diff_json TEXT,
    actor TEXT NOT NULL,
    approver TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS providers (
    provider_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    display_name TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS tools (
    tool_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    user_group TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_blocks_workflow_id ON blocks (workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflows_status_created ON workflows (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_workflow_created ON audit_events (workflow_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_runs_workflow ON runs (workflow_id, workflow_version);
