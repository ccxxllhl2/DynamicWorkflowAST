# Dynamic Workflow AST / AgentIR 产品与工程规格

> 版本：0.2.0-draft  
> 状态：本地开发基线  
> 日期：2026-12-19（Asia/Shanghai）  
> 读者：产品、后端、前端、合规、运维  
> 本文是仓库内唯一开发规格。方向调研见项目文档 `product-direction-and-competitors.md`（不随本仓库发布）。

---

## 1. 产品定位

本产品是面向金融与强合规企业的 **Agentic Workflow / Dynamic Workflow 控制面**。

它不替代 Duet / Gemini、腾讯 WorkBuddy、飞书 aily、钉钉 Team Agent、Microsoft Autopilot，也不要求企业丢掉自建 Agent。这些产品作为 **Agent Provider** 接入。本产品封装：

- 复杂任务编排
- 内部信息识别
- 工具与业务系统集成
- 临时智能脚本（仅沙箱）
- 流程审核与运行态 UI
- 确定性、可幂等、可审计的工作流执行

对外可以用对话发起任务；对内交付契约必须是 **可版本化的工作流 Manifest（AgentIR）**。生产默认走确定性 Workflow，而不是 Super Agent 现场任务编排。内部验证结论作为产品原则：

| 原则 | 含义 |
|------|------|
| Workflow 优先 | 同需求多次执行路径稳定；执行期少把大模型当路由器；Token 更省；失败可按 block 定位 |
| 分层构建 | 复杂自然语言或整份文件不能只靠一次「大 Planner 吐整图」 |
| 合规变更 | 金融环境禁止用户手改 runtime 代码；变更只能通过对话「更新 block」（新建 + 替换 + 升版） |
| 耐久执行 | 生产调度、重试、扩容交给企业内网 self-host Temporal |

一句话：

> 对接外部与自建 Agent，用分层 AI 把复杂需求（含文件）编译为确定性工作流；执行与调度跑在 self-host Temporal 上；变更只通过对话更新 block。

---

## 2. 范围

### 2.1 本规格覆盖

1. AgentIR Manifest 作为工作流源代码
2. Framework Planner + Block Builder 分层构建
3. Block Registry 与 block 级失败恢复
4. 对话更新 block 的发版模型
5. 只读流程 UI、Diff、合规签核
6. Self-host Temporal 执行、Worker 调度与扩容
7. Agent Provider 与工具适配
8. Admin 配置的 REST 连接器与 MCP Client；每个工具一份 Skill，Planner 只挂目录，Builder 填写参数，工作流直接调用
9. 审计留痕
10. 开发过程的 `.ailog` 编码日志

### 2.2 明确不做（当前基线）

- 自建全员个人办公 Agent，或要求企业更换 IM / 邮件入口
- 生产环境由用户手改 IR JSON、拖拽改生产流程、或直接改 runtime / Temporal Workflow 代码
- 把「生成任意 Python / TypeScript 业务脚本」作为默认生产路径
- 金融默认使用 Temporal Cloud，或把 Temporal Server 暴露到公网
- 同时深适配五家以上入口（MVP 深做 1 家 + 自建 Agent 注册 API）
- 用 Super Agent 在生产路径上做开放式任务路由

演示期可以保留可视化编辑；**生产模式默认可视化只读**。

---

## 3. 架构

```
Agent 入口层（Provider）
  Duet/Gemini · WorkBuddy · 飞书 aily · 钉钉 · Autopilot · 企业自建
        │ 任务 / 文件 / 回调
        ▼
控制面
  需求理解 → Planner → Builder → 组装校验 → 签核发布
  Block Registry · 对话更新 · 只读 UI · 审计
        │ Start / Signal / Query
        ▼
Self-host Temporal（内网）
  Server + 持久化库 + Task Queue
  Worker：解释 AgentIR；Activity 调 Agent / 工具 / 沙箱脚本
        │
        ▼
企业系统层
  核心业务 · OA · 邮件 · 对象存储
```

分工：

| 组件 | 职责 |
|------|------|
| AgentIR | 业务工作流源代码，唯一真相 |
| 控制面 | 构建、校验、版本、签核、对话更新、审计 |
| Temporal | 耐久编排、队列、重试、超时、扩容、事件历史 |
| Worker | 产品维护的 IR 解释器与 Activity 适配器；由 Temporal TypeScript SDK 调度 |
| Provider | 外部或自建 Agent 的调用适配 |

用户和对话只改 Manifest / block。Worker 里的 runtime 实现由产品发布，业务用户不可改。

---

## 4. AgentIR 数据模型

现有节点保留：`agent`、`tool`、`subworkflow`、`sequence`、`parallel`、`condition`、`loop`。

每个可执行叶子升级为 **block**：

| 字段 | 要求 |
|------|------|
| `block_id` | 工作流内稳定标识 |
| `block_version` | 语义化版本；更新即新版本，不原地改字节 |
| `input_schema` / `output_schema` | JSON Schema；执行前后契约校验 |
| `provider` / `tool` | 绑定已注册 Provider 或工具，而不是任意脚本名 |
| `idempotency_key` | Activity 副作用幂等键模板 |
| `retry` / `timeout` | 映射到 Temporal Activity 选项 |

工作流级增加：

- `workflow_id`、`workflow_version`
- `input_schema` / `output_schema`
- `status`：`draft` → `built` → `pending_approval` → `published` → `deprecated`
- `blocks[]` 引用表

发布后的 Manifest **不可被终端用户直接编辑**。可视化可以展示和 Diff，不能作为生产变更入口。

控制流节点不携带模型调用。`condition.expression` 必须可在 Worker 内确定性求值，禁止在 Workflow 函数里做网络 I/O 或调用 LLM。

---

## 5. 分层构建

### 5.1 输入

- 自然语言需求
- 上传文件（制度、需求说明、操作规程等）。文件先抽成子句 / 子需求，再进入规划

### 5.2 Framework Planner（强模型）

Planner 系统提示词包含当前连接器目录，只列工具名和 Skill 路径，不加载完整说明书。Planner 不替 Builder 选定具体连接器。若某条子需求可能用到工具，把工具名和 Skill 路径追加到该 slot 的 clause 末尾。REST Endpoint 与 MCP Tool 都由工作流的 tool block 直接调用，不挂到 agent 节点。

输出 Framework Manifest，不输出 block 实现细节：

1. 子句 / 子需求拆解
2. 工作流级与每个 block 的 input / output schema
3. 控制流：串行、并行、条件、循环、子工作流
4. block 槽位：建议 Provider 类型、是否 HITL、是否可复用候选

框架阶段失败或契约不完整时，不得进入 Builder。可要求用户确认框架，或「只重跑 Planner」。

### 5.3 Block Builder（弱、快、省的模型）

Planner 完成后，各 block 的 Builder 并行构建。每个 Builder 只构建一个 block：

- 指令、工具绑定、局部映射
- 必须满足 Planner 给出的 I/O schema

失败处理：

1. Builder 自我诊断
2. 只向用户询问 **这一块** 缺失的需求
3. 重建该 block
4. 不影响已成功的其他 block

成功后写入 Block Registry。复用默认复制为新版本；若引用共享，必须做契约测试，避免隐式耦合。

### 5.4 组装

组装器按 Framework 引用 block 版本，跑 Validator，产出 `built` 状态的工作流。未通过校验不得签核、不得启动 Temporal。

---

## 6. 合规变更：更新 block

禁止：

- 用户编辑 runtime 源码
- 用户直接改已发布 IR
- 在途 Temporal 实例上热改 Activity 实现

允许：

- 用户与系统对话，说明要更新哪一块、期望什么
- 系统生成新 block 版本 → 校验 → 替换引用 → 工作流升版 → 再签核（按企业策略）
- 在途实例继续跑旧版本；新实例使用新版本

每次更新必须留下：对话摘要、前后 block Diff、操作者、签核人、时间戳、新旧 `workflow_version`。

对外话术使用「更新能力块」，不使用「修改代码」。

---

## 7. 执行层：Self-host Temporal

### 7.1 映射

| AgentIR | Temporal |
|---------|----------|
| 已发布工作流的一次运行 | 一次 Workflow Execution；`workflowId` 含租户与实例 |
| sequence / parallel / condition / loop | Workflow 确定性控制流 |
| agent / tool | Activity |
| subworkflow | Child Workflow |
| HITL、审批、跨日等待 | Signal + Timer |
| block 更新后的新定义 | 新 Worker / Workflow 版本；在途实例钉旧版本 |

Workflow 函数必须可重放。LLM 调用、Provider 调用、文件与业务 API 只允许出现在 Activity。Activity 必须使用幂等键，避免重试造成重复副作用。

### 7.2 队列与扩容

建议 Task Queue：

- `planner-build`：构建期模型调用（也可先不进 Temporal，MVP 允许控制面同步构建；运行期必须进 Temporal）
- `runtime-agent`
- `runtime-tool`
- `hitl`

生产要求：

- 每条共享队列至少 2 个 Worker，跨主机或故障域
- Worker 独立于 Server 水平扩展
- 按队列积压与 Schedule-to-Start 扩容；缩容不低于双活
- 启用 Worker Versioning，滚动发布

### 7.3 部署

| 环境 | 形态 |
|------|------|
| 本地开发 | 本仓库 `temporal/` 目录中的 self-host Temporal Service、Temporal UI 与 TypeScript Worker |
| POC | Compose + PostgreSQL；小规模可用 PostgreSQL 同时做持久化与 Visibility |
| 生产 | Kubernetes + Helm；Server 多副本；库与 Server 仅内网；mTLS；按租户或环境划 Namespace |

交付件包含：Compose / Helm 安装、健康检查、备份、schema 升级手册。Temporal Event History 与控制面审计双轨保存。

金融基线不把 Temporal Cloud 作为默认，不把 Server 暴露公网。

---

## 8. Agent Provider 与工具

Provider 负责把外部或自建 Agent 注册为可调度节点：

- 身份映射
- 任务投递与结果回写
- 文件传入
- 超时、取消、审计字段

MVP：深适配 1 家国内入口（WorkBuddy 或飞书 / 钉钉择一，由后续实施确认），同时提供企业自建 Agent 注册 API。其余走 A2A / MCP / Webhook / OpenAPI。

工具调用走白名单。临时脚本仅在沙箱中运行，有 TTL，禁止读取生产密钥。能用声明式 block 完成的，不用临时脚本。

---

## 9. 控制面 API（目标）

在现有 FastAPI 演示接口之上，生产控制面至少提供：

| 能力 | 说明 |
|------|------|
| `POST /builds` | 提交需求或文件，启动 Planner → Builder → 组装 |
| `GET /builds/{id}` | 构建进度、失败 block、待询问项 |
| `POST /builds/{id}/blocks/{block_id}/rebuild` | 按用户补充重建单个 block |
| `POST /workflows/{id}/approve` | 合规签核并发布 |
| `POST /workflows/{id}/blocks/{block_id}/update` | 对话更新 block，产生新版本 |
| `POST /workflows/{id}/runs` | 启动 Temporal 执行 |
| `GET /runs/{id}` | 运行状态、当前 block、事件摘要 |
| `POST /runs/{id}/signals` | HITL 结果回写 |
| `GET /workflows/{id}/diff` | 版本或 block Diff |
| Provider / 工具注册 | 管理已授权执行器 |

现有 `/api/v1/workflows/generate` 可作为开发演示保留，不作为金融生产变更入口。

运行状态以 Temporal 为准。控制面数据库保存：租户、Manifest 版本、block 注册表、构建会话、签核与对话审计、Provider 配置。密钥不进 Manifest。

---

## 10. UI

| 视图 | 生产行为 |
|------|----------|
| 构建台 | 展示框架、block 状态、失败询问 |
| 流程画布 | 只读；可看当前版本图 |
| Diff | 工作流版本与 block 前后差异 |
| 签核 | 通过 / 驳回，不可自由改图 |
| 运行态 | 实例进度、等待中的 HITL、失败 block |
| 对话 | 发起需求、补充 block、请求更新 block |

现有 ReactFlow 编辑能力可留在开发模式。生产构建不得把拖拽保存当作发布路径。

---

## 11. 安全与审计

- 多租户隔离；Provider 与工具按租户授权
- 个人或外部 Agent 的权限不等于其委托人的全部权限；按流程上下文做最小委托
- Temporal、数据库、对象存储不暴露公网
- 审计导出至少包含：构建、签核、运行、block 更新、HITL、工具调用结果摘要
- 日志与 Manifest 不含密钥

---

## 12. 与当前仓库的差距

当前仓库是 AgentIR 演示内核，不是本规格的完成态。

| 已有 | 待建 |
|------|------|
| IR 七类节点、Validator、单层 Planner | block 版本、I/O schema、状态机 |
| ADK / LangGraph / CrewAI 编译器 | 生产改为 IR 解释执行；编译器降为可选导出 |
| ReactFlow 可视化 | 生产只读、Diff、签核、运行态 |
| FastAPI 演示服务 | 第 9 节控制面 API 与数据库 |
| 文件型 artifacts 设计，且 `agentir/artifacts` 未进入 Git | 控制面 DB + Temporal 运行态 |
| 无 Temporal | self-host 安装、Worker、队列、版本化发布 |
| 无 Provider、无 Block Registry、无对话更新 | 按第 5、6、8 节建设 |

本地开发顺序建议：

1. 补齐可运行的持久化与测试基线
2. 扩展 AgentIR：`block_id`、版本、I/O schema
3. 拆分 Planner / Builder，并加上单 block 重建
4. Temporal 本地执行一条已发布 IR
5. 对话更新 block 与只读 UI
6. 第一个 Provider

---

## 13. 非功能要求

| 项 | 要求 |
|----|------|
| 确定性 | 相同已发布 Manifest + 相同输入，控制流一致 |
| 幂等 | Activity 重试不重复提交不可逆业务副作用 |
| 可恢复 | Worker 或主机故障后，执行由其他 Worker 重放继续 |
| 可审计 | 任一生产运行可回放事件，并追溯到 Manifest 版本与签核 |
| 成本 | 构建期强模型只用于框架；block 实现默认走弱快模型 |
| 可观测 | 队列积压、Schedule-to-Start、block 失败率、构建 Token |

---

## 14. 本地开发约定：`.ailog`

仓库根目录 `.ailog/` 存放编码日志。

**每次代码更改完成后，必须在 `.ailog/` 新增一份日志。** 文件名使用时间：

`YYYY-MM-DDTHH-MM-SS+0800.md`

时区固定为 Asia/Shanghai（`+0800`）。内容模板见 `.ailog/README.md` 与 `.ailog/TEMPLATE.md`。

系统提示词位于：

- `AGENTS.md`
- `.agent/system_agent.md`

只读调研、未改仓库文件的工作不写编码日志。有文件变更就必须写，包括文档、配置、测试与 SQL。

---

## 15. 验收基线（MVP）

MVP 完成时，应能在本地或 POC 环境演示：

1. 提交一份复杂需求或文件，得到带 schema 的框架和多个 block
2. 某个 block 失败后，只补这一块并重建
3. 签核后发布，生产 UI 不能手改已发布流程
4. 在 self-host Temporal 上跑通该工作流；杀掉一个 Worker 后任务仍能继续
5. 通过对话更新一个 block，旧实例不受影响，新实例走新版本，并留下 Diff 与审计
6. 至少打通一个外部或自建 Agent Provider，或在未接外部前用注册的本地 Provider 替身完成同等契约

---

## 16. 相关文件

- `.ailog/README.md`：编码日志规则
- `AGENTS.md`：给编码代理的系统提示词
- `README.md` / `README_cn.md`：本地启动说明
