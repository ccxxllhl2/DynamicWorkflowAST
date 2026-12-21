# Temporal self-host

This directory holds the self-hosted Temporal Service, Temporal UI, and the TypeScript worker.

The Dynamic Workflow backend starts and signals workflows. The worker that interprets published AgentIR manifests runs here with the Temporal TypeScript SDK.

## Layout

- `scripts/install.sh` downloads Temporal Server, SQL tool, CLI, and UI binaries into `.bin/`
- `scripts/setup_db.py` creates `temporal` and `temporal_visibility` schemas in the project PostgreSQL database
- `scripts/start_server.sh` starts Temporal Service on `localhost:7233`
- `scripts/start_ui.sh` starts Temporal UI on `http://localhost:8080`
- `scripts/start_worker.sh` starts the TypeScript worker
- `worker/` is the TypeScript worker

The current database user cannot create extra databases, so Temporal schemas are created inside `workflow_ast` as `temporal` and `temporal_visibility`. Control-plane tables remain in `public`.

Temporal 1.33 expects PostgreSQL 12 or later. Visibility schema v1.2+ also needs `btree_gin`. The current project database is PostgreSQL 10.21 and does not provide that extension, so `TEMPORAL_PERSISTENCE=auto` keeps workflow history in local sqlite files under `temporal/.data/`. Set `TEMPORAL_PERSISTENCE=postgres` after the database is upgraded to PostgreSQL 12+ with `btree_gin`.

## Start

```bash
temporal/scripts/install.sh
python3 temporal/scripts/setup_db.py
temporal/scripts/start_server.sh
temporal/scripts/ensure_namespace.sh
temporal/scripts/start_ui.sh
temporal/scripts/start_worker.sh
```
