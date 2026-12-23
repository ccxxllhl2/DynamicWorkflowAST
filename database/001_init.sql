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

CREATE TABLE IF NOT EXISTS api_hosts (
    host_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    base_url TEXT NOT NULL,
    headers_json TEXT NOT NULL DEFAULT '{}',
    auth_type TEXT NOT NULL DEFAULT 'none',
    auth_header TEXT NOT NULL DEFAULT '',
    auth_secret TEXT NOT NULL DEFAULT '',
    timeout_seconds INTEGER NOT NULL DEFAULT 30,
    description TEXT NOT NULL,
    allow_private INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_endpoints (
    endpoint_id TEXT PRIMARY KEY,
    host_id TEXT NOT NULL,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    headers_json TEXT NOT NULL DEFAULT '{}',
    query_json TEXT NOT NULL DEFAULT '{}',
    body_template TEXT NOT NULL DEFAULT '',
    input_schema_json TEXT NOT NULL DEFAULT '{}',
    description TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (host_id, slug)
);

CREATE TABLE IF NOT EXISTS mcp_servers (
    server_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    transport TEXT NOT NULL,
    url TEXT NOT NULL,
    headers_json TEXT NOT NULL DEFAULT '{}',
    auth_type TEXT NOT NULL DEFAULT 'none',
    auth_header TEXT NOT NULL DEFAULT '',
    auth_secret TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL,
    allow_private INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'saved',
    last_error TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mcp_tools (
    tool_row_id TEXT PRIMARY KEY,
    server_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT NOT NULL,
    input_schema_json TEXT NOT NULL DEFAULT '{}',
    ui_resource_uri TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (server_id, tool_name)
);

CREATE TABLE IF NOT EXISTS connector_skills (
    skill_id TEXT PRIMARY KEY,
    tool_id TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    display_name TEXT NOT NULL,
    skill_path TEXT NOT NULL UNIQUE,
    content TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_api_endpoints_host ON api_endpoints (host_id);
CREATE INDEX IF NOT EXISTS idx_mcp_tools_server ON mcp_tools (server_id);
