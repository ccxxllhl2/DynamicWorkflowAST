# AgentIR Control Plane

AgentIR is the control plane for deterministic agentic workflows. External agents such as WorkBuddy, Gemini, Feishu, DingTalk, or an in-house agent connect as providers. This repository builds, versions, and runs workflows. It does not replace those agents.

The development spec is [docs/SPEC.md](./docs/SPEC.md).

![AgentIR technical architecture](./docs/architecture.png)

The diagram shows the implemented local system: browser UI, control-plane API, Planner and parallel Block Builders, self-hosted Temporal, PostgreSQL, LLM providers, and REST/MCP connectors. The editable source is [docs/architecture.svg](./docs/architecture.svg).

## What the system does

A signed-in user submits a requirement or file text. The control plane compiles that request into a versioned AgentIR manifest, stores it, and runs it on self-hosted Temporal. Operators can inspect executions in Temporal UI. Admins manage accounts, models, REST APIs, and MCP servers from the Management tab.

Sign-in is required. Accounts are `admin` or `user`. There is no registration page. Set `AGENTIR_ADMIN_USERNAME` and `AGENTIR_ADMIN_PASSWORD` so the first admin can sign in.

## Planner and Builder split

Complex work is built in two layers.

- The Framework Planner uses the stronger model. It splits the requirement into clauses, schemas, control flow, and block slots. It sees the connector catalog as tool names and Skill paths.
- Block Builders use the faster model. After planning, the builders run in parallel, one builder per slot. Each builder fills one block against the Planner contract.

A failed block can be rebuilt alone after the user supplies the missing detail. The other blocks stay as they are.

## Why blocks stay separate

Each executable leaf is a versioned block with its own contract. That keeps a failure, a clarification, or a later change inside one block instead of regenerating the whole workflow.

Published manifests are the execution source. A later conversation updates one block, writes a new block version, and bumps the workflow version. The canvas is for inspection. Dragging a node does not publish a change.

A successful build is assembled, validated, and stored as published. The approve API can also publish a built workflow.

## Deterministic workflows

Runtime execution follows the published manifest. Sequence, parallel, condition, loop, and child workflows are evaluated in the Temporal workflow. Agent and tool leaves run as activities. The same published manifest and the same input follow the same control flow.

Until an external provider is connected, the worker uses local stand-ins: `local.analyst`, `local.writer`, and `local.reviewer`.

## Human review

A HITL block pauses the run. The UI shows the waiting block. The user approves or rejects it, and the control plane signals Temporal so the workflow can continue.

## Temporal

Production-style execution uses self-hosted Temporal, not Temporal Cloud. The TypeScript worker in [`temporal/worker`](./temporal/worker) interprets the manifest on task queue `agentir-runtime`.

Default local start uses the binaries under `temporal/`. With `TEMPORAL_PERSISTENCE=auto`, the current project database is documented as PostgreSQL 10.21, so Temporal keeps workflow history in local SQLite files under `temporal/.data/`. Control-plane state stays in PostgreSQL. [`deploy/docker-compose.yml`](./deploy/docker-compose.yml) is an optional path that starts Temporal, Temporal UI, and PostgreSQL 16 for Temporal only.

## REST and MCP connectors

Admins register REST hosts and endpoints, and remote MCP servers. Each tool gets a Skill. At runtime, a tool activity calls the control plane, which invokes the REST endpoint or the MCP client. The MCP client supports Streamable HTTP and legacy SSE.

Planner and Builder call one active OpenAI-compatible vendor. Set `AGENTIR_LLM_PROVIDER` to `deepseek`, `grok`, `openai`, or `claude`. The Management tab can choose planner and builder models, including DeepSeek Pro and Flash.

Control-plane schema files live in [`database/`](./database/).

## Local start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# Set DATABASE_URL in .env, then apply schema:
# psql "$DATABASE_URL" -f database/001_init.sql

temporal/scripts/install.sh
python3 temporal/scripts/setup_db.py
temporal/scripts/start_server.sh
temporal/scripts/ensure_namespace.sh
temporal/scripts/start_ui.sh
python3 -m agentir.runtime.worker
python3 -m agentir.server.cli --host 127.0.0.1 --port 8000

cd ui && npm install && npm run dev
```

Open http://localhost:5173. API docs are at http://localhost:8000/docs. Temporal UI is at http://localhost:8080.

```bash
pytest
```

## Coding logs

After every code change, add a timestamped log under [`.ailog/`](./.ailog/README.md).
