"""Render a local Temporal server config from the project environment."""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import unquote, urlparse

import psycopg

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_VISIBILITY_VERSION = "1.9"


def load_env() -> None:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def yaml_str(value: str) -> str:
    return json.dumps(value)


def visibility_version() -> str:
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        return ""
    try:
        with psycopg.connect(database_url, autocommit=True) as conn:
            conn.execute("SET client_encoding TO 'UTF8'")
            row = conn.execute("SELECT curr_version FROM temporal_visibility.schema_version").fetchone()
            return str(row[0]) if row else ""
    except Exception:
        return ""


def postgres_ready() -> bool:
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        return False
    try:
        with psycopg.connect(database_url, autocommit=True) as conn:
            conn.execute("SET client_encoding TO 'UTF8'")
            version = str(conn.execute("SHOW server_version").fetchone()[0])
            major = int(version.split(".", 1)[0])
            default = conn.execute("SELECT curr_version FROM temporal.schema_version").fetchone()
            visibility = visibility_version()
            return major >= 12 and bool(default) and visibility >= REQUIRED_VISIBILITY_VERSION
    except Exception:
        return False


def postgres_store(name: str, search_path: str, max_conns: int, parsed, database: str) -> str:
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 5432
    user = unquote(parsed.username or "")
    password = unquote(parsed.password or "")
    return f"""    {name}:
      sql:
        pluginName: "postgres12"
        databaseName: {yaml_str(database)}
        connectAddr: {yaml_str(f"{host}:{port}")}
        connectProtocol: "tcp"
        user: {yaml_str(user)}
        password: {yaml_str(password)}
        connectAttributes:
          search_path: {yaml_str(search_path)}
          connect_timeout: "10"
        maxConns: {max_conns}
        maxIdleConns: {max_conns}
        maxConnLifetime: "1h"
"""


def sqlite_store(name: str, path: Path) -> str:
    return f"""    {name}:
      sql:
        user: ""
        password: ""
        pluginName: "sqlite"
        databaseName: {yaml_str(str(path))}
        connectAddr: "localhost"
        connectProtocol: "tcp"
        connectAttributes:
          mode: "rwc"
          cache: "private"
          setup: true
          journal_mode: wal
        maxConns: 1
        maxIdleConns: 1
        maxConnLifetime: "1h"
"""


def choose_persistence() -> tuple[str, str, str]:
    mode = os.environ.get("TEMPORAL_PERSISTENCE", "auto").strip().lower() or "auto"
    parsed = urlparse(os.environ.get("DATABASE_URL", "postgresql://localhost/workflow_ast"))
    database = (parsed.path or "/workflow_ast").lstrip("/")
    use_postgres = mode == "postgres" or (mode == "auto" and postgres_ready())
    if use_postgres:
        stores = postgres_store("postgres-default", "temporal", 20, parsed, database) + postgres_store(
            "postgres-visibility", "temporal_visibility", 5, parsed, database
        )
        print("persistence: postgresql schemas temporal / temporal_visibility")
        return "postgres-default", "postgres-visibility", stores

    data = ROOT / "temporal" / ".data"
    data.mkdir(parents=True, exist_ok=True)
    stores = sqlite_store("sqlite-default", data / "temporal.db") + sqlite_store(
        "sqlite-visibility", data / "visibility.db"
    )
    reason = "TEMPORAL_PERSISTENCE=sqlite" if mode == "sqlite" else "project PostgreSQL is not ready for Temporal 1.33"
    print(f"persistence: local sqlite ({reason})")
    return "sqlite-default", "sqlite-visibility", stores


def main() -> None:
    load_env()
    out = ROOT / "temporal" / ".data" / "server.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    dynamic = ROOT / "temporal" / "config" / "dynamicconfig" / "development-sql.yaml"
    default_store, visibility_store, stores = choose_persistence()
    out.write_text(
        f"""log:
  stdout: true
  level: info

persistence:
  defaultStore: {default_store}
  visibilityStore: {visibility_store}
  numHistoryShards: 4
  datastores:
{stores}
global:
  membership:
    maxJoinDuration: 30s
    broadcastAddress: "127.0.0.1"
  pprof:
    port: 7936
  metrics:
    prometheus:
      framework: "tally"
      timerType: "histogram"
      listenAddress: "127.0.0.1:9090"

services:
  frontend:
    rpc:
      grpcPort: 7233
      membershipPort: 6933
      bindOnLocalHost: true
      httpPort: 7243
  matching:
    rpc:
      grpcPort: 7235
      membershipPort: 6935
      bindOnLocalHost: true
  history:
    rpc:
      grpcPort: 7234
      membershipPort: 6934
      bindOnLocalHost: true
  worker:
    rpc:
      grpcPort: 7239
      membershipPort: 6939
      bindOnLocalHost: true

clusterMetadata:
  enableGlobalNamespace: false
  failoverVersionIncrement: 10
  masterClusterName: "active"
  currentClusterName: "active"
  clusterInformation:
    active:
      enabled: true
      initialFailoverVersion: 1
      rpcName: "frontend"
      rpcAddress: "localhost:7233"
      httpAddress: "localhost:7243"

dcRedirectionPolicy:
  policy: "noop"

archival:
  history:
    state: "disabled"
  visibility:
    state: "disabled"

namespaceDefaults:
  archival:
    history:
      state: "disabled"
    visibility:
      state: "disabled"

dynamicConfigClient:
  filepath: {yaml_str(str(dynamic))}
  pollInterval: "10s"
""",
        encoding="utf-8",
    )
    print(out)


if __name__ == "__main__":
    main()
