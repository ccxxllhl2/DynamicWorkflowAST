# AgentIR Control Plane

AgentIR is the control plane for deterministic agentic workflows. External agents such as WorkBuddy, Gemini, Feishu, DingTalk, or an in-house agent connect as providers. This repository builds, approves, versions, and runs workflows. It does not replace those agents.

The development spec is [docs/SPEC.md](./docs/SPEC.md).

## What this version does

- Framework Planner splits a requirement or file into a workflow skeleton with block contracts
- Block Builder implements one block at a time; a failed block can be rebuilt without rebuilding the others
- Published manifests are read-only; changes happen by conversational block update, which creates a new block version and workflow version
- Runtime execution goes through self-hosted Temporal. The worker is the TypeScript SDK process in [`temporal/worker`](./temporal/worker)
- A local provider stand-in (`local.analyst`, `local.writer`, `local.reviewer`) is registered until an external provider is connected
- Control-plane state is stored in PostgreSQL. Schema files live in [`database/`](./database/)
- Planner and Builder call OpenAI-compatible LLM APIs. Set `AGENTIR_LLM_PROVIDER` to `deepseek`, `grok`, `openai`, or `claude`, then fill that vendor's key in `.env`
- Sign-in is required. Accounts belong to `admin` or `user`. There is no registration page. Set `AGENTIR_ADMIN_USERNAME` and `AGENTIR_ADMIN_PASSWORD` so the first admin can sign in, then create other accounts and choose models, including DeepSeek Pro and Flash, on the Management tab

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
