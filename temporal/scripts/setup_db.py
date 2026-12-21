"""Create Temporal schemas in the configured PostgreSQL database and apply embedded schema."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlparse

import psycopg

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "temporal" / ".bin" / "temporal-sql-tool"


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


def run_sql(schema: str, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    parsed = urlparse(os.environ["DATABASE_URL"])
    command = [
        str(TOOL),
        "--plugin",
        "postgres12",
        "--ep",
        parsed.hostname or "127.0.0.1",
        "-p",
        str(parsed.port or 5432),
        "-u",
        unquote(parsed.username or ""),
        "--pw",
        unquote(parsed.password or ""),
        "--db",
        (parsed.path or "/workflow_ast").lstrip("/"),
        "--ca",
        f"search_path={schema}",
        *args,
    ]
    return subprocess.run(command, check=check, text=True, capture_output=True)


def current_version(conn: psycopg.Connection, schema: str) -> str:
    try:
        row = conn.execute(f"SELECT curr_version FROM {schema}.schema_version").fetchone()
        return str(row[0]) if row else ""
    except Exception:
        conn.rollback()
        return ""


def ensure_store(conn: psycopg.Connection, schema: str, directory: str) -> str:
    version = current_version(conn, schema)
    if not version:
        result = run_sql(schema, ["setup-schema", "-v", "0.0"], check=False)
        if result.returncode != 0:
            raise RuntimeError(result.stderr or result.stdout or f"setup-schema failed for {schema}")
    result = run_sql(schema, ["update-schema", "-s", directory], check=False)
    version = current_version(conn, schema)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        print(f"{schema} schema update stopped at {version or 'unknown'}: {detail[-1] if detail else 'unknown error'}")
    else:
        print(f"{schema} schema version {version}")
    return version


def main() -> None:
    load_env()
    if not TOOL.is_file():
        raise SystemExit("temporal-sql-tool is missing; run temporal/scripts/install.sh first")

    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        conn.execute("SET client_encoding TO 'UTF8'")
        conn.execute("CREATE SCHEMA IF NOT EXISTS temporal")
        conn.execute("CREATE SCHEMA IF NOT EXISTS temporal_visibility")
        default_version = ensure_store(conn, "temporal", "postgresql/v12/temporal")
        visibility = ensure_store(conn, "temporal_visibility", "postgresql/v12/visibility")

    if not default_version:
        raise SystemExit("Temporal default schema was not applied")
    if visibility < "1.9":
        print(
            "Visibility schema is incomplete because this PostgreSQL host has no btree_gin. "
            "Temporal will use a local sqlite visibility store until the extension is installed."
        )
    print("Temporal schemas are ready")


if __name__ == "__main__":
    main()
