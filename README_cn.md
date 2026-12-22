# AgentIR 控制面

AgentIR 是确定性 Agent 工作流的控制面。WorkBuddy、Gemini、飞书、钉钉或企业自建 Agent 作为 Provider 接入。本仓库负责构建、签核、升版和运行工作流，不替代这些入口。

开发规格见 [docs/SPEC.md](./docs/SPEC.md)。

## 当前能力

- Framework Planner 把需求或文件拆成带契约的工作流框架
- Block Builder 逐块实现；某一块失败时只重建这一块
- 已发布 Manifest 只读；变更通过对话更新 block，生成新的 block 版本和工作流版本
- 运行期由 self-host Temporal 执行。Worker 是 [`temporal/worker`](./temporal/worker) 里的 TypeScript SDK 进程
- 在接入外部 Provider 之前，内置 `local.analyst`、`local.writer`、`local.reviewer` 作为同等契约的本地替身
- 控制面数据保存在 PostgreSQL。建表 SQL 在 [`database/`](./database/)
- Planner 和 Builder 走 OpenAI 兼容接口。把 `AGENTIR_LLM_PROVIDER` 设为 `deepseek`、`grok`、`openai` 或 `claude`，再在 `.env` 里填写对应厂商的 Key
- 使用前需要登录。账号只分 `admin` 和 `user`，没有注册页。在 `.env` 设置 `AGENTIR_ADMIN_USERNAME` 和 `AGENTIR_ADMIN_PASSWORD` 后，初始管理员可以登录，并在管理页添加账号、选择模型。DeepSeek 可选 Pro 和 Flash

## 本地启动

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# 在 .env 中设置 DATABASE_URL 后执行：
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

前端：http://localhost:5173  
接口文档：http://localhost:8000/docs  
Temporal UI：http://localhost:8080

```bash
pytest
```

## 编码日志

每次代码更改后，在 [`.ailog/`](./.ailog/README.md) 新增一份按时间命名的日志。
